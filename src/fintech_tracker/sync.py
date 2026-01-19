"""
Talent Pool Synchronization Module for Fintech Developer Tracker.

Fetches developers from tracked companies' GitHub organizations and
stores them in the database with baseline snapshots for change detection.
"""

import argparse
import logging
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from . import database as db
from . import companies as co
from . import github_fetcher as gh

logger = logging.getLogger(__name__)


# =============================================================================
# Configuration
# =============================================================================

# Default number of top repos to fetch contributors from per company
DEFAULT_TOP_REPOS = 5

# Maximum pages to fetch for contributors (to avoid huge repos)
MAX_CONTRIBUTOR_PAGES = 3


# =============================================================================
# Sync State and Stats
# =============================================================================

@dataclass
class SyncStats:
    """Statistics from a sync operation."""
    companies_processed: int = 0
    companies_skipped: int = 0
    companies_failed: int = 0
    developers_created: int = 0
    developers_updated: int = 0
    developers_skipped: int = 0
    snapshots_created: int = 0
    api_requests: int = 0
    rate_limit_waits: int = 0
    errors: list[str] = field(default_factory=list)
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None

    @property
    def duration_seconds(self) -> float:
        """Get duration of sync in seconds."""
        if self.start_time is None or self.end_time is None:
            return 0.0
        return (self.end_time - self.start_time).total_seconds()

    def to_dict(self) -> dict[str, Any]:
        """Convert stats to dictionary."""
        return {
            "companies_processed": self.companies_processed,
            "companies_skipped": self.companies_skipped,
            "companies_failed": self.companies_failed,
            "developers_created": self.developers_created,
            "developers_updated": self.developers_updated,
            "developers_skipped": self.developers_skipped,
            "snapshots_created": self.snapshots_created,
            "api_requests": self.api_requests,
            "rate_limit_waits": self.rate_limit_waits,
            "errors": self.errors,
            "duration_seconds": self.duration_seconds,
        }


@dataclass
class SyncState:
    """Tracks state for resume capability."""
    last_company_index: int = 0
    processed_usernames: set[str] = field(default_factory=set)


# =============================================================================
# Progress Callback Protocol
# =============================================================================

class ProgressCallback:
    """Protocol for progress reporting."""

    def on_company_start(self, company: co.Company, index: int, total: int) -> None:
        """Called when starting to process a company."""
        pass

    def on_company_done(self, company: co.Company, member_count: int, contributor_count: int) -> None:
        """Called when done processing a company."""
        pass

    def on_developer_processed(self, username: str, is_new: bool) -> None:
        """Called when a developer is processed."""
        pass

    def on_rate_limit_wait(self, seconds: float) -> None:
        """Called when waiting for rate limit reset."""
        pass

    def on_error(self, message: str) -> None:
        """Called when an error occurs."""
        pass


class ConsoleProgress(ProgressCallback):
    """Console-based progress reporting."""

    def __init__(self, verbose: bool = False):
        self.verbose = verbose

    def on_company_start(self, company: co.Company, index: int, total: int) -> None:
        print(f"\n[{index}/{total}] Processing {company.name} ({company.github_org})...")

    def on_company_done(self, company: co.Company, member_count: int, contributor_count: int) -> None:
        print(f"    Found {member_count} members, {contributor_count} contributors")

    def on_developer_processed(self, username: str, is_new: bool) -> None:
        if self.verbose:
            status = "NEW" if is_new else "updated"
            print(f"    - {username} ({status})")

    def on_rate_limit_wait(self, seconds: float) -> None:
        print(f"\n*** Rate limited. Waiting {seconds:.0f} seconds... ***")

    def on_error(self, message: str) -> None:
        print(f"    ERROR: {message}", file=sys.stderr)


class SilentProgress(ProgressCallback):
    """Silent progress (no output)."""
    pass


# =============================================================================
# Sync Engine
# =============================================================================

class SyncEngine:
    """
    Engine for synchronizing developer data from GitHub.

    Handles fetching organization members and contributors,
    storing them in the database, and creating baseline snapshots.
    """

    def __init__(
        self,
        client: Optional[gh.GitHubClient] = None,
        db_path: Optional[str] = None,
        progress: Optional[ProgressCallback] = None,
        top_repos: int = DEFAULT_TOP_REPOS,
    ):
        """
        Initialize sync engine.

        Args:
            client: GitHub client to use (creates default if not provided)
            db_path: Database path (uses default if not provided)
            progress: Progress callback for reporting
            top_repos: Number of top repos to fetch contributors from
        """
        self._client = client or gh.get_client()
        self._db_path = db_path
        self._progress = progress or SilentProgress()
        self._top_repos = top_repos
        self._stats = SyncStats()
        self._state = SyncState()

    @property
    def stats(self) -> SyncStats:
        """Get current sync statistics."""
        return self._stats

    def _wait_for_rate_limit(self) -> None:
        """Wait for rate limit to reset if necessary."""
        if self._client.rate_limit.is_exhausted():
            wait_seconds = max(1, self._client.rate_limit.seconds_until_reset() + 1)
            self._progress.on_rate_limit_wait(wait_seconds)
            self._stats.rate_limit_waits += 1
            time.sleep(wait_seconds)

    def _safe_api_call(self, func: Callable[..., Any], *args, **kwargs) -> Optional[Any]:
        """
        Make an API call with rate limit handling.

        Args:
            func: Function to call
            *args: Positional arguments
            **kwargs: Keyword arguments

        Returns:
            Result of the function call, or None on error
        """
        try:
            self._wait_for_rate_limit()
            result = func(*args, **kwargs)
            self._stats.api_requests += 1
            return result
        except gh.RateLimitError as e:
            # Wait and retry once
            wait_seconds = e.reset_at - time.time() + 1 if e.reset_at else 60
            self._progress.on_rate_limit_wait(wait_seconds)
            self._stats.rate_limit_waits += 1
            time.sleep(max(1, wait_seconds))
            try:
                result = func(*args, **kwargs)
                self._stats.api_requests += 1
                return result
            except Exception as retry_error:
                error_msg = f"Retry failed: {retry_error}"
                logger.error(error_msg)
                self._progress.on_error(error_msg)
                self._stats.errors.append(error_msg)
                return None
        except gh.NotFoundError as e:
            error_msg = f"Not found: {e}"
            logger.warning(error_msg)
            self._progress.on_error(error_msg)
            self._stats.errors.append(error_msg)
            return None
        except gh.GitHubAPIError as e:
            error_msg = f"GitHub API error: {e}"
            logger.error(error_msg)
            self._progress.on_error(error_msg)
            self._stats.errors.append(error_msg)
            return None

    def _fetch_org_members(self, org_name: str) -> list[dict]:
        """Fetch public members of an organization."""
        members = self._safe_api_call(
            self._client.get_org_members,
            org_name,
            max_pages=None
        )
        return members or []

    def _fetch_top_repos(self, org_name: str) -> list[dict]:
        """Fetch top repositories of an organization by recent activity."""
        repos = self._safe_api_call(
            self._client.get_org_repos,
            org_name,
            max_pages=1,  # Get first page (most recently pushed)
            sort="pushed"
        )
        return (repos or [])[:self._top_repos]

    def _fetch_repo_contributors(self, org_name: str, repo_name: str) -> list[dict]:
        """Fetch contributors to a repository."""
        contributors = self._safe_api_call(
            self._client.get_repo_contributors,
            org_name,
            repo_name,
            max_pages=MAX_CONTRIBUTOR_PAGES
        )
        return contributors or []

    def _fetch_user_profile(self, username: str) -> Optional[dict]:
        """Fetch detailed user profile."""
        return self._safe_api_call(self._client.get_user_profile, username)

    def _process_developer(
        self,
        username: str,
        company_name: str,
        org_name: str,
    ) -> bool:
        """
        Process a single developer - create/update record and snapshot.

        Args:
            username: GitHub username
            company_name: Company display name
            org_name: GitHub organization name

        Returns:
            True if developer was new, False if updated/skipped
        """
        # Skip if already processed in this sync run
        if username in self._state.processed_usernames:
            self._stats.developers_skipped += 1
            return False

        self._state.processed_usernames.add(username)

        # Check if developer exists
        existing = db.get_developer(username, db_path=self._db_path)

        if existing is None:
            # Fetch full profile for new developers
            profile = self._fetch_user_profile(username)
            if profile is None:
                self._stats.developers_skipped += 1
                return False

            # Create new developer record
            companies = [company_name]
            db.create_developer(
                github_username=username,
                name=profile.get("name"),
                avatar_url=profile.get("avatar_url"),
                bio=profile.get("bio"),
                companies=companies,
                db_path=self._db_path
            )
            self._stats.developers_created += 1

            # Create baseline snapshot
            db.create_snapshot(
                github_username=username,
                bio=profile.get("bio"),
                companies=companies,
                db_path=self._db_path
            )
            self._stats.snapshots_created += 1

            self._progress.on_developer_processed(username, is_new=True)
            return True
        else:
            # Update existing developer - add company if not present
            current_companies = existing.get("companies") or []
            if company_name not in current_companies:
                updated_companies = current_companies + [company_name]
                db.update_developer(
                    github_username=username,
                    companies=updated_companies,
                    db_path=self._db_path
                )
                self._stats.developers_updated += 1
            else:
                # Just update last_checked_at
                db.update_developer(
                    github_username=username,
                    db_path=self._db_path
                )
                self._stats.developers_updated += 1

            self._progress.on_developer_processed(username, is_new=False)
            return False

    def _sync_company(self, company: co.Company) -> tuple[int, int]:
        """
        Sync developers from a single company.

        Args:
            company: Company to sync

        Returns:
            Tuple of (member_count, contributor_count)
        """
        org_name = company.github_org
        member_count = 0
        contributor_count = 0

        # Fetch org members
        members = self._fetch_org_members(org_name)
        member_count = len(members)

        for member in members:
            username = member.get("login")
            if username:
                self._process_developer(username, company.name, org_name)

        # Fetch contributors from top repos
        repos = self._fetch_top_repos(org_name)
        contributor_usernames = set()

        for repo in repos:
            repo_name = repo.get("name")
            if not repo_name:
                continue

            contributors = self._fetch_repo_contributors(org_name, repo_name)
            for contrib in contributors:
                username = contrib.get("login")
                if username and username not in contributor_usernames:
                    contributor_usernames.add(username)
                    self._process_developer(username, company.name, org_name)

        contributor_count = len(contributor_usernames)

        return member_count, contributor_count

    def sync_companies(
        self,
        companies: Optional[list[co.Company]] = None,
        resume_from: int = 0,
    ) -> SyncStats:
        """
        Sync developers from multiple companies.

        Args:
            companies: List of companies to sync (defaults to all tracked companies)
            resume_from: Index to resume from (for interrupted syncs)

        Returns:
            Statistics from the sync operation
        """
        if companies is None:
            companies = list(co.COMPANIES)

        self._stats = SyncStats()
        self._stats.start_time = datetime.now(timezone.utc)
        self._state = SyncState(last_company_index=resume_from)

        # Initialize database schema
        db.init_schema(self._db_path)

        total = len(companies)
        for i, company in enumerate(companies[resume_from:], start=resume_from + 1):
            self._state.last_company_index = i - 1

            self._progress.on_company_start(company, i, total)

            try:
                member_count, contributor_count = self._sync_company(company)
                self._progress.on_company_done(company, member_count, contributor_count)
                self._stats.companies_processed += 1
            except Exception as e:
                error_msg = f"Failed to sync {company.name}: {e}"
                logger.error(error_msg, exc_info=True)
                self._progress.on_error(error_msg)
                self._stats.errors.append(error_msg)
                self._stats.companies_failed += 1

        self._stats.end_time = datetime.now(timezone.utc)
        return self._stats

    def sync_company_by_name(self, name: str) -> SyncStats:
        """
        Sync a single company by name.

        Args:
            name: Company name or GitHub org name

        Returns:
            Statistics from the sync operation

        Raises:
            ValueError: If company not found
        """
        company = co.find_company(name)
        if company is None:
            raise ValueError(f"Company not found: {name}")

        return self.sync_companies([company])


# =============================================================================
# CLI Interface
# =============================================================================

def create_parser() -> argparse.ArgumentParser:
    """Create the argument parser for the CLI."""
    parser = argparse.ArgumentParser(
        prog="fintech-sync",
        description="Sync developer talent pool from GitHub organizations",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --all                    Sync all tracked companies
  %(prog)s --company Stripe         Sync a specific company
  %(prog)s --company stripe         Also works with GitHub org name
  %(prog)s --all --verbose          Sync with detailed output
  %(prog)s --all --dry-run          Preview without making changes

Environment:
  GITHUB_TOKEN    GitHub personal access token (recommended for higher rate limits)
  FINTECH_TRACKER_DB    Custom database path
        """
    )

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--all",
        action="store_true",
        help="Sync all tracked companies"
    )
    group.add_argument(
        "--company",
        metavar="NAME",
        help="Sync a specific company (by name or GitHub org)"
    )
    group.add_argument(
        "--list-companies",
        action="store_true",
        help="List all tracked companies and exit"
    )

    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Show detailed progress for each developer"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview what would be synced without making changes"
    )
    parser.add_argument(
        "--top-repos",
        type=int,
        default=DEFAULT_TOP_REPOS,
        metavar="N",
        help=f"Number of top repos to fetch contributors from (default: {DEFAULT_TOP_REPOS})"
    )
    parser.add_argument(
        "--db-path",
        metavar="PATH",
        help="Custom database path"
    )
    parser.add_argument(
        "--resume-from",
        type=int,
        default=0,
        metavar="INDEX",
        help="Resume sync from company index (for interrupted syncs)"
    )

    return parser


def list_companies_cmd() -> None:
    """Print list of all tracked companies."""
    print("\nTracked Companies:")
    print("=" * 60)

    for category in co.CATEGORIES:
        companies_in_cat = co.get_companies_by_category(category)
        if companies_in_cat:
            print(f"\n{category}:")
            for c in companies_in_cat:
                aliases = f" (aka {', '.join(c.aliases)})" if c.aliases else ""
                print(f"  - {c.name} [{c.github_org}]{aliases}")

    print(f"\nTotal: {len(co.COMPANIES)} companies")


def print_stats(stats: SyncStats) -> None:
    """Print sync statistics."""
    print("\n" + "=" * 60)
    print("Sync Statistics:")
    print("=" * 60)
    print(f"Companies processed:  {stats.companies_processed}")
    print(f"Companies failed:     {stats.companies_failed}")
    print(f"Developers created:   {stats.developers_created}")
    print(f"Developers updated:   {stats.developers_updated}")
    print(f"Developers skipped:   {stats.developers_skipped}")
    print(f"Snapshots created:    {stats.snapshots_created}")
    print(f"API requests made:    {stats.api_requests}")
    print(f"Rate limit waits:     {stats.rate_limit_waits}")
    print(f"Duration:             {stats.duration_seconds:.1f} seconds")

    if stats.errors:
        print(f"\nErrors ({len(stats.errors)}):")
        for error in stats.errors[:10]:  # Show first 10 errors
            print(f"  - {error}")
        if len(stats.errors) > 10:
            print(f"  ... and {len(stats.errors) - 10} more")


def main(args: Optional[list[str]] = None) -> int:
    """
    Main entry point for the CLI.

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

    # Handle --list-companies
    if parsed.list_companies:
        list_companies_cmd()
        return 0

    # Handle --dry-run
    if parsed.dry_run:
        print("\n*** DRY RUN MODE - No changes will be made ***\n")
        if parsed.all:
            print(f"Would sync {len(co.COMPANIES)} companies")
            for i, c in enumerate(co.COMPANIES, 1):
                print(f"  {i}. {c.name} ({c.github_org})")
        else:
            company = co.find_company(parsed.company)
            if company:
                print(f"Would sync: {company.name} ({company.github_org})")
            else:
                print(f"Company not found: {parsed.company}")
                return 1
        return 0

    # Check for GitHub token
    client = gh.GitHubClient()
    if not client.is_authenticated:
        print("\nWARNING: No GitHub token found. Using unauthenticated requests.")
        print("         Rate limit: 60 requests/hour (vs 5000 with token)")
        print("         Set GITHUB_TOKEN environment variable to increase limits.\n")

    # Create progress reporter
    progress = ConsoleProgress(verbose=parsed.verbose)

    # Create sync engine
    engine = SyncEngine(
        client=client,
        db_path=parsed.db_path,
        progress=progress,
        top_repos=parsed.top_repos,
    )

    try:
        if parsed.all:
            stats = engine.sync_companies(resume_from=parsed.resume_from)
        else:
            stats = engine.sync_company_by_name(parsed.company)

        print_stats(stats)

        if stats.companies_failed > 0 or stats.errors:
            return 1
        return 0

    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n\nSync interrupted by user.")
        print(f"To resume, use: --resume-from {engine._state.last_company_index}")
        return 130


if __name__ == "__main__":
    sys.exit(main())
