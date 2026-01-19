"""Tests for the digest module."""

import os
import tempfile
from datetime import datetime, timedelta, timezone
from unittest.mock import patch, MagicMock

import pytest

from fintech_tracker.database import (
    init_schema,
    create_developer,
    create_alert,
    add_to_watch_list,
)
from fintech_tracker.digest import (
    DigestConfig,
    DigestData,
    gather_digest_data,
    get_alerts_since,
    get_watch_list_activity,
    enrich_alert_with_developer,
    score_alert_importance,
    generate_digest_html,
    generate_digest_text,
    get_alert_type_display,
    format_alert_context,
    main,
)


@pytest.fixture
def db_path():
    """Create a temporary database for testing."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        path = f.name
    init_schema(path)
    yield path
    # Cleanup
    if os.path.exists(path):
        os.unlink(path)


@pytest.fixture
def populated_db(db_path):
    """Create a database with sample data."""
    # Create developers
    create_developer(
        "dev1",
        name="Developer One",
        bio="Building something new",
        companies=["Stripe"],
        db_path=db_path
    )
    create_developer(
        "dev2",
        name="Developer Two",
        bio="Software engineer",
        companies=["Plaid", "Square"],
        db_path=db_path
    )
    create_developer(
        "dev3",
        name="Developer Three",
        companies=["Coinbase"],
        db_path=db_path
    )

    # Create alerts
    create_alert(
        "dev1",
        "left_org",
        details={"orgs_left": ["Stripe"], "previous_companies": ["Stripe"]},
        db_path=db_path
    )
    create_alert(
        "dev1",
        "bio_changed",
        details={
            "old_bio": "Engineer at Stripe",
            "new_bio": "Building something new",
            "reason": "Bio now contains: building",
            "relevance_score": 70,
            "matched_patterns": ["building"],
        },
        db_path=db_path
    )
    create_alert(
        "dev2",
        "new_project",
        details={
            "repo_count": 3,
            "repos": [
                {"name": "project-alpha", "description": "New startup"},
                {"name": "project-beta", "description": "Another project"},
                {"name": "project-gamma", "description": "Third project"},
            ],
        },
        db_path=db_path
    )

    # Add to watch list
    add_to_watch_list("dev1", notes="Interesting signals", db_path=db_path)

    return db_path


# =============================================================================
# Configuration Tests
# =============================================================================

class TestDigestConfig:
    """Tests for DigestConfig."""

    def test_default_values(self):
        """Test default configuration values."""
        config = DigestConfig()
        assert config.recipient_email is None
        assert config.from_email == "noreply@fintech-tracker.local"
        assert config.dashboard_url == "http://localhost:8501"
        assert config.resend_api_key is None
        assert config.smtp_host is None
        assert config.smtp_port == 587
        assert config.smtp_use_tls is True

    def test_from_environment(self):
        """Test configuration from environment variables."""
        env_vars = {
            "DIGEST_RECIPIENT_EMAIL": "test@example.com",
            "DIGEST_FROM_EMAIL": "sender@example.com",
            "DASHBOARD_URL": "https://dashboard.example.com",
            "RESEND_API_KEY": "test_api_key",
            "SMTP_HOST": "smtp.example.com",
            "SMTP_PORT": "465",
            "SMTP_USERNAME": "user",
            "SMTP_PASSWORD": "pass",
            "SMTP_USE_TLS": "false",
        }

        with patch.dict(os.environ, env_vars, clear=False):
            config = DigestConfig.from_environment()

        assert config.recipient_email == "test@example.com"
        assert config.from_email == "sender@example.com"
        assert config.dashboard_url == "https://dashboard.example.com"
        assert config.resend_api_key == "test_api_key"
        assert config.smtp_host == "smtp.example.com"
        assert config.smtp_port == 465
        assert config.smtp_username == "user"
        assert config.smtp_password == "pass"
        assert config.smtp_use_tls is False

    def test_can_send_email_with_resend(self):
        """Test can_send_email with Resend configured."""
        config = DigestConfig(resend_api_key="test_key")
        assert config.can_send_email() is True

    def test_can_send_email_with_smtp(self):
        """Test can_send_email with SMTP configured."""
        config = DigestConfig(
            smtp_host="smtp.example.com",
            smtp_username="user",
            smtp_password="pass"
        )
        assert config.can_send_email() is True

    def test_can_send_email_not_configured(self):
        """Test can_send_email when nothing is configured."""
        config = DigestConfig()
        assert config.can_send_email() is False

    def test_can_send_email_partial_smtp(self):
        """Test can_send_email with partial SMTP config."""
        config = DigestConfig(smtp_host="smtp.example.com")
        assert config.can_send_email() is False


# =============================================================================
# Data Gathering Tests
# =============================================================================

class TestDataGathering:
    """Tests for data gathering functions."""

    def test_get_alerts_since_empty_db(self, db_path):
        """Test getting alerts from empty database."""
        since = datetime.now(timezone.utc) - timedelta(days=7)
        alerts = get_alerts_since(since, db_path=db_path)
        assert alerts == []

    def test_get_alerts_since_with_data(self, populated_db):
        """Test getting alerts with data."""
        since = datetime.now(timezone.utc) - timedelta(days=7)
        alerts = get_alerts_since(since, db_path=populated_db)
        assert len(alerts) == 3

    def test_get_alerts_since_filters_old(self, populated_db):
        """Test that old alerts are filtered out."""
        # Use future date so all alerts are "old"
        since = datetime.now(timezone.utc) + timedelta(days=1)
        alerts = get_alerts_since(since, db_path=populated_db)
        assert alerts == []

    def test_get_watch_list_activity(self, populated_db):
        """Test getting watch list activity."""
        since = datetime.now(timezone.utc) - timedelta(days=7)
        watch_alerts, new_entries = get_watch_list_activity(
            since,
            db_path=populated_db
        )

        # dev1 is on watch list and has alerts
        assert len(watch_alerts) >= 1
        # dev1 was added recently
        assert len(new_entries) == 1

    def test_enrich_alert_with_developer(self, populated_db):
        """Test enriching alert with developer info."""
        alert = {
            "developer_username": "dev1",
            "alert_type": "left_org",
        }

        enriched = enrich_alert_with_developer(alert, db_path=populated_db)

        assert enriched["developer_name"] == "Developer One"
        assert enriched["github_url"] == "https://github.com/dev1"
        assert "Stripe" in enriched["developer_companies"]

    def test_enrich_alert_missing_developer(self, db_path):
        """Test enriching alert when developer doesn't exist."""
        alert = {
            "developer_username": "unknown_user",
            "alert_type": "left_org",
        }

        enriched = enrich_alert_with_developer(alert, db_path=db_path)

        assert enriched["developer_name"] == "unknown_user"
        assert enriched["developer_companies"] == []


class TestAlertScoring:
    """Tests for alert importance scoring."""

    def test_score_left_org_alert(self):
        """Test scoring for left_org alert."""
        alert = {"alert_type": "left_org", "status": "new"}
        score = score_alert_importance(alert)
        assert score >= 100  # Base score for left_org

    def test_score_bio_changed_with_relevance(self):
        """Test scoring for bio_changed with relevance score."""
        alert = {
            "alert_type": "bio_changed",
            "status": "new",
            "details": {"relevance_score": 90}
        }
        score = score_alert_importance(alert)
        assert score >= 70 + 90  # Base + relevance

    def test_score_new_project_with_repos(self):
        """Test scoring for new_project with multiple repos."""
        alert = {
            "alert_type": "new_project",
            "status": "new",
            "details": {"repo_count": 5}
        }
        score = score_alert_importance(alert)
        assert score >= 50 + 25  # Base + repo bonus

    def test_score_watching_status_bonus(self):
        """Test scoring bonus for watching status."""
        alert1 = {"alert_type": "left_org", "status": "new"}
        alert2 = {"alert_type": "left_org", "status": "watching"}

        score1 = score_alert_importance(alert1)
        score2 = score_alert_importance(alert2)

        assert score2 > score1  # Watching gets higher score


class TestGatherDigestData:
    """Tests for gather_digest_data function."""

    def test_gather_empty_db(self, db_path):
        """Test gathering from empty database."""
        data = gather_digest_data(db_path=db_path)

        assert data.total_alerts_this_week == 0
        assert data.developers_with_signals == 0
        assert data.watch_list_count == 0
        assert data.top_alerts == []
        assert data.period_start is not None
        assert data.period_end is not None

    def test_gather_with_data(self, populated_db):
        """Test gathering with populated database."""
        data = gather_digest_data(db_path=populated_db)

        assert data.total_alerts_this_week == 3
        assert data.developers_with_signals == 2  # dev1 and dev2
        assert data.watch_list_count == 1
        assert len(data.top_alerts) <= 5
        assert len(data.top_alerts) == 3

    def test_gather_top_alerts_sorted(self, populated_db):
        """Test that top alerts are sorted by importance."""
        data = gather_digest_data(db_path=populated_db)

        # Verify alerts are sorted by score (descending)
        scores = [score_alert_importance(a) for a in data.top_alerts]
        assert scores == sorted(scores, reverse=True)


# =============================================================================
# Template Generation Tests
# =============================================================================

class TestAlertDisplay:
    """Tests for alert display helpers."""

    def test_get_alert_type_display_left_org(self):
        """Test display for left_org type."""
        display, color = get_alert_type_display("left_org")
        assert display == "Left Organization"
        assert color.startswith("#")

    def test_get_alert_type_display_bio_changed(self):
        """Test display for bio_changed type."""
        display, color = get_alert_type_display("bio_changed")
        assert display == "Bio Changed"

    def test_get_alert_type_display_new_project(self):
        """Test display for new_project type."""
        display, color = get_alert_type_display("new_project")
        assert display == "New Project"

    def test_get_alert_type_display_unknown(self):
        """Test display for unknown type."""
        display, color = get_alert_type_display("unknown_type")
        assert display == "unknown_type"

    def test_format_alert_context_left_org(self):
        """Test context formatting for left_org."""
        alert = {
            "alert_type": "left_org",
            "details": {"orgs_left": ["Stripe", "Plaid"]}
        }
        context = format_alert_context(alert)
        assert "Stripe" in context
        assert "Plaid" in context

    def test_format_alert_context_bio_changed(self):
        """Test context formatting for bio_changed."""
        alert = {
            "alert_type": "bio_changed",
            "details": {
                "reason": "Bio now contains: building",
                "relevance_score": 75
            }
        }
        context = format_alert_context(alert)
        assert "building" in context
        assert "75" in context

    def test_format_alert_context_new_project(self):
        """Test context formatting for new_project."""
        alert = {
            "alert_type": "new_project",
            "details": {
                "repo_count": 3,
                "repos": [
                    {"name": "project-alpha"},
                    {"name": "project-beta"},
                ]
            }
        }
        context = format_alert_context(alert)
        assert "3" in context
        assert "project-alpha" in context


class TestHTMLGeneration:
    """Tests for HTML email generation."""

    def test_generate_html_empty_db(self, db_path):
        """Test HTML generation with empty database."""
        html = generate_digest_html(db_path=db_path)

        assert "<!DOCTYPE html>" in html
        assert "Fintech Developer Tracker" in html
        assert "Weekly Digest" in html
        assert "No alerts this week" in html

    def test_generate_html_with_data(self, populated_db):
        """Test HTML generation with populated database."""
        html = generate_digest_html(db_path=populated_db)

        assert "<!DOCTYPE html>" in html
        assert "@dev1" in html or "dev1" in html
        assert "Left Organization" in html
        assert "View Full Dashboard" in html

    def test_generate_html_contains_stats(self, populated_db):
        """Test that HTML contains stats section."""
        html = generate_digest_html(db_path=populated_db)

        assert "New Alerts" in html
        assert "Developers" in html
        assert "Watch List" in html

    def test_generate_html_with_custom_config(self, db_path):
        """Test HTML generation with custom config."""
        config = DigestConfig(
            dashboard_url="https://custom-dashboard.example.com"
        )
        html = generate_digest_html(db_path=db_path, config=config)

        assert "https://custom-dashboard.example.com" in html


class TestTextGeneration:
    """Tests for plain text email generation."""

    def test_generate_text_empty_db(self, db_path):
        """Test text generation with empty database."""
        text = generate_digest_text(db_path=db_path)

        assert "FINTECH DEVELOPER TRACKER" in text
        assert "WEEKLY DIGEST" in text
        assert "No alerts this week" in text

    def test_generate_text_with_data(self, populated_db):
        """Test text generation with populated database."""
        text = generate_digest_text(db_path=populated_db)

        assert "@dev1" in text
        assert "Left Organization" in text
        assert "https://github.com/" in text

    def test_generate_text_contains_stats(self, populated_db):
        """Test that text contains stats section."""
        text = generate_digest_text(db_path=populated_db)

        assert "New Alerts:" in text
        assert "Developers w/Signals:" in text
        assert "On Watch List:" in text

    def test_generate_text_with_custom_config(self, db_path):
        """Test text generation with custom config."""
        config = DigestConfig(
            dashboard_url="https://custom-dashboard.example.com"
        )
        text = generate_digest_text(db_path=db_path, config=config)

        assert "https://custom-dashboard.example.com" in text


# =============================================================================
# CLI Tests
# =============================================================================

class TestCLI:
    """Tests for CLI interface."""

    def test_cli_preview_text(self, populated_db, capsys):
        """Test CLI preview mode with text output."""
        result = main(["--preview", "--db-path", populated_db])

        assert result == 0
        captured = capsys.readouterr()
        assert "FINTECH DEVELOPER TRACKER" in captured.out
        assert "Configuration Status" in captured.out

    def test_cli_preview_html(self, populated_db, capsys):
        """Test CLI preview mode with HTML output."""
        result = main(["--preview", "--html", "--db-path", populated_db])

        assert result == 0
        captured = capsys.readouterr()
        assert "<!DOCTYPE html>" in captured.out

    def test_cli_send_no_recipient(self, db_path, capsys):
        """Test CLI send mode without recipient."""
        with patch.dict(os.environ, {}, clear=True):
            # Clear any existing env vars
            for key in ["DIGEST_RECIPIENT_EMAIL", "RESEND_API_KEY"]:
                os.environ.pop(key, None)

            result = main(["--send", "--db-path", db_path])

        assert result == 1
        captured = capsys.readouterr()
        assert "No recipient" in captured.out or "not configured" in captured.out

    def test_cli_send_no_email_config(self, db_path, capsys):
        """Test CLI send mode without email configuration."""
        env_vars = {
            "DIGEST_RECIPIENT_EMAIL": "test@example.com",
        }
        # Ensure Resend and SMTP are not configured
        env_clear = {
            "RESEND_API_KEY": "",
            "SMTP_HOST": "",
        }

        with patch.dict(os.environ, {**env_vars}, clear=False):
            for key in ["RESEND_API_KEY", "SMTP_HOST"]:
                os.environ.pop(key, None)

            result = main(["--send", "--db-path", db_path])

        assert result == 1
        captured = capsys.readouterr()
        assert "not configured" in captured.out


# =============================================================================
# Integration Tests
# =============================================================================

class TestDigestIntegration:
    """Integration tests for the digest system."""

    def test_full_digest_generation(self, populated_db):
        """Test complete digest generation flow."""
        config = DigestConfig(
            dashboard_url="https://example.com/dashboard"
        )

        # Generate both formats
        html = generate_digest_html(db_path=populated_db, config=config)
        text = generate_digest_text(db_path=populated_db, config=config)

        # Both should have consistent data
        assert "@dev1" in html and "@dev1" in text
        assert "Left Organization" in html and "Left Organization" in text

    def test_digest_data_consistency(self, populated_db):
        """Test that digest data is consistent across calls."""
        data1 = gather_digest_data(db_path=populated_db)
        data2 = gather_digest_data(db_path=populated_db)

        assert data1.total_alerts_this_week == data2.total_alerts_this_week
        assert data1.developers_with_signals == data2.developers_with_signals
        assert data1.watch_list_count == data2.watch_list_count
        assert len(data1.top_alerts) == len(data2.top_alerts)
