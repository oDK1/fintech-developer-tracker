"""Tests for the sync module."""

import os
import tempfile
from unittest.mock import MagicMock, patch
import pytest

from fintech_tracker import database as db
from fintech_tracker import companies as co
from fintech_tracker.sync import (
    SyncEngine,
    SyncStats,
    SyncState,
    ConsoleProgress,
    SilentProgress,
    ProgressCallback,
    create_parser,
    main,
    DEFAULT_TOP_REPOS,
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
def sync_engine(mock_client, db_path):
    """Create a sync engine with mock client and test database."""
    return SyncEngine(
        client=mock_client,
        db_path=db_path,
        progress=SilentProgress(),
        top_repos=2,
    )


@pytest.fixture
def test_company():
    """Create a test company."""
    return co.Company(
        name="TestCo",
        github_org="testco",
        category=co.CATEGORY_PAYMENTS
    )


# =============================================================================
# SyncStats Tests
# =============================================================================

class TestSyncStats:
    """Tests for SyncStats dataclass."""

    def test_defaults(self):
        """Test default values."""
        stats = SyncStats()
        assert stats.companies_processed == 0
        assert stats.developers_created == 0
        assert stats.errors == []
        assert stats.duration_seconds == 0.0

    def test_to_dict(self):
        """Test conversion to dictionary."""
        stats = SyncStats()
        stats.companies_processed = 5
        stats.developers_created = 10

        d = stats.to_dict()
        assert d["companies_processed"] == 5
        assert d["developers_created"] == 10
        assert "duration_seconds" in d


# =============================================================================
# SyncState Tests
# =============================================================================

class TestSyncState:
    """Tests for SyncState dataclass."""

    def test_defaults(self):
        """Test default values."""
        state = SyncState()
        assert state.last_company_index == 0
        assert state.processed_usernames == set()

    def test_tracks_processed(self):
        """Test tracking processed usernames."""
        state = SyncState()
        state.processed_usernames.add("user1")
        state.processed_usernames.add("user2")
        assert "user1" in state.processed_usernames
        assert len(state.processed_usernames) == 2


# =============================================================================
# Progress Callback Tests
# =============================================================================

class TestProgressCallbacks:
    """Tests for progress callback classes."""

    def test_silent_progress_does_nothing(self):
        """Test that SilentProgress methods do nothing."""
        progress = SilentProgress()
        # These should not raise
        progress.on_company_start(None, 1, 10)
        progress.on_company_done(None, 5, 10)
        progress.on_developer_processed("user", True)
        progress.on_rate_limit_wait(60)
        progress.on_error("test error")

    def test_console_progress_verbose_flag(self, capsys):
        """Test ConsoleProgress respects verbose flag."""
        progress = ConsoleProgress(verbose=True)
        progress.on_developer_processed("testuser", True)
        captured = capsys.readouterr()
        assert "testuser" in captured.out
        assert "NEW" in captured.out

    def test_console_progress_non_verbose(self, capsys):
        """Test ConsoleProgress hides developer details when not verbose."""
        progress = ConsoleProgress(verbose=False)
        progress.on_developer_processed("testuser", True)
        captured = capsys.readouterr()
        assert "testuser" not in captured.out


# =============================================================================
# SyncEngine Tests
# =============================================================================

class TestSyncEngine:
    """Tests for SyncEngine class."""

    def test_init_with_defaults(self, db_path):
        """Test initialization with default values."""
        with patch('fintech_tracker.sync.gh.get_client') as mock_get:
            mock_get.return_value = MagicMock(spec=GitHubClient)
            engine = SyncEngine(db_path=db_path)
            assert engine._top_repos == DEFAULT_TOP_REPOS

    def test_init_with_custom_values(self, mock_client, db_path):
        """Test initialization with custom values."""
        progress = ConsoleProgress()
        engine = SyncEngine(
            client=mock_client,
            db_path=db_path,
            progress=progress,
            top_repos=10,
        )
        assert engine._top_repos == 10
        assert engine._progress is progress

    def test_stats_property(self, sync_engine):
        """Test stats property returns SyncStats."""
        assert isinstance(sync_engine.stats, SyncStats)

    def test_fetch_org_members_success(self, sync_engine, mock_client):
        """Test fetching organization members successfully."""
        mock_client.get_org_members.return_value = [
            {"login": "user1"},
            {"login": "user2"},
        ]

        members = sync_engine._fetch_org_members("testorg")
        assert len(members) == 2
        mock_client.get_org_members.assert_called_once_with("testorg", max_pages=None)

    def test_fetch_org_members_empty(self, sync_engine, mock_client):
        """Test fetching when org has no public members."""
        mock_client.get_org_members.return_value = []

        members = sync_engine._fetch_org_members("testorg")
        assert members == []

    def test_fetch_org_members_handles_rate_limit(self, sync_engine, mock_client):
        """Test that rate limit errors are handled."""
        mock_client.get_org_members.side_effect = RateLimitError("Rate limited", reset_at=0)
        mock_client.rate_limit.is_exhausted.return_value = False

        members = sync_engine._fetch_org_members("testorg")
        assert members == []
        assert len(sync_engine.stats.errors) >= 1

    def test_fetch_org_members_handles_not_found(self, sync_engine, mock_client):
        """Test that not found errors are handled."""
        mock_client.get_org_members.side_effect = NotFoundError("Org not found")

        members = sync_engine._fetch_org_members("nonexistent")
        assert members == []

    def test_fetch_top_repos(self, sync_engine, mock_client):
        """Test fetching top repositories."""
        mock_client.get_org_repos.return_value = [
            {"name": "repo1"},
            {"name": "repo2"},
            {"name": "repo3"},
        ]

        repos = sync_engine._fetch_top_repos("testorg")
        # Should be limited by top_repos setting (2)
        assert len(repos) == 2
        mock_client.get_org_repos.assert_called_once()

    def test_fetch_repo_contributors(self, sync_engine, mock_client):
        """Test fetching repository contributors."""
        mock_client.get_repo_contributors.return_value = [
            {"login": "contributor1", "contributions": 100},
            {"login": "contributor2", "contributions": 50},
        ]

        contributors = sync_engine._fetch_repo_contributors("org", "repo")
        assert len(contributors) == 2

    def test_process_developer_creates_new(self, sync_engine, mock_client, db_path):
        """Test processing a new developer creates record and snapshot."""
        mock_client.get_user_profile.return_value = {
            "login": "newuser",
            "name": "New User",
            "bio": "A new developer",
            "avatar_url": "https://example.com/avatar.png",
        }

        is_new = sync_engine._process_developer("newuser", "TestCo", "testco")

        assert is_new is True
        assert sync_engine.stats.developers_created == 1
        assert sync_engine.stats.snapshots_created == 1

        # Verify database records
        dev = db.get_developer("newuser", db_path=db_path)
        assert dev is not None
        assert dev["name"] == "New User"
        assert "TestCo" in dev["companies"]

        snapshot = db.get_latest_snapshot("newuser", db_path=db_path)
        assert snapshot is not None
        assert snapshot["bio"] == "A new developer"

    def test_process_developer_updates_existing(self, sync_engine, mock_client, db_path):
        """Test processing an existing developer updates record."""
        # Create existing developer
        db.create_developer(
            "existinguser",
            name="Existing User",
            companies=["OtherCo"],
            db_path=db_path
        )

        is_new = sync_engine._process_developer("existinguser", "TestCo", "testco")

        assert is_new is False
        assert sync_engine.stats.developers_updated == 1

        # Verify company was added
        dev = db.get_developer("existinguser", db_path=db_path)
        assert "TestCo" in dev["companies"]
        assert "OtherCo" in dev["companies"]

    def test_process_developer_skips_duplicates(self, sync_engine, mock_client, db_path):
        """Test that same developer is not processed twice in one sync."""
        mock_client.get_user_profile.return_value = {
            "login": "dupeuser",
            "name": "Dupe User",
        }

        # Process first time
        sync_engine._process_developer("dupeuser", "TestCo", "testco")
        assert sync_engine.stats.developers_created == 1

        # Process second time
        sync_engine._process_developer("dupeuser", "OtherCo", "otherco")
        assert sync_engine.stats.developers_skipped == 1
        assert sync_engine.stats.developers_created == 1  # Still 1

    def test_process_developer_handles_profile_fetch_error(self, sync_engine, mock_client):
        """Test handling when profile fetch fails."""
        mock_client.get_user_profile.side_effect = NotFoundError("User not found")

        is_new = sync_engine._process_developer("ghostuser", "TestCo", "testco")

        assert is_new is False
        assert sync_engine.stats.developers_skipped == 1

    def test_sync_company_fetches_members_and_contributors(self, sync_engine, mock_client, test_company):
        """Test that sync_company fetches both members and contributors."""
        mock_client.get_org_members.return_value = [{"login": "member1"}]
        mock_client.get_org_repos.return_value = [{"name": "repo1"}]
        mock_client.get_repo_contributors.return_value = [{"login": "contributor1"}]
        mock_client.get_user_profile.return_value = {"login": "test", "name": "Test"}

        member_count, contributor_count = sync_engine._sync_company(test_company)

        assert member_count == 1
        assert contributor_count == 1
        mock_client.get_org_members.assert_called_once()
        mock_client.get_org_repos.assert_called_once()
        mock_client.get_repo_contributors.assert_called_once()

    def test_sync_companies_processes_all(self, sync_engine, mock_client, db_path):
        """Test syncing multiple companies."""
        companies = [
            co.Company(name="Co1", github_org="co1", category=co.CATEGORY_PAYMENTS),
            co.Company(name="Co2", github_org="co2", category=co.CATEGORY_PAYMENTS),
        ]

        mock_client.get_org_members.return_value = []
        mock_client.get_org_repos.return_value = []

        stats = sync_engine.sync_companies(companies)

        assert stats.companies_processed == 2
        assert mock_client.get_org_members.call_count == 2

    def test_sync_companies_respects_resume_from(self, sync_engine, mock_client, db_path):
        """Test resume capability skips already processed companies."""
        companies = [
            co.Company(name="Co1", github_org="co1", category=co.CATEGORY_PAYMENTS),
            co.Company(name="Co2", github_org="co2", category=co.CATEGORY_PAYMENTS),
            co.Company(name="Co3", github_org="co3", category=co.CATEGORY_PAYMENTS),
        ]

        mock_client.get_org_members.return_value = []
        mock_client.get_org_repos.return_value = []

        stats = sync_engine.sync_companies(companies, resume_from=1)

        # Should only process Co2 and Co3
        assert stats.companies_processed == 2

    def test_sync_company_by_name_finds_company(self, sync_engine, mock_client, db_path):
        """Test syncing by company name."""
        mock_client.get_org_members.return_value = []
        mock_client.get_org_repos.return_value = []

        # Use a real company name from the list
        stats = sync_engine.sync_company_by_name("Stripe")

        assert stats.companies_processed == 1

    def test_sync_company_by_name_not_found(self, sync_engine):
        """Test error when company name not found."""
        with pytest.raises(ValueError, match="Company not found"):
            sync_engine.sync_company_by_name("NonExistentCompany")

    def test_sync_handles_company_failure(self, sync_engine, mock_client, db_path):
        """Test that company failures are tracked but don't stop sync."""
        companies = [
            co.Company(name="Co1", github_org="co1", category=co.CATEGORY_PAYMENTS),
            co.Company(name="Co2", github_org="co2", category=co.CATEGORY_PAYMENTS),
        ]

        # First company fails, second succeeds
        mock_client.get_org_members.side_effect = [
            Exception("Network error"),
            [],
        ]
        mock_client.get_org_repos.return_value = []

        stats = sync_engine.sync_companies(companies)

        assert stats.companies_failed == 1
        assert stats.companies_processed == 1


# =============================================================================
# Snapshot Tests
# =============================================================================

class TestSnapshotOperations:
    """Tests for snapshot database operations."""

    def test_create_snapshot(self, db_path):
        """Test creating a snapshot."""
        db.create_developer("snapshotuser", db_path=db_path)

        snapshot = db.create_snapshot(
            github_username="snapshotuser",
            bio="Test bio",
            companies=["TestCo"],
            db_path=db_path
        )

        assert snapshot["github_username"] == "snapshotuser"
        assert snapshot["bio"] == "Test bio"
        assert snapshot["companies"] == ["TestCo"]
        assert snapshot["snapshot_at"] is not None

    def test_get_latest_snapshot(self, db_path):
        """Test getting latest snapshot."""
        db.create_developer("multisnap", db_path=db_path)

        db.create_snapshot("multisnap", bio="First", db_path=db_path)
        db.create_snapshot("multisnap", bio="Second", db_path=db_path)
        db.create_snapshot("multisnap", bio="Third", db_path=db_path)

        latest = db.get_latest_snapshot("multisnap", db_path=db_path)
        assert latest["bio"] == "Third"

    def test_list_snapshots(self, db_path):
        """Test listing snapshots for a developer."""
        db.create_developer("listsnap", db_path=db_path)

        db.create_snapshot("listsnap", bio="One", db_path=db_path)
        db.create_snapshot("listsnap", bio="Two", db_path=db_path)

        snapshots = db.list_snapshots("listsnap", db_path=db_path)
        assert len(snapshots) == 2

    def test_count_functions(self, db_path):
        """Test count functions."""
        assert db.count_developers(db_path=db_path) == 0
        assert db.count_snapshots(db_path=db_path) == 0

        db.create_developer("countuser", db_path=db_path)
        db.create_snapshot("countuser", db_path=db_path)

        assert db.count_developers(db_path=db_path) == 1
        assert db.count_snapshots(db_path=db_path) == 1


# =============================================================================
# CLI Tests
# =============================================================================

class TestCLI:
    """Tests for CLI interface."""

    def test_parser_requires_action(self):
        """Test that parser requires --all, --company, or --list-companies."""
        parser = create_parser()
        with pytest.raises(SystemExit):
            parser.parse_args([])

    def test_parser_all_flag(self):
        """Test --all flag parsing."""
        parser = create_parser()
        args = parser.parse_args(["--all"])
        assert args.all is True
        assert args.company is None

    def test_parser_company_flag(self):
        """Test --company flag parsing."""
        parser = create_parser()
        args = parser.parse_args(["--company", "Stripe"])
        assert args.company == "Stripe"
        assert args.all is False

    def test_parser_list_companies_flag(self):
        """Test --list-companies flag parsing."""
        parser = create_parser()
        args = parser.parse_args(["--list-companies"])
        assert args.list_companies is True

    def test_parser_verbose_flag(self):
        """Test --verbose flag parsing."""
        parser = create_parser()
        args = parser.parse_args(["--all", "--verbose"])
        assert args.verbose is True

    def test_parser_dry_run_flag(self):
        """Test --dry-run flag parsing."""
        parser = create_parser()
        args = parser.parse_args(["--all", "--dry-run"])
        assert args.dry_run is True

    def test_parser_top_repos(self):
        """Test --top-repos option."""
        parser = create_parser()
        args = parser.parse_args(["--all", "--top-repos", "10"])
        assert args.top_repos == 10

    def test_parser_resume_from(self):
        """Test --resume-from option."""
        parser = create_parser()
        args = parser.parse_args(["--all", "--resume-from", "5"])
        assert args.resume_from == 5

    def test_parser_mutual_exclusion(self):
        """Test that --all and --company are mutually exclusive."""
        parser = create_parser()
        with pytest.raises(SystemExit):
            parser.parse_args(["--all", "--company", "Stripe"])

    def test_main_list_companies(self, capsys):
        """Test --list-companies command."""
        result = main(["--list-companies"])
        assert result == 0
        captured = capsys.readouterr()
        assert "Tracked Companies" in captured.out
        assert "Stripe" in captured.out

    def test_main_dry_run_all(self, capsys):
        """Test --dry-run with --all."""
        result = main(["--all", "--dry-run"])
        assert result == 0
        captured = capsys.readouterr()
        assert "DRY RUN" in captured.out
        assert "Would sync" in captured.out

    def test_main_dry_run_company(self, capsys):
        """Test --dry-run with --company."""
        result = main(["--company", "Stripe", "--dry-run"])
        assert result == 0
        captured = capsys.readouterr()
        assert "Would sync" in captured.out
        assert "Stripe" in captured.out

    def test_main_dry_run_company_not_found(self, capsys):
        """Test --dry-run with non-existent company."""
        result = main(["--company", "NonExistent", "--dry-run"])
        assert result == 1
        captured = capsys.readouterr()
        assert "not found" in captured.out


# =============================================================================
# Integration Tests
# =============================================================================

class TestIntegration:
    """Integration tests for the sync module."""

    def test_full_sync_flow(self, db_path):
        """Test complete sync flow with mocked GitHub client."""
        mock_client = MagicMock(spec=GitHubClient)
        mock_client.is_authenticated = True
        mock_client.rate_limit = MagicMock()
        mock_client.rate_limit.is_exhausted.return_value = False

        # Mock API responses
        mock_client.get_org_members.return_value = [
            {"login": "member1", "id": 1},
            {"login": "member2", "id": 2},
        ]
        mock_client.get_org_repos.return_value = [
            {"name": "repo1"},
        ]
        mock_client.get_repo_contributors.return_value = [
            {"login": "contrib1", "id": 3},
            {"login": "member1", "id": 1},  # Duplicate
        ]
        mock_client.get_user_profile.side_effect = lambda u: {
            "login": u,
            "name": f"Name {u}",
            "bio": f"Bio of {u}",
            "avatar_url": f"https://example.com/{u}.png",
        }

        engine = SyncEngine(
            client=mock_client,
            db_path=db_path,
            progress=SilentProgress(),
        )

        companies = [
            co.Company(name="TestCo", github_org="testco", category=co.CATEGORY_PAYMENTS),
        ]

        stats = engine.sync_companies(companies)

        # Verify stats
        assert stats.companies_processed == 1
        assert stats.developers_created == 3  # member1, member2, contrib1
        assert stats.snapshots_created == 3

        # Verify database
        assert db.count_developers(db_path=db_path) == 3
        assert db.count_snapshots(db_path=db_path) == 3

        # Verify developer records
        dev = db.get_developer("member1", db_path=db_path)
        assert dev is not None
        assert "TestCo" in dev["companies"]

        # Verify snapshot records
        snapshot = db.get_latest_snapshot("member1", db_path=db_path)
        assert snapshot is not None
        assert "Bio of member1" in snapshot["bio"]
