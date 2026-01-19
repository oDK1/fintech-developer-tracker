"""Tests for the database module."""

import os
import tempfile
import pytest

from fintech_tracker.database import (
    # Schema
    init_schema,
    get_connection,
    # Developer CRUD
    create_developer,
    get_developer,
    update_developer,
    delete_developer,
    list_developers,
    # Alert CRUD
    create_alert,
    get_alert,
    update_alert_status,
    delete_alert,
    list_alerts,
    ALERT_TYPES,
    ALERT_STATUSES,
    # Watch List CRUD
    add_to_watch_list,
    get_watch_list_entry,
    update_watch_list_notes,
    remove_from_watch_list,
    list_watch_list,
    is_on_watch_list,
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


# =============================================================================
# Schema Tests
# =============================================================================

class TestSchema:
    """Tests for schema initialization."""

    def test_init_schema_creates_tables(self, db_path):
        """Test that init_schema creates all required tables."""
        with get_connection(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT name FROM sqlite_master
                WHERE type='table'
                ORDER BY name
            """)
            tables = [row[0] for row in cursor.fetchall()]

        assert "developers" in tables
        assert "alerts" in tables
        assert "watch_list" in tables

    def test_init_schema_creates_indexes(self, db_path):
        """Test that init_schema creates required indexes."""
        with get_connection(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT name FROM sqlite_master
                WHERE type='index' AND name NOT LIKE 'sqlite_%'
                ORDER BY name
            """)
            indexes = [row[0] for row in cursor.fetchall()]

        assert "idx_developers_last_checked" in indexes
        assert "idx_alerts_status" in indexes
        assert "idx_alerts_detected_at" in indexes
        assert "idx_alerts_developer" in indexes
        assert "idx_alerts_type" in indexes
        assert "idx_watch_list_added_at" in indexes

    def test_init_schema_is_idempotent(self, db_path):
        """Test that init_schema can be called multiple times safely."""
        # Call init_schema again (already called in fixture)
        init_schema(db_path)
        init_schema(db_path)

        # Should still work
        with get_connection(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = [row[0] for row in cursor.fetchall()]

        assert "developers" in tables

    def test_foreign_keys_enabled(self, db_path):
        """Test that foreign key constraints are enabled."""
        with get_connection(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("PRAGMA foreign_keys")
            result = cursor.fetchone()[0]
        assert result == 1


# =============================================================================
# Developer CRUD Tests
# =============================================================================

class TestDeveloperCRUD:
    """Tests for developer CRUD operations."""

    def test_create_developer_minimal(self, db_path):
        """Test creating a developer with only required fields."""
        dev = create_developer("testuser", db_path=db_path)

        assert dev["github_username"] == "testuser"
        assert dev["name"] is None
        assert dev["companies"] is None
        assert dev["first_seen_at"] is not None
        assert dev["last_checked_at"] is not None

    def test_create_developer_full(self, db_path):
        """Test creating a developer with all fields."""
        dev = create_developer(
            github_username="fulluser",
            name="Full User",
            avatar_url="https://example.com/avatar.png",
            bio="A test developer",
            companies=["Stripe", "Plaid"],
            db_path=db_path
        )

        assert dev["github_username"] == "fulluser"
        assert dev["name"] == "Full User"
        assert dev["avatar_url"] == "https://example.com/avatar.png"
        assert dev["bio"] == "A test developer"
        assert dev["companies"] == ["Stripe", "Plaid"]

    def test_get_developer_exists(self, db_path):
        """Test getting an existing developer."""
        create_developer("gettest", name="Get Test", db_path=db_path)
        dev = get_developer("gettest", db_path=db_path)

        assert dev is not None
        assert dev["github_username"] == "gettest"
        assert dev["name"] == "Get Test"

    def test_get_developer_not_exists(self, db_path):
        """Test getting a non-existent developer."""
        dev = get_developer("nonexistent", db_path=db_path)
        assert dev is None

    def test_update_developer(self, db_path):
        """Test updating a developer."""
        create_developer("updatetest", name="Original", db_path=db_path)

        updated = update_developer(
            "updatetest",
            name="Updated Name",
            bio="New bio",
            companies=["NewCo"],
            db_path=db_path
        )

        assert updated["name"] == "Updated Name"
        assert updated["bio"] == "New bio"
        assert updated["companies"] == ["NewCo"]

    def test_update_developer_partial(self, db_path):
        """Test partial update preserves other fields."""
        create_developer(
            "partialtest",
            name="Original",
            bio="Original bio",
            db_path=db_path
        )

        updated = update_developer("partialtest", name="New Name", db_path=db_path)

        assert updated["name"] == "New Name"
        assert updated["bio"] == "Original bio"  # Should be preserved

    def test_update_developer_not_exists(self, db_path):
        """Test updating non-existent developer returns None."""
        result = update_developer("nonexistent", name="Test", db_path=db_path)
        assert result is None

    def test_delete_developer(self, db_path):
        """Test deleting a developer."""
        create_developer("deletetest", db_path=db_path)

        result = delete_developer("deletetest", db_path=db_path)
        assert result is True

        dev = get_developer("deletetest", db_path=db_path)
        assert dev is None

    def test_delete_developer_not_exists(self, db_path):
        """Test deleting non-existent developer returns False."""
        result = delete_developer("nonexistent", db_path=db_path)
        assert result is False

    def test_list_developers_empty(self, db_path):
        """Test listing when no developers exist."""
        devs = list_developers(db_path=db_path)
        assert devs == []

    def test_list_developers_all(self, db_path):
        """Test listing all developers."""
        create_developer("user1", db_path=db_path)
        create_developer("user2", db_path=db_path)
        create_developer("user3", db_path=db_path)

        devs = list_developers(db_path=db_path)
        assert len(devs) == 3

    def test_list_developers_by_company(self, db_path):
        """Test filtering developers by company."""
        create_developer("stripe_dev", companies=["Stripe"], db_path=db_path)
        create_developer("plaid_dev", companies=["Plaid"], db_path=db_path)
        create_developer("both_dev", companies=["Stripe", "Plaid"], db_path=db_path)

        stripe_devs = list_developers(company="Stripe", db_path=db_path)
        assert len(stripe_devs) == 2

        plaid_devs = list_developers(company="Plaid", db_path=db_path)
        assert len(plaid_devs) == 2

    def test_list_developers_pagination(self, db_path):
        """Test pagination of developer list."""
        for i in range(5):
            create_developer(f"user{i}", db_path=db_path)

        page1 = list_developers(limit=2, offset=0, db_path=db_path)
        page2 = list_developers(limit=2, offset=2, db_path=db_path)

        assert len(page1) == 2
        assert len(page2) == 2
        assert page1[0]["github_username"] != page2[0]["github_username"]

    def test_create_developer_duplicate(self, db_path):
        """Test that creating duplicate developer raises error."""
        create_developer("duplicate", db_path=db_path)

        with pytest.raises(Exception):  # sqlite3.IntegrityError
            create_developer("duplicate", db_path=db_path)


# =============================================================================
# Alert CRUD Tests
# =============================================================================

class TestAlertCRUD:
    """Tests for alert CRUD operations."""

    @pytest.fixture
    def developer(self, db_path):
        """Create a developer for alert tests."""
        return create_developer("alertdev", db_path=db_path)

    def test_create_alert_minimal(self, db_path, developer):
        """Test creating an alert with minimal fields."""
        alert = create_alert(
            developer_username="alertdev",
            alert_type="left_org",
            db_path=db_path
        )

        assert alert["id"] is not None
        assert alert["developer_username"] == "alertdev"
        assert alert["alert_type"] == "left_org"
        assert alert["status"] == "new"
        assert alert["detected_at"] is not None

    def test_create_alert_full(self, db_path, developer):
        """Test creating an alert with all fields."""
        alert = create_alert(
            developer_username="alertdev",
            alert_type="bio_changed",
            details={"old_bio": "Old", "new_bio": "New"},
            status="reviewed",
            db_path=db_path
        )

        assert alert["alert_type"] == "bio_changed"
        assert alert["details"] == {"old_bio": "Old", "new_bio": "New"}
        assert alert["status"] == "reviewed"

    def test_create_alert_invalid_type(self, db_path, developer):
        """Test that invalid alert type raises error."""
        with pytest.raises(ValueError, match="Invalid alert_type"):
            create_alert(
                developer_username="alertdev",
                alert_type="invalid_type",
                db_path=db_path
            )

    def test_create_alert_invalid_status(self, db_path, developer):
        """Test that invalid status raises error."""
        with pytest.raises(ValueError, match="Invalid status"):
            create_alert(
                developer_username="alertdev",
                alert_type="left_org",
                status="invalid_status",
                db_path=db_path
            )

    def test_get_alert(self, db_path, developer):
        """Test getting an alert by ID."""
        created = create_alert(
            developer_username="alertdev",
            alert_type="new_project",
            db_path=db_path
        )

        alert = get_alert(created["id"], db_path=db_path)
        assert alert is not None
        assert alert["id"] == created["id"]

    def test_get_alert_not_exists(self, db_path):
        """Test getting non-existent alert returns None."""
        alert = get_alert(99999, db_path=db_path)
        assert alert is None

    def test_update_alert_status(self, db_path, developer):
        """Test updating alert status."""
        alert = create_alert(
            developer_username="alertdev",
            alert_type="left_org",
            db_path=db_path
        )
        assert alert["status"] == "new"

        updated = update_alert_status(alert["id"], "reviewed", db_path=db_path)
        assert updated["status"] == "reviewed"

    def test_update_alert_status_invalid(self, db_path, developer):
        """Test updating alert with invalid status raises error."""
        alert = create_alert(
            developer_username="alertdev",
            alert_type="left_org",
            db_path=db_path
        )

        with pytest.raises(ValueError, match="Invalid status"):
            update_alert_status(alert["id"], "invalid", db_path=db_path)

    def test_update_alert_status_not_exists(self, db_path):
        """Test updating non-existent alert returns None."""
        result = update_alert_status(99999, "reviewed", db_path=db_path)
        assert result is None

    def test_delete_alert(self, db_path, developer):
        """Test deleting an alert."""
        alert = create_alert(
            developer_username="alertdev",
            alert_type="left_org",
            db_path=db_path
        )

        result = delete_alert(alert["id"], db_path=db_path)
        assert result is True

        assert get_alert(alert["id"], db_path=db_path) is None

    def test_delete_alert_not_exists(self, db_path):
        """Test deleting non-existent alert returns False."""
        result = delete_alert(99999, db_path=db_path)
        assert result is False

    def test_list_alerts_empty(self, db_path):
        """Test listing when no alerts exist."""
        alerts = list_alerts(db_path=db_path)
        assert alerts == []

    def test_list_alerts_all(self, db_path, developer):
        """Test listing all alerts."""
        for _ in range(3):
            create_alert("alertdev", "left_org", db_path=db_path)

        alerts = list_alerts(db_path=db_path)
        assert len(alerts) == 3

    def test_list_alerts_by_developer(self, db_path):
        """Test filtering alerts by developer."""
        create_developer("dev1", db_path=db_path)
        create_developer("dev2", db_path=db_path)

        create_alert("dev1", "left_org", db_path=db_path)
        create_alert("dev1", "bio_changed", db_path=db_path)
        create_alert("dev2", "new_project", db_path=db_path)

        dev1_alerts = list_alerts(developer_username="dev1", db_path=db_path)
        assert len(dev1_alerts) == 2

    def test_list_alerts_by_status(self, db_path, developer):
        """Test filtering alerts by status."""
        create_alert("alertdev", "left_org", status="new", db_path=db_path)
        create_alert("alertdev", "left_org", status="reviewed", db_path=db_path)
        create_alert("alertdev", "left_org", status="new", db_path=db_path)

        new_alerts = list_alerts(status="new", db_path=db_path)
        assert len(new_alerts) == 2

    def test_list_alerts_by_type(self, db_path, developer):
        """Test filtering alerts by type."""
        create_alert("alertdev", "left_org", db_path=db_path)
        create_alert("alertdev", "bio_changed", db_path=db_path)
        create_alert("alertdev", "left_org", db_path=db_path)

        left_org_alerts = list_alerts(alert_type="left_org", db_path=db_path)
        assert len(left_org_alerts) == 2

    def test_list_alerts_combined_filters(self, db_path, developer):
        """Test combining multiple filters."""
        create_alert("alertdev", "left_org", status="new", db_path=db_path)
        create_alert("alertdev", "left_org", status="reviewed", db_path=db_path)
        create_alert("alertdev", "bio_changed", status="new", db_path=db_path)

        alerts = list_alerts(
            developer_username="alertdev",
            alert_type="left_org",
            status="new",
            db_path=db_path
        )
        assert len(alerts) == 1


# =============================================================================
# Watch List CRUD Tests
# =============================================================================

class TestWatchListCRUD:
    """Tests for watch list CRUD operations."""

    @pytest.fixture
    def developer(self, db_path):
        """Create a developer for watch list tests."""
        return create_developer("watchdev", db_path=db_path)

    def test_add_to_watch_list_minimal(self, db_path, developer):
        """Test adding to watch list with minimal fields."""
        entry = add_to_watch_list("watchdev", db_path=db_path)

        assert entry["developer_username"] == "watchdev"
        assert entry["notes"] is None
        assert entry["added_at"] is not None

    def test_add_to_watch_list_with_notes(self, db_path, developer):
        """Test adding to watch list with notes."""
        entry = add_to_watch_list(
            "watchdev",
            notes="Interesting developer",
            db_path=db_path
        )

        assert entry["notes"] == "Interesting developer"

    def test_get_watch_list_entry(self, db_path, developer):
        """Test getting a watch list entry."""
        add_to_watch_list("watchdev", db_path=db_path)

        entry = get_watch_list_entry("watchdev", db_path=db_path)
        assert entry is not None
        assert entry["developer_username"] == "watchdev"

    def test_get_watch_list_entry_not_exists(self, db_path):
        """Test getting non-existent entry returns None."""
        entry = get_watch_list_entry("nonexistent", db_path=db_path)
        assert entry is None

    def test_update_watch_list_notes(self, db_path, developer):
        """Test updating watch list notes."""
        add_to_watch_list("watchdev", notes="Original", db_path=db_path)

        updated = update_watch_list_notes("watchdev", "Updated notes", db_path=db_path)
        assert updated["notes"] == "Updated notes"

    def test_update_watch_list_notes_not_exists(self, db_path):
        """Test updating non-existent entry returns None."""
        result = update_watch_list_notes("nonexistent", "Notes", db_path=db_path)
        assert result is None

    def test_remove_from_watch_list(self, db_path, developer):
        """Test removing from watch list."""
        add_to_watch_list("watchdev", db_path=db_path)

        result = remove_from_watch_list("watchdev", db_path=db_path)
        assert result is True

        entry = get_watch_list_entry("watchdev", db_path=db_path)
        assert entry is None

    def test_remove_from_watch_list_not_exists(self, db_path):
        """Test removing non-existent entry returns False."""
        result = remove_from_watch_list("nonexistent", db_path=db_path)
        assert result is False

    def test_list_watch_list_empty(self, db_path):
        """Test listing empty watch list."""
        entries = list_watch_list(db_path=db_path)
        assert entries == []

    def test_list_watch_list(self, db_path):
        """Test listing watch list entries."""
        create_developer("watch1", db_path=db_path)
        create_developer("watch2", db_path=db_path)

        add_to_watch_list("watch1", db_path=db_path)
        add_to_watch_list("watch2", db_path=db_path)

        entries = list_watch_list(db_path=db_path)
        assert len(entries) == 2

    def test_list_watch_list_pagination(self, db_path):
        """Test watch list pagination."""
        for i in range(5):
            create_developer(f"watch{i}", db_path=db_path)
            add_to_watch_list(f"watch{i}", db_path=db_path)

        page1 = list_watch_list(limit=2, offset=0, db_path=db_path)
        page2 = list_watch_list(limit=2, offset=2, db_path=db_path)

        assert len(page1) == 2
        assert len(page2) == 2

    def test_is_on_watch_list_true(self, db_path, developer):
        """Test is_on_watch_list returns True for watched developer."""
        add_to_watch_list("watchdev", db_path=db_path)
        assert is_on_watch_list("watchdev", db_path=db_path) is True

    def test_is_on_watch_list_false(self, db_path, developer):
        """Test is_on_watch_list returns False for unwatched developer."""
        assert is_on_watch_list("watchdev", db_path=db_path) is False

    def test_add_to_watch_list_duplicate(self, db_path, developer):
        """Test that adding duplicate to watch list raises error."""
        add_to_watch_list("watchdev", db_path=db_path)

        with pytest.raises(Exception):  # sqlite3.IntegrityError
            add_to_watch_list("watchdev", db_path=db_path)


# =============================================================================
# Edge Cases and Integration Tests
# =============================================================================

class TestEdgeCases:
    """Edge cases and integration tests."""

    def test_json_with_special_characters(self, db_path):
        """Test JSON fields handle special characters."""
        create_developer(
            "special",
            bio='Bio with "quotes" and \\backslash',
            companies=["Company with 'quotes'", "Another\\One"],
            db_path=db_path
        )

        dev = get_developer("special", db_path=db_path)
        assert dev["bio"] == 'Bio with "quotes" and \\backslash'
        assert "Company with 'quotes'" in dev["companies"]

    def test_empty_companies_list(self, db_path):
        """Test handling empty companies list."""
        create_developer("empty", companies=[], db_path=db_path)
        dev = get_developer("empty", db_path=db_path)
        assert dev["companies"] == []

    def test_alert_details_complex_json(self, db_path):
        """Test alert details with complex JSON."""
        create_developer("complexdev", db_path=db_path)

        alert = create_alert(
            "complexdev",
            "bio_changed",
            details={
                "old_bio": "Original bio",
                "new_bio": "New bio",
                "metadata": {
                    "source": "github_api",
                    "timestamp": "2024-01-15T10:30:00Z"
                }
            },
            db_path=db_path
        )

        retrieved = get_alert(alert["id"], db_path=db_path)
        assert retrieved["details"]["metadata"]["source"] == "github_api"

    def test_foreign_key_constraint_alerts(self, db_path):
        """Test that alerts require existing developer."""
        # This should fail due to foreign key constraint
        with pytest.raises(Exception):
            create_alert("nonexistent_dev", "left_org", db_path=db_path)

    def test_foreign_key_constraint_watch_list(self, db_path):
        """Test that watch list requires existing developer."""
        with pytest.raises(Exception):
            add_to_watch_list("nonexistent_dev", db_path=db_path)

    def test_cascade_behavior_manual(self, db_path):
        """Test that related records need manual cleanup."""
        # Create developer with alert and watch list entry
        create_developer("cascadetest", db_path=db_path)
        alert = create_alert("cascadetest", "left_org", db_path=db_path)
        add_to_watch_list("cascadetest", db_path=db_path)

        # Delete developer should fail due to foreign key
        with pytest.raises(Exception):
            delete_developer("cascadetest", db_path=db_path)

        # Clean up related records first
        delete_alert(alert["id"], db_path=db_path)
        remove_from_watch_list("cascadetest", db_path=db_path)

        # Now deletion should succeed
        result = delete_developer("cascadetest", db_path=db_path)
        assert result is True


class TestConstants:
    """Tests for module constants."""

    def test_alert_types_defined(self):
        """Test that alert types are properly defined."""
        assert "left_org" in ALERT_TYPES
        assert "bio_changed" in ALERT_TYPES
        assert "new_project" in ALERT_TYPES
        assert len(ALERT_TYPES) == 3

    def test_alert_statuses_defined(self):
        """Test that alert statuses are properly defined."""
        assert "new" in ALERT_STATUSES
        assert "reviewed" in ALERT_STATUSES
        assert "watching" in ALERT_STATUSES
        assert "dismissed" in ALERT_STATUSES
        assert len(ALERT_STATUSES) == 4
