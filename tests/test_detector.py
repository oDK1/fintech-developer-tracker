"""Tests for the detector module."""

import os
import tempfile
from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock, patch
import pytest

from fintech_tracker import database as db
from fintech_tracker.detector import (
    SignalDetector,
    DetectionStats,
    analyze_bio_change,
    run_detection,
    create_parser,
    main,
    BIO_BUILDING_PATTERNS,
    DORMANCY_THRESHOLD_DAYS,
    MIN_NEW_REPOS_FOR_ALERT,
)
from fintech_tracker.github_fetcher import (
    GitHubClient,
    RateLimitError,
    NotFoundError,
    GitHubAPIError,
)


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def db_path():
    """Create a temporary database for testing."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        path = f.name
    db.init_schema(path)
    yield path
    # Cleanup
    if os.path.exists(path):
        os.unlink(path)


@pytest.fixture
def mock_client():
    """Create a mock GitHub client."""
    client = MagicMock(spec=GitHubClient)
    client.is_authenticated = True
    client.rate_limit = MagicMock()
    client.rate_limit.is_exhausted.return_value = False
    client.rate_limit.remaining = 5000
    return client


@pytest.fixture
def detector(mock_client, db_path):
    """Create a detector with mock client and test database."""
    return SignalDetector(
        client=mock_client,
        db_path=db_path,
        create_new_snapshots=True,
    )


@pytest.fixture
def sample_developer(db_path):
    """Create a sample developer in the database."""
    dev = db.create_developer(
        github_username="testdev",
        name="Test Developer",
        bio="Engineer at BigCorp",
        companies=["BigCorp", "OldCompany"],
        db_path=db_path
    )
    # Create baseline snapshot
    db.create_snapshot(
        github_username="testdev",
        bio="Engineer at BigCorp",
        companies=["BigCorp", "OldCompany"],
        db_path=db_path
    )
    return dev


# =============================================================================
# DetectionStats Tests
# =============================================================================

class TestDetectionStats:
    """Tests for DetectionStats dataclass."""

    def test_defaults(self):
        """Test default values."""
        stats = DetectionStats()
        assert stats.developers_checked == 0
        assert stats.org_change_alerts == 0
        assert stats.bio_change_alerts == 0
        assert stats.new_project_alerts == 0
        assert stats.errors == []
        assert stats.total_alerts == 0
        assert stats.duration_seconds == 0.0

    def test_total_alerts(self):
        """Test total_alerts calculation."""
        stats = DetectionStats()
        stats.org_change_alerts = 3
        stats.bio_change_alerts = 2
        stats.new_project_alerts = 1
        assert stats.total_alerts == 6

    def test_duration_calculation(self):
        """Test duration calculation."""
        stats = DetectionStats()
        stats.start_time = datetime.now(timezone.utc)
        stats.end_time = stats.start_time + timedelta(seconds=30)
        assert abs(stats.duration_seconds - 30.0) < 0.1

    def test_to_dict(self):
        """Test conversion to dictionary."""
        stats = DetectionStats()
        stats.developers_checked = 10
        stats.org_change_alerts = 2

        d = stats.to_dict()
        assert d["developers_checked"] == 10
        assert d["org_change_alerts"] == 2
        assert "total_alerts" in d
        assert "duration_seconds" in d


# =============================================================================
# Bio Analysis Tests
# =============================================================================

class TestAnalyzeBioChange:
    """Tests for bio change analysis."""

    def test_no_change(self):
        """Test when bio hasn't changed."""
        result = analyze_bio_change("Same bio", "Same bio")
        assert result["is_significant"] is False
        assert result["relevance_score"] == 0

    def test_bio_cleared(self):
        """Test when bio is cleared."""
        result = analyze_bio_change("Had a bio", None)
        assert result["is_significant"] is True
        assert "cleared" in result["reason"].lower()
        assert result["relevance_score"] > 0

    def test_bio_cleared_empty_string(self):
        """Test when bio becomes empty string."""
        result = analyze_bio_change("Had a bio", "")
        assert result["is_significant"] is True

    def test_bio_added_with_building(self):
        """Test when bio is added with 'building' keyword."""
        result = analyze_bio_change(None, "Building something new")
        assert result["is_significant"] is True
        assert "building" in result["matched_patterns"]

    def test_bio_changed_to_founder(self):
        """Test bio changed to include founder."""
        result = analyze_bio_change(
            "Engineer at BigCorp",
            "Founder at NewStartup"
        )
        assert result["is_significant"] is True
        assert "founder" in result["matched_patterns"]
        assert result["relevance_score"] >= 70

    def test_bio_changed_to_stealth(self):
        """Test bio changed to stealth mode."""
        result = analyze_bio_change(
            "Software engineer",
            "Working on something in stealth"
        )
        assert result["is_significant"] is True
        assert "stealth" in result["matched_patterns"]

    def test_bio_changed_with_ex_company(self):
        """Test bio with ex- prefix."""
        result = analyze_bio_change(
            "Engineer at Company",
            "Ex-Company, exploring new opportunities"
        )
        assert result["is_significant"] is True
        assert any("ex-" in p for p in result["matched_patterns"])

    def test_bio_changed_company_removed(self):
        """Test bio with company reference removed."""
        result = analyze_bio_change(
            "Engineer at BigCorp building great things",
            "Building great things independently"
        )
        assert result["is_significant"] is True
        assert result["relevance_score"] >= 50

    def test_bio_changed_to_consulting(self):
        """Test bio changed to consulting."""
        result = analyze_bio_change(
            "Full-time engineer",
            "Freelance consulting"
        )
        assert result["is_significant"] is True

    def test_bio_minor_change(self):
        """Test minor bio change without keywords."""
        result = analyze_bio_change(
            "Software engineer",
            "Software developer"
        )
        assert result["is_significant"] is False

    def test_bio_case_insensitive(self):
        """Test pattern matching is case insensitive."""
        result = analyze_bio_change(None, "BUILDING SOMETHING NEW")
        assert result["is_significant"] is True
        assert "building" in result["matched_patterns"]

    def test_bio_whitespace_normalization(self):
        """Test whitespace is normalized."""
        result = analyze_bio_change("  Bio  ", "  Bio  ")
        assert result["is_significant"] is False

    def test_bio_ceo_cto_patterns(self):
        """Test CEO/CTO patterns."""
        result = analyze_bio_change("Engineer", "CEO at NewCo")
        assert result["is_significant"] is True
        assert "ceo" in result["matched_patterns"]

        result2 = analyze_bio_change("Engineer", "CTO & Co-founder")
        assert result2["is_significant"] is True


# =============================================================================
# SignalDetector Tests
# =============================================================================

class TestSignalDetector:
    """Tests for SignalDetector class."""

    def test_init_with_defaults(self, db_path):
        """Test initialization with default values."""
        with patch('fintech_tracker.detector.gh.get_client') as mock_get:
            mock_get.return_value = MagicMock(spec=GitHubClient)
            detector = SignalDetector(db_path=db_path)
            assert detector._create_new_snapshots is True

    def test_init_with_custom_values(self, mock_client, db_path):
        """Test initialization with custom values."""
        detector = SignalDetector(
            client=mock_client,
            db_path=db_path,
            create_new_snapshots=False,
        )
        assert detector._create_new_snapshots is False
        assert detector._client is mock_client

    def test_stats_property(self, detector):
        """Test stats property returns DetectionStats."""
        assert isinstance(detector.stats, DetectionStats)


class TestDetectOrgChanges:
    """Tests for organization change detection."""

    def test_no_change(self, detector):
        """Test when no org changes."""
        developer = {"github_username": "test", "companies": ["OrgA", "OrgB"]}
        snapshot = {"companies": ["OrgA", "OrgB"]}
        current_orgs = ["OrgA", "OrgB"]

        result = detector.detect_org_changes(developer, current_orgs, snapshot)
        assert result is None

    def test_left_one_org(self, detector):
        """Test when developer left one org."""
        developer = {"github_username": "test", "companies": ["OrgA", "OrgB"]}
        snapshot = {"companies": ["OrgA", "OrgB"]}
        current_orgs = ["OrgA"]

        result = detector.detect_org_changes(developer, current_orgs, snapshot)
        assert result is not None
        assert "OrgB" in result["orgs_left"]

    def test_left_multiple_orgs(self, detector):
        """Test when developer left multiple orgs."""
        developer = {"github_username": "test"}
        snapshot = {"companies": ["OrgA", "OrgB", "OrgC"]}
        current_orgs = ["OrgD"]

        result = detector.detect_org_changes(developer, current_orgs, snapshot)
        assert result is not None
        assert len(result["orgs_left"]) == 3

    def test_case_insensitive(self, detector):
        """Test org comparison is case insensitive."""
        developer = {"github_username": "test"}
        snapshot = {"companies": ["BigCorp"]}
        current_orgs = ["bigcorp"]

        result = detector.detect_org_changes(developer, current_orgs, snapshot)
        assert result is None

    def test_empty_snapshot_companies(self, detector):
        """Test with empty companies in snapshot."""
        developer = {"github_username": "test"}
        snapshot = {"companies": None}
        current_orgs = ["OrgA"]

        result = detector.detect_org_changes(developer, current_orgs, snapshot)
        assert result is None

    def test_left_all_orgs(self, detector):
        """Test when developer left all orgs."""
        developer = {"github_username": "test"}
        snapshot = {"companies": ["OrgA", "OrgB"]}
        current_orgs = []

        result = detector.detect_org_changes(developer, current_orgs, snapshot)
        assert result is not None
        assert len(result["orgs_left"]) == 2


class TestDetectBioChanges:
    """Tests for bio change detection."""

    def test_no_change(self, detector):
        """Test when bio hasn't changed."""
        developer = {"github_username": "test"}
        snapshot = {"bio": "Same bio"}

        result = detector.detect_bio_changes(developer, "Same bio", snapshot)
        assert result is None

    def test_significant_change(self, detector):
        """Test significant bio change."""
        developer = {"github_username": "test"}
        snapshot = {"bio": "Engineer at Company"}

        result = detector.detect_bio_changes(developer, "Building something new", snapshot)
        assert result is not None
        assert result["old_bio"] == "Engineer at Company"
        assert result["new_bio"] == "Building something new"
        assert result["reason"] is not None

    def test_bio_cleared(self, detector):
        """Test bio cleared detection."""
        developer = {"github_username": "test"}
        snapshot = {"bio": "Had a bio"}

        result = detector.detect_bio_changes(developer, None, snapshot)
        assert result is not None
        assert "cleared" in result["reason"].lower()


class TestDetectNewActivity:
    """Tests for new project activity detection."""

    def test_no_repos(self, detector):
        """Test with no repos."""
        developer = {"github_username": "test"}
        result = detector.detect_new_activity(developer, [])
        assert result is None

    def test_too_few_repos(self, detector):
        """Test with less than minimum repos."""
        developer = {"github_username": "test"}
        repos = [{"name": "repo1", "created_at": datetime.now(timezone.utc).isoformat()}]

        result = detector.detect_new_activity(developer, repos)
        assert result is None

    def test_recent_repos_detected(self, detector):
        """Test detection of recent repos."""
        developer = {"github_username": "test"}
        now = datetime.now(timezone.utc)

        repos = [
            {
                "name": "new-project-1",
                "description": "A new project",
                "created_at": now.isoformat(),
                "language": "Python",
                "stargazers_count": 5,
            },
            {
                "name": "new-project-2",
                "description": "Another project",
                "created_at": (now - timedelta(days=30)).isoformat(),
                "language": "Go",
                "stargazers_count": 10,
            },
        ]

        result = detector.detect_new_activity(developer, repos)
        assert result is not None
        assert result["repo_count"] == 2
        assert len(result["repos"]) == 2

    def test_old_repos_ignored(self, detector):
        """Test that old repos are not counted."""
        developer = {"github_username": "test"}
        old_date = (datetime.now(timezone.utc) - timedelta(days=DORMANCY_THRESHOLD_DAYS + 10))

        repos = [
            {"name": "old-repo", "created_at": old_date.isoformat()},
            {"name": "very-old-repo", "created_at": (old_date - timedelta(days=100)).isoformat()},
        ]

        result = detector.detect_new_activity(developer, repos)
        assert result is None

    def test_iso_date_with_z_suffix(self, detector):
        """Test parsing ISO dates with Z suffix."""
        developer = {"github_username": "test"}
        now = datetime.now(timezone.utc)

        repos = [
            {"name": "repo1", "created_at": "2024-01-15T10:30:00Z"},
            {"name": "repo2", "created_at": now.isoformat().replace("+00:00", "Z")},
        ]

        # Should not crash on Z suffix
        detector.detect_new_activity(developer, repos)


class TestCheckDeveloper:
    """Tests for the main check_developer method."""

    def test_developer_not_in_db(self, detector, db_path):
        """Test when developer not found in database."""
        alerts = detector.check_developer("nonexistent")
        assert alerts == []
        assert detector.stats.developers_skipped == 1

    def test_no_snapshot_creates_baseline(self, detector, mock_client, db_path):
        """Test that missing snapshot creates baseline."""
        # Create developer without snapshot
        db.create_developer("nosnapshot", db_path=db_path)

        alerts = detector.check_developer("nosnapshot")
        assert alerts == []

        # Should have created a snapshot
        snapshot = db.get_latest_snapshot("nosnapshot", db_path=db_path)
        assert snapshot is not None

    def test_github_fetch_error(self, detector, mock_client, sample_developer, db_path):
        """Test handling of GitHub API errors."""
        mock_client.get_user_profile.side_effect = NotFoundError("User not found")

        alerts = detector.check_developer("testdev")
        assert alerts == []
        assert detector.stats.developers_skipped == 1

    def test_creates_left_org_alert(self, detector, mock_client, sample_developer, db_path):
        """Test creation of left_org alert."""
        mock_client.get_user_profile.return_value = {
            "login": "testdev",
            "bio": "Engineer at BigCorp",
        }
        mock_client.get_user_orgs.return_value = [{"login": "NewOrg"}]  # Missing BigCorp
        mock_client.get_user_repos.return_value = []

        alerts = detector.check_developer("testdev")

        assert len(alerts) >= 1
        left_org_alerts = [a for a in alerts if a["alert_type"] == "left_org"]
        assert len(left_org_alerts) == 1
        assert "BigCorp" in left_org_alerts[0]["details"]["orgs_left"]

    def test_creates_bio_changed_alert(self, detector, mock_client, sample_developer, db_path):
        """Test creation of bio_changed alert."""
        mock_client.get_user_profile.return_value = {
            "login": "testdev",
            "bio": "Building something in stealth mode",
        }
        mock_client.get_user_orgs.return_value = [{"login": "BigCorp"}, {"login": "OldCompany"}]
        mock_client.get_user_repos.return_value = []

        alerts = detector.check_developer("testdev")

        bio_alerts = [a for a in alerts if a["alert_type"] == "bio_changed"]
        assert len(bio_alerts) == 1
        assert "stealth" in bio_alerts[0]["details"]["matched_patterns"]

    def test_creates_new_project_alert(self, detector, mock_client, sample_developer, db_path):
        """Test creation of new_project alert."""
        now = datetime.now(timezone.utc)

        mock_client.get_user_profile.return_value = {
            "login": "testdev",
            "bio": "Engineer at BigCorp",
        }
        mock_client.get_user_orgs.return_value = [{"login": "BigCorp"}, {"login": "OldCompany"}]
        mock_client.get_user_repos.return_value = [
            {"name": "new-startup-mvp", "created_at": now.isoformat(), "stargazers_count": 0},
            {"name": "new-startup-api", "created_at": (now - timedelta(days=5)).isoformat(), "stargazers_count": 0},
        ]

        alerts = detector.check_developer("testdev")

        project_alerts = [a for a in alerts if a["alert_type"] == "new_project"]
        assert len(project_alerts) == 1
        assert project_alerts[0]["details"]["repo_count"] == 2

    def test_creates_new_snapshot_on_alert(self, detector, mock_client, sample_developer, db_path):
        """Test that new snapshot is created when alert is generated."""
        mock_client.get_user_profile.return_value = {
            "login": "testdev",
            "bio": "Founder at NewCo",
        }
        mock_client.get_user_orgs.return_value = []
        mock_client.get_user_repos.return_value = []

        # Count snapshots before
        snapshots_before = db.list_snapshots("testdev", db_path=db_path)

        detector.check_developer("testdev")

        # Count snapshots after
        snapshots_after = db.list_snapshots("testdev", db_path=db_path)
        assert len(snapshots_after) > len(snapshots_before)

    def test_updates_developer_record(self, detector, mock_client, sample_developer, db_path):
        """Test that developer record is updated with current state."""
        mock_client.get_user_profile.return_value = {
            "login": "testdev",
            "bio": "New bio content",
        }
        mock_client.get_user_orgs.return_value = [{"login": "NewOrg"}]
        mock_client.get_user_repos.return_value = []

        detector.check_developer("testdev")

        dev = db.get_developer("testdev", db_path=db_path)
        assert dev["bio"] == "New bio content"

    def test_rate_limit_propagates(self, detector, mock_client, sample_developer, db_path):
        """Test that rate limit errors propagate."""
        mock_client.get_user_profile.side_effect = RateLimitError("Rate limited", reset_at=0)

        with pytest.raises(RateLimitError):
            detector.check_developer("testdev")


# =============================================================================
# run_detection Tests
# =============================================================================

class TestRunDetection:
    """Tests for the run_detection function."""

    def test_checks_all_developers(self, mock_client, db_path):
        """Test that all developers are checked."""
        # Create some developers with snapshots
        for i in range(3):
            db.create_developer(f"dev{i}", bio="Test bio", db_path=db_path)
            db.create_snapshot(f"dev{i}", bio="Test bio", db_path=db_path)

        mock_client.get_user_profile.return_value = {"login": "test", "bio": "Test bio"}
        mock_client.get_user_orgs.return_value = []
        mock_client.get_user_repos.return_value = []

        alerts = run_detection(db_path=db_path, github_client=mock_client)

        assert mock_client.get_user_profile.call_count == 3

    def test_respects_limit(self, mock_client, db_path):
        """Test that limit parameter is respected."""
        for i in range(5):
            db.create_developer(f"dev{i}", bio="Test bio", db_path=db_path)
            db.create_snapshot(f"dev{i}", bio="Test bio", db_path=db_path)

        mock_client.get_user_profile.return_value = {"login": "test", "bio": "Test bio"}
        mock_client.get_user_orgs.return_value = []
        mock_client.get_user_repos.return_value = []

        run_detection(db_path=db_path, github_client=mock_client, limit=2)

        assert mock_client.get_user_profile.call_count == 2

    def test_checks_specific_usernames(self, mock_client, db_path):
        """Test checking specific usernames."""
        for i in range(5):
            db.create_developer(f"dev{i}", bio="Test bio", db_path=db_path)
            db.create_snapshot(f"dev{i}", bio="Test bio", db_path=db_path)

        mock_client.get_user_profile.return_value = {"login": "test", "bio": "Test bio"}
        mock_client.get_user_orgs.return_value = []
        mock_client.get_user_repos.return_value = []

        run_detection(db_path=db_path, github_client=mock_client, usernames=["dev1", "dev3"])

        assert mock_client.get_user_profile.call_count == 2

    def test_handles_rate_limit_gracefully(self, mock_client, db_path):
        """Test that rate limit stops detection gracefully."""
        for i in range(5):
            db.create_developer(f"dev{i}", bio="Test bio", db_path=db_path)
            db.create_snapshot(f"dev{i}", bio="Test bio", db_path=db_path)

        call_count = 0

        def side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count > 2:
                raise RateLimitError("Rate limited", reset_at=0)
            return {"login": "test", "bio": "Test bio"}

        mock_client.get_user_profile.side_effect = side_effect
        mock_client.get_user_orgs.return_value = []
        mock_client.get_user_repos.return_value = []

        # Should not raise, should stop gracefully
        alerts = run_detection(db_path=db_path, github_client=mock_client)
        assert isinstance(alerts, list)


# =============================================================================
# CLI Tests
# =============================================================================

class TestCLI:
    """Tests for CLI interface."""

    def test_parser_requires_action(self):
        """Test that parser requires --all or --user."""
        parser = create_parser()
        with pytest.raises(SystemExit):
            parser.parse_args([])

    def test_parser_all_flag(self):
        """Test --all flag parsing."""
        parser = create_parser()
        args = parser.parse_args(["--all"])
        assert args.all is True
        assert args.user is None

    def test_parser_user_flag(self):
        """Test --user flag parsing."""
        parser = create_parser()
        args = parser.parse_args(["--user", "octocat"])
        assert args.user == "octocat"
        assert args.all is False

    def test_parser_limit(self):
        """Test --limit option."""
        parser = create_parser()
        args = parser.parse_args(["--all", "--limit", "10"])
        assert args.limit == 10

    def test_parser_verbose(self):
        """Test --verbose flag."""
        parser = create_parser()
        args = parser.parse_args(["--all", "--verbose"])
        assert args.verbose is True

    def test_parser_dry_run(self):
        """Test --dry-run flag."""
        parser = create_parser()
        args = parser.parse_args(["--all", "--dry-run"])
        assert args.dry_run is True

    def test_parser_mutual_exclusion(self):
        """Test that --all and --user are mutually exclusive."""
        parser = create_parser()
        with pytest.raises(SystemExit):
            parser.parse_args(["--all", "--user", "octocat"])

    def test_main_dry_run_all(self, db_path, capsys):
        """Test --dry-run with --all."""
        db.create_developer("testuser", db_path=db_path)

        result = main(["--all", "--dry-run", "--db-path", db_path])
        assert result == 0

        captured = capsys.readouterr()
        assert "DRY RUN" in captured.out
        assert "testuser" in captured.out

    def test_main_dry_run_user(self, capsys):
        """Test --dry-run with --user."""
        result = main(["--user", "octocat", "--dry-run"])
        assert result == 0

        captured = capsys.readouterr()
        assert "DRY RUN" in captured.out


# =============================================================================
# Integration Tests
# =============================================================================

class TestIntegration:
    """Integration tests for the detector module."""

    def test_full_detection_flow(self, db_path):
        """Test complete detection flow with mocked GitHub client."""
        mock_client = MagicMock(spec=GitHubClient)
        mock_client.is_authenticated = True
        mock_client.rate_limit = MagicMock()
        mock_client.rate_limit.is_exhausted.return_value = False

        # Create developer who is leaving their job
        db.create_developer(
            github_username="leaving_dev",
            name="Leaving Developer",
            bio="Engineer at BigCorp",
            companies=["BigCorp"],
            db_path=db_path
        )
        db.create_snapshot(
            github_username="leaving_dev",
            bio="Engineer at BigCorp",
            companies=["BigCorp"],
            db_path=db_path
        )

        # Mock GitHub to show they've left and are building something
        mock_client.get_user_profile.return_value = {
            "login": "leaving_dev",
            "name": "Leaving Developer",
            "bio": "Founder at NewStartup | Building the future",
        }
        mock_client.get_user_orgs.return_value = []  # Left BigCorp
        mock_client.get_user_repos.return_value = [
            {
                "name": "newstartup-app",
                "description": "The app",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "stargazers_count": 5,
            },
            {
                "name": "newstartup-api",
                "description": "The API",
                "created_at": (datetime.now(timezone.utc) - timedelta(days=10)).isoformat(),
                "stargazers_count": 3,
            },
        ]

        # Run detection
        detector = SignalDetector(
            client=mock_client,
            db_path=db_path,
            create_new_snapshots=True,
        )
        alerts = detector.check_developer("leaving_dev")

        # Should have all three types of alerts
        alert_types = {a["alert_type"] for a in alerts}
        assert "left_org" in alert_types
        assert "bio_changed" in alert_types
        assert "new_project" in alert_types

        # Verify database was updated
        dev = db.get_developer("leaving_dev", db_path=db_path)
        assert "Founder" in dev["bio"]

        # Verify new snapshot was created
        snapshots = db.list_snapshots("leaving_dev", db_path=db_path)
        assert len(snapshots) == 2  # Original + new

    def test_no_false_positives_for_unchanged(self, db_path):
        """Test that unchanged developers don't trigger alerts."""
        mock_client = MagicMock(spec=GitHubClient)
        mock_client.is_authenticated = True
        mock_client.rate_limit = MagicMock()
        mock_client.rate_limit.is_exhausted.return_value = False

        # Create developer with stable state
        db.create_developer(
            github_username="stable_dev",
            bio="Engineer at StableCo",
            companies=["StableCo"],
            db_path=db_path
        )
        db.create_snapshot(
            github_username="stable_dev",
            bio="Engineer at StableCo",
            companies=["StableCo"],
            db_path=db_path
        )

        # Mock GitHub to return same state
        mock_client.get_user_profile.return_value = {
            "login": "stable_dev",
            "bio": "Engineer at StableCo",
        }
        mock_client.get_user_orgs.return_value = [{"login": "StableCo"}]
        mock_client.get_user_repos.return_value = []

        detector = SignalDetector(
            client=mock_client,
            db_path=db_path,
        )
        alerts = detector.check_developer("stable_dev")

        assert len(alerts) == 0
        assert detector.stats.developers_checked == 1
        assert detector.stats.total_alerts == 0
