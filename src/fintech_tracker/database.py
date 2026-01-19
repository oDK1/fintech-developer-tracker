"""
Database module for Fintech Developer Tracker.

Provides schema creation, connection management, and CRUD operations
for tracking developers, alerts, and watch lists.
"""

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Optional

# Default database path, configurable via FINTECH_TRACKER_DB env var
DEFAULT_DB_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "fintech_tracker.db")
DB_PATH = os.environ.get("FINTECH_TRACKER_DB", DEFAULT_DB_PATH)

# Valid alert types and statuses
ALERT_TYPES = ("left_org", "bio_changed", "new_project")
ALERT_STATUSES = ("new", "reviewed", "watching", "dismissed")


def get_db_path() -> str:
    """Get the current database path."""
    return DB_PATH


def set_db_path(path: str) -> None:
    """Set the database path programmatically."""
    global DB_PATH
    DB_PATH = path


@contextmanager
def get_connection(db_path: Optional[str] = None):
    """
    Context manager for database connections.

    Args:
        db_path: Optional path to database file. Uses DB_PATH if not provided.

    Yields:
        sqlite3.Connection with row_factory set to sqlite3.Row
    """
    path = db_path or DB_PATH
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    # Enable foreign key support
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_schema(db_path: Optional[str] = None) -> None:
    """
    Initialize the database schema.

    Creates all tables and indexes if they don't exist.

    Args:
        db_path: Optional path to database file.
    """
    with get_connection(db_path) as conn:
        cursor = conn.cursor()

        # developers table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS developers (
                github_username TEXT PRIMARY KEY,
                name TEXT,
                avatar_url TEXT,
                bio TEXT,
                companies TEXT,  -- JSON array of current org names
                first_seen_at TIMESTAMP,
                last_checked_at TIMESTAMP
            )
        """)

        # alerts table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                developer_username TEXT NOT NULL,
                alert_type TEXT NOT NULL CHECK (alert_type IN ('left_org', 'bio_changed', 'new_project')),
                details TEXT,  -- JSON with specifics
                detected_at TIMESTAMP,
                status TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'reviewed', 'watching', 'dismissed')),
                FOREIGN KEY (developer_username) REFERENCES developers(github_username)
            )
        """)

        # watch_list table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS watch_list (
                developer_username TEXT PRIMARY KEY,
                added_at TIMESTAMP,
                notes TEXT,
                FOREIGN KEY (developer_username) REFERENCES developers(github_username)
            )
        """)

        # Indexes for common queries
        # Index for finding developers by company (will need full scan due to JSON, but helps with ordering)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_developers_last_checked
            ON developers(last_checked_at)
        """)

        # Indexes for alerts
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_alerts_status
            ON alerts(status)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_alerts_detected_at
            ON alerts(detected_at)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_alerts_developer
            ON alerts(developer_username)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_alerts_type
            ON alerts(alert_type)
        """)

        # Index for watch_list
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_watch_list_added_at
            ON watch_list(added_at)
        """)

        # developer_snapshots table - for tracking changes over time
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS developer_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                github_username TEXT NOT NULL,
                bio TEXT,
                companies TEXT,  -- JSON array of org names at snapshot time
                snapshot_at TIMESTAMP NOT NULL,
                FOREIGN KEY (github_username) REFERENCES developers(github_username)
            )
        """)

        # Indexes for snapshots
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_snapshots_username
            ON developer_snapshots(github_username)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_snapshots_timestamp
            ON developer_snapshots(snapshot_at)
        """)


def _serialize_json(value: Any) -> Optional[str]:
    """Serialize a Python object to JSON string."""
    if value is None:
        return None
    return json.dumps(value)


def _deserialize_json(value: Optional[str]) -> Any:
    """Deserialize a JSON string to Python object."""
    if value is None:
        return None
    return json.loads(value)


def _row_to_dict(row: Optional[sqlite3.Row]) -> Optional[dict]:
    """Convert a sqlite3.Row to a dictionary."""
    if row is None:
        return None
    return dict(row)


def _now() -> str:
    """Get current UTC timestamp as ISO format string."""
    return datetime.now(timezone.utc).isoformat()


# =============================================================================
# Developer CRUD Operations
# =============================================================================

def create_developer(
    github_username: str,
    name: Optional[str] = None,
    avatar_url: Optional[str] = None,
    bio: Optional[str] = None,
    companies: Optional[list] = None,
    db_path: Optional[str] = None
) -> dict:
    """
    Create a new developer record.

    Args:
        github_username: GitHub username (primary key)
        name: Developer's display name
        avatar_url: URL to avatar image
        bio: Developer's bio
        companies: List of current organization names
        db_path: Optional database path

    Returns:
        The created developer record as a dict
    """
    now = _now()
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO developers (github_username, name, avatar_url, bio, companies, first_seen_at, last_checked_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (github_username, name, avatar_url, bio, _serialize_json(companies), now, now))

    return get_developer(github_username, db_path)


def get_developer(github_username: str, db_path: Optional[str] = None) -> Optional[dict]:
    """
    Get a developer by GitHub username.

    Args:
        github_username: GitHub username to look up
        db_path: Optional database path

    Returns:
        Developer record as dict, or None if not found
    """
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM developers WHERE github_username = ?", (github_username,))
        row = cursor.fetchone()
        if row is None:
            return None
        result = _row_to_dict(row)
        result["companies"] = _deserialize_json(result["companies"])
        return result


def update_developer(
    github_username: str,
    name: Optional[str] = None,
    avatar_url: Optional[str] = None,
    bio: Optional[str] = None,
    companies: Optional[list] = None,
    db_path: Optional[str] = None
) -> Optional[dict]:
    """
    Update a developer record.

    Only provided fields are updated. Pass explicit None to clear a field.

    Args:
        github_username: GitHub username to update
        name: New display name
        avatar_url: New avatar URL
        bio: New bio
        companies: New list of organizations
        db_path: Optional database path

    Returns:
        Updated developer record, or None if not found
    """
    # Build dynamic update query based on provided fields
    updates = []
    params = []

    if name is not None:
        updates.append("name = ?")
        params.append(name)
    if avatar_url is not None:
        updates.append("avatar_url = ?")
        params.append(avatar_url)
    if bio is not None:
        updates.append("bio = ?")
        params.append(bio)
    if companies is not None:
        updates.append("companies = ?")
        params.append(_serialize_json(companies))

    # Always update last_checked_at
    updates.append("last_checked_at = ?")
    params.append(_now())

    params.append(github_username)

    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(f"""
            UPDATE developers SET {', '.join(updates)}
            WHERE github_username = ?
        """, params)

        if cursor.rowcount == 0:
            return None

    return get_developer(github_username, db_path)


def delete_developer(github_username: str, db_path: Optional[str] = None) -> bool:
    """
    Delete a developer record.

    Args:
        github_username: GitHub username to delete
        db_path: Optional database path

    Returns:
        True if deleted, False if not found
    """
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM developers WHERE github_username = ?", (github_username,))
        return cursor.rowcount > 0


def list_developers(
    company: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
    db_path: Optional[str] = None
) -> list[dict]:
    """
    List developers, optionally filtered by company.

    Args:
        company: Filter by company name (searches in JSON array)
        limit: Maximum number of results
        offset: Number of results to skip
        db_path: Optional database path

    Returns:
        List of developer records
    """
    with get_connection(db_path) as conn:
        cursor = conn.cursor()

        if company:
            # Search within JSON array using LIKE (simple approach for SQLite)
            cursor.execute("""
                SELECT * FROM developers
                WHERE companies LIKE ?
                ORDER BY last_checked_at DESC
                LIMIT ? OFFSET ?
            """, (f'%"{company}"%', limit, offset))
        else:
            cursor.execute("""
                SELECT * FROM developers
                ORDER BY last_checked_at DESC
                LIMIT ? OFFSET ?
            """, (limit, offset))

        results = []
        for row in cursor.fetchall():
            record = _row_to_dict(row)
            record["companies"] = _deserialize_json(record["companies"])
            results.append(record)
        return results


# =============================================================================
# Alert CRUD Operations
# =============================================================================

def create_alert(
    developer_username: str,
    alert_type: str,
    details: Optional[dict] = None,
    status: str = "new",
    db_path: Optional[str] = None
) -> dict:
    """
    Create a new alert.

    Args:
        developer_username: GitHub username of the developer
        alert_type: One of 'left_org', 'bio_changed', 'new_project'
        details: Dict with specifics (old_bio, new_bio, org_left, etc.)
        status: One of 'new', 'reviewed', 'watching', 'dismissed'
        db_path: Optional database path

    Returns:
        The created alert record

    Raises:
        ValueError: If alert_type or status is invalid
    """
    if alert_type not in ALERT_TYPES:
        raise ValueError(f"Invalid alert_type: {alert_type}. Must be one of {ALERT_TYPES}")
    if status not in ALERT_STATUSES:
        raise ValueError(f"Invalid status: {status}. Must be one of {ALERT_STATUSES}")

    now = _now()
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO alerts (developer_username, alert_type, details, detected_at, status)
            VALUES (?, ?, ?, ?, ?)
        """, (developer_username, alert_type, _serialize_json(details), now, status))
        alert_id = cursor.lastrowid

    return get_alert(alert_id, db_path)


def get_alert(alert_id: int, db_path: Optional[str] = None) -> Optional[dict]:
    """
    Get an alert by ID.

    Args:
        alert_id: Alert ID
        db_path: Optional database path

    Returns:
        Alert record as dict, or None if not found
    """
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,))
        row = cursor.fetchone()
        if row is None:
            return None
        result = _row_to_dict(row)
        result["details"] = _deserialize_json(result["details"])
        return result


def update_alert_status(
    alert_id: int,
    status: str,
    db_path: Optional[str] = None
) -> Optional[dict]:
    """
    Update an alert's status.

    Args:
        alert_id: Alert ID to update
        status: New status
        db_path: Optional database path

    Returns:
        Updated alert record, or None if not found

    Raises:
        ValueError: If status is invalid
    """
    if status not in ALERT_STATUSES:
        raise ValueError(f"Invalid status: {status}. Must be one of {ALERT_STATUSES}")

    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE alerts SET status = ? WHERE id = ?", (status, alert_id))
        if cursor.rowcount == 0:
            return None

    return get_alert(alert_id, db_path)


def delete_alert(alert_id: int, db_path: Optional[str] = None) -> bool:
    """
    Delete an alert.

    Args:
        alert_id: Alert ID to delete
        db_path: Optional database path

    Returns:
        True if deleted, False if not found
    """
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM alerts WHERE id = ?", (alert_id,))
        return cursor.rowcount > 0


def list_alerts(
    developer_username: Optional[str] = None,
    status: Optional[str] = None,
    alert_type: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
    db_path: Optional[str] = None
) -> list[dict]:
    """
    List alerts with optional filters.

    Args:
        developer_username: Filter by developer
        status: Filter by status
        alert_type: Filter by alert type
        limit: Maximum number of results
        offset: Number of results to skip
        db_path: Optional database path

    Returns:
        List of alert records
    """
    conditions = []
    params = []

    if developer_username:
        conditions.append("developer_username = ?")
        params.append(developer_username)
    if status:
        conditions.append("status = ?")
        params.append(status)
    if alert_type:
        conditions.append("alert_type = ?")
        params.append(alert_type)

    where_clause = " AND ".join(conditions) if conditions else "1=1"

    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(f"""
            SELECT * FROM alerts
            WHERE {where_clause}
            ORDER BY detected_at DESC
            LIMIT ? OFFSET ?
        """, params + [limit, offset])

        results = []
        for row in cursor.fetchall():
            record = _row_to_dict(row)
            record["details"] = _deserialize_json(record["details"])
            results.append(record)
        return results


# =============================================================================
# Watch List CRUD Operations
# =============================================================================

def add_to_watch_list(
    developer_username: str,
    notes: Optional[str] = None,
    db_path: Optional[str] = None
) -> dict:
    """
    Add a developer to the watch list.

    Args:
        developer_username: GitHub username to watch
        notes: Optional notes about why watching
        db_path: Optional database path

    Returns:
        The watch list entry
    """
    now = _now()
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO watch_list (developer_username, added_at, notes)
            VALUES (?, ?, ?)
        """, (developer_username, now, notes))

    return get_watch_list_entry(developer_username, db_path)


def get_watch_list_entry(
    developer_username: str,
    db_path: Optional[str] = None
) -> Optional[dict]:
    """
    Get a watch list entry.

    Args:
        developer_username: GitHub username to look up
        db_path: Optional database path

    Returns:
        Watch list entry as dict, or None if not found
    """
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM watch_list WHERE developer_username = ?", (developer_username,))
        row = cursor.fetchone()
        return _row_to_dict(row)


def update_watch_list_notes(
    developer_username: str,
    notes: str,
    db_path: Optional[str] = None
) -> Optional[dict]:
    """
    Update notes for a watch list entry.

    Args:
        developer_username: GitHub username
        notes: New notes
        db_path: Optional database path

    Returns:
        Updated watch list entry, or None if not found
    """
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE watch_list SET notes = ? WHERE developer_username = ?",
            (notes, developer_username)
        )
        if cursor.rowcount == 0:
            return None

    return get_watch_list_entry(developer_username, db_path)


def remove_from_watch_list(developer_username: str, db_path: Optional[str] = None) -> bool:
    """
    Remove a developer from the watch list.

    Args:
        developer_username: GitHub username to remove
        db_path: Optional database path

    Returns:
        True if removed, False if not found
    """
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM watch_list WHERE developer_username = ?", (developer_username,))
        return cursor.rowcount > 0


def list_watch_list(
    limit: int = 100,
    offset: int = 0,
    db_path: Optional[str] = None
) -> list[dict]:
    """
    List all watch list entries.

    Args:
        limit: Maximum number of results
        offset: Number of results to skip
        db_path: Optional database path

    Returns:
        List of watch list entries
    """
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM watch_list
            ORDER BY added_at DESC
            LIMIT ? OFFSET ?
        """, (limit, offset))

        return [_row_to_dict(row) for row in cursor.fetchall()]


def is_on_watch_list(developer_username: str, db_path: Optional[str] = None) -> bool:
    """
    Check if a developer is on the watch list.

    Args:
        developer_username: GitHub username to check
        db_path: Optional database path

    Returns:
        True if on watch list, False otherwise
    """
    return get_watch_list_entry(developer_username, db_path) is not None


# =============================================================================
# Developer Snapshot Operations
# =============================================================================

def create_snapshot(
    github_username: str,
    bio: Optional[str] = None,
    companies: Optional[list] = None,
    db_path: Optional[str] = None
) -> dict:
    """
    Create a snapshot of a developer's current state.

    Args:
        github_username: GitHub username
        bio: Current bio
        companies: Current list of organizations
        db_path: Optional database path

    Returns:
        The created snapshot record
    """
    now = _now()
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO developer_snapshots (github_username, bio, companies, snapshot_at)
            VALUES (?, ?, ?, ?)
        """, (github_username, bio, _serialize_json(companies), now))
        snapshot_id = cursor.lastrowid

    return get_snapshot(snapshot_id, db_path)


def get_snapshot(snapshot_id: int, db_path: Optional[str] = None) -> Optional[dict]:
    """
    Get a snapshot by ID.

    Args:
        snapshot_id: Snapshot ID
        db_path: Optional database path

    Returns:
        Snapshot record as dict, or None if not found
    """
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM developer_snapshots WHERE id = ?", (snapshot_id,))
        row = cursor.fetchone()
        if row is None:
            return None
        result = _row_to_dict(row)
        result["companies"] = _deserialize_json(result["companies"])
        return result


def get_latest_snapshot(
    github_username: str,
    db_path: Optional[str] = None
) -> Optional[dict]:
    """
    Get the most recent snapshot for a developer.

    Args:
        github_username: GitHub username
        db_path: Optional database path

    Returns:
        Most recent snapshot record, or None if no snapshots exist
    """
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM developer_snapshots
            WHERE github_username = ?
            ORDER BY snapshot_at DESC
            LIMIT 1
        """, (github_username,))
        row = cursor.fetchone()
        if row is None:
            return None
        result = _row_to_dict(row)
        result["companies"] = _deserialize_json(result["companies"])
        return result


def list_snapshots(
    github_username: str,
    limit: int = 100,
    offset: int = 0,
    db_path: Optional[str] = None
) -> list[dict]:
    """
    List snapshots for a developer.

    Args:
        github_username: GitHub username
        limit: Maximum number of results
        offset: Number of results to skip
        db_path: Optional database path

    Returns:
        List of snapshot records, most recent first
    """
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM developer_snapshots
            WHERE github_username = ?
            ORDER BY snapshot_at DESC
            LIMIT ? OFFSET ?
        """, (github_username, limit, offset))

        results = []
        for row in cursor.fetchall():
            record = _row_to_dict(row)
            record["companies"] = _deserialize_json(record["companies"])
            results.append(record)
        return results


def delete_snapshot(snapshot_id: int, db_path: Optional[str] = None) -> bool:
    """
    Delete a snapshot.

    Args:
        snapshot_id: Snapshot ID to delete
        db_path: Optional database path

    Returns:
        True if deleted, False if not found
    """
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM developer_snapshots WHERE id = ?", (snapshot_id,))
        return cursor.rowcount > 0


def count_developers(db_path: Optional[str] = None) -> int:
    """
    Count total number of developers in database.

    Args:
        db_path: Optional database path

    Returns:
        Total count of developers
    """
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM developers")
        return cursor.fetchone()[0]


def count_snapshots(db_path: Optional[str] = None) -> int:
    """
    Count total number of snapshots in database.

    Args:
        db_path: Optional database path

    Returns:
        Total count of snapshots
    """
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM developer_snapshots")
        return cursor.fetchone()[0]


def count_alerts(status: Optional[str] = None, db_path: Optional[str] = None) -> int:
    """
    Count alerts, optionally filtered by status.

    Args:
        status: Optional status filter
        db_path: Optional database path

    Returns:
        Count of matching alerts
    """
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        if status:
            cursor.execute("SELECT COUNT(*) FROM alerts WHERE status = ?", (status,))
        else:
            cursor.execute("SELECT COUNT(*) FROM alerts")
        return cursor.fetchone()[0]


def count_watch_list(db_path: Optional[str] = None) -> int:
    """
    Count entries in watch list.

    Args:
        db_path: Optional database path

    Returns:
        Count of watch list entries
    """
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM watch_list")
        return cursor.fetchone()[0]
