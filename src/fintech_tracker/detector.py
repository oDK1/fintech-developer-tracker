"""
Signal Detection Engine for Fintech Developer Tracker.

Compares current developer state against baseline snapshots and
generates alerts when significant changes are detected.

Signal Types:
- left_org: Developer left a company's GitHub organization
- bio_changed: Developer's bio changed with startup-related patterns
- new_project: Previously dormant developer starts creating new repos
"""

import argparse
import logging
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

from . import database as db
from . import github_fetcher as gh

logger = logging.getLogger(__name__)


# =============================================================================
# Configuration
# =============================================================================

# Patterns that suggest building/starting something new
BIO_BUILDING_PATTERNS = [
    r"\bbuilding\b",
    r"\bstarting\b",
    r"\bfounder\b",
    r"\bco-?founder\b",
    r"\bstealth\b",
    r"\bceo\b",
    r"\bcto\b",
    r"\bnew project\b",
    r"\bworking on something new\b",
    r"\bin between\b",
    r"\bexploring\b",
    r"\bindependent\b",
    r"\bconsulting\b",
    r"\bfreelance\b",
    r"\bopen to\b",
    r"\bformerly\b",
    r"\bex-\w+",
    r"\bpreviously\b",
]

# Compiled patterns for efficiency
_COMPILED_BIO_PATTERNS = [
    re.compile(pattern, re.IGNORECASE) for pattern in BIO_BUILDING_PATTERNS
]

# Threshold for "dormant" developer activity (days since last repo creation)
DORMANCY_THRESHOLD_DAYS = 180

# Minimum repos to consider as "activity spike"
MIN_NEW_REPOS_FOR_ALERT = 2


# =============================================================================
# Detection Stats
# =============================================================================

@dataclass
class DetectionStats:
    """Statistics from a detection run."""
    developers_checked: int = 0
    developers_skipped: int = 0
    org_change_alerts: int = 0
    bio_change_alerts: int = 0
    new_project_alerts: int = 0
    api_requests: int = 0
    errors: list[str] = field(default_factory=list)
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None

    @property
    def total_alerts(self) -> int:
        """Total number of alerts generated."""
        return self.org_change_alerts + self.bio_change_alerts + self.new_project_alerts

    @property
    def duration_seconds(self) -> float:
        """Get duration of detection in seconds."""
        if self.start_time is None or self.end_time is None:
            return 0.0
        return (self.end_time - self.start_time).total_seconds()

    def to_dict(self) -> dict[str, Any]:
        """Convert stats to dictionary."""
        return {
            "developers_checked": self.developers_checked,
            "developers_skipped": self.developers_skipped,
            "org_change_alerts": self.org_change_alerts,
            "bio_change_alerts": self.bio_change_alerts,
            "new_project_alerts": self.new_project_alerts,
            "total_alerts": self.total_alerts,
            "api_requests": self.api_requests,
            "errors": self.errors,
            "duration_seconds": self.duration_seconds,
        }


# =============================================================================
# Bio Analysis
# =============================================================================

def analyze_bio_change(old_bio: Optional[str], new_bio: Optional[str]) -> dict[str, Any]:
    """
    Analyze a bio change to determine if it's significant.

    Args:
        old_bio: Previous bio text
        new_bio: Current bio text

    Returns:
        Dictionary containing:
        - is_significant: Whether the change is worth alerting on
        - reason: Human-readable explanation of why (if significant)
        - relevance_score: 0-100 score of how relevant this change is
        - matched_patterns: List of patterns that matched in new bio
    """
    result = {
        "is_significant": False,
        "reason": None,
        "relevance_score": 0,
        "matched_patterns": [],
    }

    # Normalize bios
    old_bio_normalized = (old_bio or "").strip().lower()
    new_bio_normalized = (new_bio or "").strip().lower()

    # No change at all
    if old_bio_normalized == new_bio_normalized:
        return result

    # Bio was cleared - might be transitioning
    if old_bio and not new_bio:
        result["is_significant"] = True
        result["reason"] = "Bio was cleared (possible transition)"
        result["relevance_score"] = 30
        return result

    # Bio was added where there was none
    if not old_bio and new_bio:
        # Check if new bio contains interesting patterns
        matched = _find_bio_patterns(new_bio)
        if matched:
            result["is_significant"] = True
            result["reason"] = f"New bio contains: {', '.join(matched)}"
            result["relevance_score"] = 60
            result["matched_patterns"] = matched
        return result

    # Both exist - check for interesting patterns in new bio
    matched = _find_bio_patterns(new_bio)

    # Check for company removal from bio
    company_removed = _detect_company_removal(old_bio, new_bio)

    if matched:
        result["is_significant"] = True
        result["matched_patterns"] = matched

        if company_removed:
            result["reason"] = f"Removed company reference and bio now contains: {', '.join(matched)}"
            result["relevance_score"] = 90
        else:
            result["reason"] = f"Bio now contains: {', '.join(matched)}"
            result["relevance_score"] = 70
    elif company_removed:
        result["is_significant"] = True
        result["reason"] = "Company reference removed from bio"
        result["relevance_score"] = 50

    return result


def _find_bio_patterns(bio: str) -> list[str]:
    """
    Find startup/building-related patterns in a bio.

    Args:
        bio: Bio text to analyze

    Returns:
        List of matched pattern descriptions
    """
    if not bio:
        return []

    matched = []
    bio_lower = bio.lower()

    for pattern in _COMPILED_BIO_PATTERNS:
        if pattern.search(bio_lower):
            # Get a readable version of the pattern
            pattern_str = pattern.pattern.replace(r"\b", "").replace("?", "")
            matched.append(pattern_str)

    return matched


def _detect_company_removal(old_bio: str, new_bio: str) -> bool:
    """
    Detect if a company reference was removed from bio.

    Looks for patterns like "@Company" or "at Company" being removed.

    Args:
        old_bio: Previous bio
        new_bio: Current bio

    Returns:
        True if company reference was likely removed
    """
    if not old_bio or not new_bio:
        return False

    # Patterns that indicate company affiliation
    company_patterns = [
        r"@\w+",  # @Company
        r"\bat\s+\w+",  # at Company
        r"engineer\s+(?:at|@)\s*\w+",  # Engineer at Company
        r"working\s+(?:at|@)\s*\w+",  # Working at Company
    ]

    old_lower = old_bio.lower()
    new_lower = new_bio.lower()

    for pattern in company_patterns:
        regex = re.compile(pattern, re.IGNORECASE)
        had_match = bool(regex.search(old_lower))
        has_match = bool(regex.search(new_lower))

        if had_match and not has_match:
            return True

    return False


# =============================================================================
# Signal Detector Class
# =============================================================================

class SignalDetector:
    """
    Detects changes in developer state and generates alerts.

    Compares current GitHub state against stored snapshots to identify
    significant changes that might indicate a developer is starting something new.
    """

    def __init__(
        self,
        client: Optional[gh.GitHubClient] = None,
        db_path: Optional[str] = None,
        create_new_snapshots: bool = True,
    ):
        """
        Initialize signal detector.

        Args:
            client: GitHub client to use (creates default if not provided)
            db_path: Database path (uses default if not provided)
            create_new_snapshots: Whether to create new snapshots after detection
        """
        self._client = client or gh.get_client()
        self._db_path = db_path
        self._create_new_snapshots = create_new_snapshots
        self._stats = DetectionStats()

    @property
    def stats(self) -> DetectionStats:
        """Get current detection statistics."""
        return self._stats

    def detect_org_changes(
        self,
        developer: dict,
        current_orgs: list[str],
        snapshot: dict,
    ) -> Optional[dict]:
        """
        Detect if developer left any organizations.

        Args:
            developer: Developer record from database
            current_orgs: List of current organization logins
            snapshot: Latest snapshot record

        Returns:
            Alert details dict if org change detected, None otherwise
        """
        snapshot_companies = snapshot.get("companies") or []
        current_org_set = set(org.lower() for org in current_orgs)

        # Find companies from snapshot that are no longer in current orgs
        left_orgs = []
        for company in snapshot_companies:
            if company.lower() not in current_org_set:
                left_orgs.append(company)

        if left_orgs:
            return {
                "orgs_left": left_orgs,
                "previous_companies": snapshot_companies,
                "current_orgs": current_orgs,
            }

        return None

    def detect_bio_changes(
        self,
        developer: dict,
        current_bio: Optional[str],
        snapshot: dict,
    ) -> Optional[dict]:
        """
        Detect significant bio changes.

        Args:
            developer: Developer record from database
            current_bio: Current bio from GitHub
            snapshot: Latest snapshot record

        Returns:
            Alert details dict if significant bio change, None otherwise
        """
        old_bio = snapshot.get("bio")

        analysis = analyze_bio_change(old_bio, current_bio)

        if analysis["is_significant"]:
            return {
                "old_bio": old_bio,
                "new_bio": current_bio,
                "reason": analysis["reason"],
                "relevance_score": analysis["relevance_score"],
                "matched_patterns": analysis["matched_patterns"],
            }

        return None

    def detect_new_activity(
        self,
        developer: dict,
        recent_repos: list[dict],
    ) -> Optional[dict]:
        """
        Detect new project activity from dormant developer.

        Args:
            developer: Developer record from database
            recent_repos: List of recently created repositories

        Returns:
            Alert details dict if significant activity detected, None otherwise
        """
        if not recent_repos or len(recent_repos) < MIN_NEW_REPOS_FOR_ALERT:
            return None

        # Check if developer was dormant (no recent activity in snapshot)
        # We consider repos created in the last DORMANCY_THRESHOLD_DAYS as "new"
        now = datetime.now(timezone.utc)
        new_repos = []

        for repo in recent_repos:
            created_at_str = repo.get("created_at")
            if not created_at_str:
                continue

            try:
                # Parse ISO format timestamp
                if created_at_str.endswith("Z"):
                    created_at_str = created_at_str[:-1] + "+00:00"
                created_at = datetime.fromisoformat(created_at_str)

                days_old = (now - created_at).days
                if days_old <= DORMANCY_THRESHOLD_DAYS:
                    new_repos.append({
                        "name": repo.get("name"),
                        "description": repo.get("description"),
                        "created_at": repo.get("created_at"),
                        "language": repo.get("language"),
                        "stars": repo.get("stargazers_count", 0),
                    })
            except (ValueError, TypeError) as e:
                logger.debug(f"Could not parse repo date: {e}")
                continue

        if len(new_repos) >= MIN_NEW_REPOS_FOR_ALERT:
            return {
                "repo_count": len(new_repos),
                "repos": new_repos,
                "activity_summary": f"Created {len(new_repos)} new repos recently",
            }

        return None

    def _fetch_current_state(self, username: str) -> Optional[dict]:
        """
        Fetch current state of a developer from GitHub.

        Args:
            username: GitHub username

        Returns:
            Dictionary with profile, orgs, and repos; or None on error
        """
        try:
            profile = self._client.get_user_profile(username)
            self._stats.api_requests += 1

            orgs = self._client.get_user_orgs(username, max_pages=2)
            self._stats.api_requests += 1

            # Get user's repos sorted by creation date
            repos = self._client.get_user_repos(username, max_pages=1, sort="created")
            self._stats.api_requests += 1

            return {
                "profile": profile,
                "orgs": [org.get("login", "") for org in orgs],
                "repos": repos,
            }
        except gh.NotFoundError:
            logger.warning(f"User {username} not found on GitHub")
            return None
        except gh.RateLimitError as e:
            logger.error(f"Rate limit exceeded: {e}")
            raise
        except gh.GitHubAPIError as e:
            logger.error(f"GitHub API error for {username}: {e}")
            self._stats.errors.append(f"API error for {username}: {e}")
            return None

    def check_developer(self, username: str) -> list[dict]:
        """
        Check a single developer for changes and create alerts.

        Args:
            username: GitHub username to check

        Returns:
            List of created alerts
        """
        alerts_created = []

        # Get developer from database
        developer = db.get_developer(username, db_path=self._db_path)
        if not developer:
            logger.warning(f"Developer {username} not found in database")
            self._stats.developers_skipped += 1
            return alerts_created

        # Get latest snapshot
        snapshot = db.get_latest_snapshot(username, db_path=self._db_path)
        if not snapshot:
            logger.info(f"No snapshot for {username}, creating baseline")
            # Create baseline snapshot from current developer state
            db.create_snapshot(
                github_username=username,
                bio=developer.get("bio"),
                companies=developer.get("companies"),
                db_path=self._db_path
            )
            self._stats.developers_skipped += 1
            return alerts_created

        # Fetch current state from GitHub
        current_state = self._fetch_current_state(username)
        if not current_state:
            self._stats.developers_skipped += 1
            return alerts_created

        self._stats.developers_checked += 1

        profile = current_state["profile"]
        current_orgs = current_state["orgs"]
        current_bio = profile.get("bio")
        recent_repos = current_state["repos"]

        # Check for organization changes
        org_change = self.detect_org_changes(developer, current_orgs, snapshot)
        if org_change:
            alert = db.create_alert(
                developer_username=username,
                alert_type="left_org",
                details=org_change,
                status="new",
                db_path=self._db_path,
            )
            alerts_created.append(alert)
            self._stats.org_change_alerts += 1
            logger.info(f"Alert: {username} left orgs: {org_change['orgs_left']}")

        # Check for bio changes
        bio_change = self.detect_bio_changes(developer, current_bio, snapshot)
        if bio_change:
            alert = db.create_alert(
                developer_username=username,
                alert_type="bio_changed",
                details=bio_change,
                status="new",
                db_path=self._db_path,
            )
            alerts_created.append(alert)
            self._stats.bio_change_alerts += 1
            logger.info(f"Alert: {username} bio changed - {bio_change['reason']}")

        # Check for new project activity
        new_activity = self.detect_new_activity(developer, recent_repos)
        if new_activity:
            alert = db.create_alert(
                developer_username=username,
                alert_type="new_project",
                details=new_activity,
                status="new",
                db_path=self._db_path,
            )
            alerts_created.append(alert)
            self._stats.new_project_alerts += 1
            logger.info(f"Alert: {username} new activity - {new_activity['activity_summary']}")

        # Update developer record with current state
        db.update_developer(
            github_username=username,
            bio=current_bio,
            companies=current_orgs if current_orgs else developer.get("companies"),
            db_path=self._db_path,
        )

        # Create new snapshot if changes detected or if enabled
        if alerts_created and self._create_new_snapshots:
            db.create_snapshot(
                github_username=username,
                bio=current_bio,
                companies=current_orgs,
                db_path=self._db_path,
            )

        return alerts_created


def run_detection(
    db_path: Optional[str] = None,
    github_client: Optional[gh.GitHubClient] = None,
    limit: Optional[int] = None,
    usernames: Optional[list[str]] = None,
) -> list[dict]:
    """
    Run detection on all developers in the database.

    Args:
        db_path: Database path to use
        github_client: GitHub client to use
        limit: Maximum number of developers to check
        usernames: Specific usernames to check (if None, checks all)

    Returns:
        List of all alerts generated
    """
    detector = SignalDetector(
        client=github_client,
        db_path=db_path,
        create_new_snapshots=True,
    )

    detector._stats.start_time = datetime.now(timezone.utc)

    all_alerts = []

    if usernames:
        # Check specific developers
        developers = [{"github_username": u} for u in usernames]
    else:
        # Get all developers from database
        developers = db.list_developers(limit=limit or 1000, db_path=db_path)

    for dev in developers:
        username = dev["github_username"]
        try:
            alerts = detector.check_developer(username)
            all_alerts.extend(alerts)
        except gh.RateLimitError as e:
            logger.error(f"Rate limit hit, stopping detection: {e}")
            detector._stats.errors.append(f"Rate limit exceeded: {e}")
            break
        except Exception as e:
            logger.error(f"Error checking {username}: {e}")
            detector._stats.errors.append(f"Error checking {username}: {e}")

    detector._stats.end_time = datetime.now(timezone.utc)

    return all_alerts


# =============================================================================
# CLI Interface
# =============================================================================

def create_parser() -> argparse.ArgumentParser:
    """Create the argument parser for the detection CLI."""
    parser = argparse.ArgumentParser(
        prog="fintech-detect",
        description="Detect changes in developer state and generate alerts",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --all                    Check all developers in database
  %(prog)s --user octocat           Check a specific developer
  %(prog)s --all --limit 10         Check first 10 developers
  %(prog)s --dry-run                Preview without creating alerts

Environment:
  GITHUB_TOKEN    GitHub personal access token (recommended)
  FINTECH_TRACKER_DB    Custom database path
        """
    )

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--all",
        action="store_true",
        help="Check all developers in database"
    )
    group.add_argument(
        "--user",
        metavar="USERNAME",
        help="Check a specific GitHub username"
    )

    parser.add_argument(
        "--limit",
        type=int,
        metavar="N",
        help="Maximum number of developers to check"
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Show detailed output"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview what would be checked without making API calls"
    )
    parser.add_argument(
        "--db-path",
        metavar="PATH",
        help="Custom database path"
    )

    return parser


def print_stats(stats: DetectionStats) -> None:
    """Print detection statistics."""
    print("\n" + "=" * 60)
    print("Detection Statistics:")
    print("=" * 60)
    print(f"Developers checked:    {stats.developers_checked}")
    print(f"Developers skipped:    {stats.developers_skipped}")
    print(f"Org change alerts:     {stats.org_change_alerts}")
    print(f"Bio change alerts:     {stats.bio_change_alerts}")
    print(f"New project alerts:    {stats.new_project_alerts}")
    print(f"Total alerts:          {stats.total_alerts}")
    print(f"API requests made:     {stats.api_requests}")
    print(f"Duration:              {stats.duration_seconds:.1f} seconds")

    if stats.errors:
        print(f"\nErrors ({len(stats.errors)}):")
        for error in stats.errors[:10]:
            print(f"  - {error}")
        if len(stats.errors) > 10:
            print(f"  ... and {len(stats.errors) - 10} more")


def main(args: Optional[list[str]] = None) -> int:
    """
    Main entry point for the detection CLI.

    Args:
        args: Command line arguments (uses sys.argv if None)

    Returns:
        Exit code (0 for success, non-zero for errors)
    """
    parser = create_parser()
    parsed = parser.parse_args(args)

    # Configure logging
    log_level = logging.DEBUG if parsed.verbose else logging.INFO
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    # Handle --dry-run
    if parsed.dry_run:
        print("\n*** DRY RUN MODE - No API calls or alerts will be made ***\n")

        db.init_schema(parsed.db_path)
        developers = db.list_developers(limit=parsed.limit or 100, db_path=parsed.db_path)

        if parsed.user:
            print(f"Would check developer: {parsed.user}")
        else:
            print(f"Would check {len(developers)} developers:")
            for i, dev in enumerate(developers[:20], 1):
                print(f"  {i}. {dev['github_username']}")
            if len(developers) > 20:
                print(f"  ... and {len(developers) - 20} more")

        return 0

    # Check for GitHub token
    client = gh.GitHubClient()
    if not client.is_authenticated:
        print("\nWARNING: No GitHub token found. Using unauthenticated requests.")
        print("         Rate limit: 60 requests/hour (vs 5000 with token)")
        print("         Set GITHUB_TOKEN environment variable to increase limits.\n")

    # Initialize database
    db.init_schema(parsed.db_path)

    # Run detection
    detector = SignalDetector(
        client=client,
        db_path=parsed.db_path,
        create_new_snapshots=True,
    )
    detector._stats.start_time = datetime.now(timezone.utc)

    all_alerts = []

    try:
        if parsed.user:
            # Check single user
            alerts = detector.check_developer(parsed.user)
            all_alerts.extend(alerts)
        else:
            # Check all developers
            developers = db.list_developers(limit=parsed.limit or 1000, db_path=parsed.db_path)

            for i, dev in enumerate(developers, 1):
                username = dev["github_username"]
                if parsed.verbose:
                    print(f"[{i}/{len(developers)}] Checking {username}...")

                try:
                    alerts = detector.check_developer(username)
                    all_alerts.extend(alerts)

                    if alerts and parsed.verbose:
                        for alert in alerts:
                            print(f"    -> {alert['alert_type']}: {alert.get('details', {}).get('reason', 'Change detected')}")

                except gh.RateLimitError as e:
                    print(f"\n*** Rate limit exceeded. Stopping. ***")
                    detector._stats.errors.append(str(e))
                    break
                except Exception as e:
                    logger.error(f"Error checking {username}: {e}")
                    detector._stats.errors.append(f"Error checking {username}: {e}")

        detector._stats.end_time = datetime.now(timezone.utc)

        # Print results
        print_stats(detector._stats)

        if all_alerts:
            print(f"\nGenerated {len(all_alerts)} alerts")
            return 0
        else:
            print("\nNo alerts generated")
            return 0

    except KeyboardInterrupt:
        print("\n\nDetection interrupted by user.")
        detector._stats.end_time = datetime.now(timezone.utc)
        print_stats(detector._stats)
        return 130


if __name__ == "__main__":
    sys.exit(main())
