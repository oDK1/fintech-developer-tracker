"""
GitHub API Fetcher for Fintech Developer Tracker.

Provides functions to fetch organization members, user profiles,
and handle rate limiting for the GitHub API.
"""

import logging
import os
import time
from dataclasses import dataclass
from typing import Any, Optional
from urllib.parse import urljoin

import urllib.request
import urllib.error
import json

logger = logging.getLogger(__name__)

# =============================================================================
# Constants
# =============================================================================

GITHUB_API_BASE = "https://api.github.com"

# Rate limits per hour
RATE_LIMIT_UNAUTHENTICATED = 60
RATE_LIMIT_AUTHENTICATED = 5000

# Default settings
DEFAULT_PER_PAGE = 100
MAX_RETRIES = 3
RETRY_BACKOFF_FACTOR = 2.0


# =============================================================================
# Exceptions
# =============================================================================

class GitHubAPIError(Exception):
    """Base exception for GitHub API errors."""
    pass


class RateLimitError(GitHubAPIError):
    """Raised when rate limit is exceeded."""
    def __init__(self, message: str, reset_at: Optional[int] = None):
        super().__init__(message)
        self.reset_at = reset_at


class NotFoundError(GitHubAPIError):
    """Raised when a resource is not found (404)."""
    pass


class AuthenticationError(GitHubAPIError):
    """Raised when authentication fails."""
    pass


# =============================================================================
# Rate Limit State
# =============================================================================

@dataclass
class RateLimitState:
    """Tracks GitHub API rate limit state."""
    limit: int = RATE_LIMIT_UNAUTHENTICATED
    remaining: int = RATE_LIMIT_UNAUTHENTICATED
    reset_at: int = 0

    def is_exhausted(self) -> bool:
        """Check if rate limit is exhausted."""
        return self.remaining <= 0 and time.time() < self.reset_at

    def seconds_until_reset(self) -> float:
        """Get seconds until rate limit resets."""
        return max(0, self.reset_at - time.time())

    def update_from_headers(self, headers: dict) -> None:
        """Update state from GitHub API response headers."""
        if "X-RateLimit-Limit" in headers:
            self.limit = int(headers["X-RateLimit-Limit"])
        if "X-RateLimit-Remaining" in headers:
            self.remaining = int(headers["X-RateLimit-Remaining"])
        if "X-RateLimit-Reset" in headers:
            self.reset_at = int(headers["X-RateLimit-Reset"])


# =============================================================================
# GitHub Client
# =============================================================================

class GitHubClient:
    """
    Client for interacting with the GitHub API.

    Supports both authenticated and unauthenticated requests,
    with automatic rate limit handling and retries.
    """

    def __init__(self, token: Optional[str] = None):
        """
        Initialize GitHub client.

        Args:
            token: GitHub personal access token. If not provided,
                   will try to read from GITHUB_TOKEN environment variable.
                   If neither is available, uses unauthenticated requests.
        """
        self._token = token or os.environ.get("GITHUB_TOKEN")
        self._rate_limit = RateLimitState()

        if self._token:
            self._rate_limit.limit = RATE_LIMIT_AUTHENTICATED
            self._rate_limit.remaining = RATE_LIMIT_AUTHENTICATED
            logger.info("GitHub client initialized with authentication")
        else:
            logger.info("GitHub client initialized without authentication (limited to 60 req/hr)")

    @property
    def is_authenticated(self) -> bool:
        """Check if client has authentication token."""
        return self._token is not None

    @property
    def rate_limit(self) -> RateLimitState:
        """Get current rate limit state."""
        return self._rate_limit

    def _build_headers(self) -> dict[str, str]:
        """Build request headers."""
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "fintech-tracker/0.1.0",
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    def _make_request(
        self,
        endpoint: str,
        params: Optional[dict] = None,
        retry_count: int = 0
    ) -> tuple[Any, dict]:
        """
        Make a request to the GitHub API.

        Args:
            endpoint: API endpoint (relative to base URL)
            params: Optional query parameters
            retry_count: Current retry attempt number

        Returns:
            Tuple of (response_data, response_headers)

        Raises:
            RateLimitError: If rate limit is exceeded
            NotFoundError: If resource not found
            AuthenticationError: If authentication fails
            GitHubAPIError: For other API errors
        """
        # Check if rate limited
        if self._rate_limit.is_exhausted():
            wait_time = self._rate_limit.seconds_until_reset()
            raise RateLimitError(
                f"Rate limit exceeded. Resets in {wait_time:.0f} seconds.",
                reset_at=self._rate_limit.reset_at
            )

        # Build URL with params
        url = urljoin(GITHUB_API_BASE + "/", endpoint.lstrip("/"))
        if params:
            query_string = "&".join(f"{k}={v}" for k, v in params.items() if v is not None)
            if query_string:
                url = f"{url}?{query_string}"

        logger.debug(f"Making request to: {url}")

        try:
            request = urllib.request.Request(url, headers=self._build_headers())
            with urllib.request.urlopen(request, timeout=30) as response:
                # Update rate limit from headers
                response_headers = dict(response.headers)
                self._rate_limit.update_from_headers(response_headers)

                data = json.loads(response.read().decode("utf-8"))
                return data, response_headers

        except urllib.error.HTTPError as e:
            # Update rate limit even on error
            response_headers = dict(e.headers) if e.headers else {}
            self._rate_limit.update_from_headers(response_headers)

            if e.code == 401:
                raise AuthenticationError("Invalid or expired GitHub token")

            if e.code == 403:
                # Could be rate limit or other forbidden
                if self._rate_limit.remaining == 0:
                    raise RateLimitError(
                        "Rate limit exceeded",
                        reset_at=self._rate_limit.reset_at
                    )
                raise GitHubAPIError(f"Forbidden: {e.reason}")

            if e.code == 404:
                raise NotFoundError(f"Resource not found: {endpoint}")

            if e.code == 422:
                raise GitHubAPIError(f"Validation failed: {e.reason}")

            if e.code >= 500:
                # Server error - retry with backoff
                if retry_count < MAX_RETRIES:
                    wait_time = RETRY_BACKOFF_FACTOR ** retry_count
                    logger.warning(f"Server error {e.code}, retrying in {wait_time}s...")
                    time.sleep(wait_time)
                    return self._make_request(endpoint, params, retry_count + 1)

            raise GitHubAPIError(f"GitHub API error {e.code}: {e.reason}")

        except urllib.error.URLError as e:
            if retry_count < MAX_RETRIES:
                wait_time = RETRY_BACKOFF_FACTOR ** retry_count
                logger.warning(f"Network error, retrying in {wait_time}s: {e}")
                time.sleep(wait_time)
                return self._make_request(endpoint, params, retry_count + 1)
            raise GitHubAPIError(f"Network error: {e.reason}")

    def _paginate(
        self,
        endpoint: str,
        params: Optional[dict] = None,
        max_pages: Optional[int] = None
    ) -> list[Any]:
        """
        Fetch all pages from a paginated endpoint.

        Args:
            endpoint: API endpoint
            params: Query parameters
            max_pages: Maximum number of pages to fetch (None for all)

        Returns:
            List of all items from all pages
        """
        all_items = []
        page = 1
        params = params or {}
        params["per_page"] = DEFAULT_PER_PAGE

        while True:
            if max_pages and page > max_pages:
                break

            params["page"] = page
            data, headers = self._make_request(endpoint, params)

            if not isinstance(data, list):
                # Not a paginated endpoint
                return [data]

            all_items.extend(data)

            # Check if there are more pages
            if len(data) < DEFAULT_PER_PAGE:
                break

            page += 1

        return all_items

    # =========================================================================
    # Public API Methods
    # =========================================================================

    def get_org_info(self, org_name: str) -> dict[str, Any]:
        """
        Get organization information.

        Args:
            org_name: GitHub organization name

        Returns:
            Organization data including:
            - login: Organization username
            - id: Organization ID
            - name: Display name
            - description: Organization description
            - blog: Website URL
            - location: Location
            - public_repos: Number of public repos
            - followers: Number of followers
            - created_at: Creation timestamp
            - avatar_url: Avatar image URL

        Raises:
            NotFoundError: If organization doesn't exist
            GitHubAPIError: For other API errors
        """
        data, _ = self._make_request(f"/orgs/{org_name}")
        return {
            "login": data.get("login"),
            "id": data.get("id"),
            "name": data.get("name"),
            "description": data.get("description"),
            "blog": data.get("blog"),
            "location": data.get("location"),
            "public_repos": data.get("public_repos"),
            "followers": data.get("followers"),
            "created_at": data.get("created_at"),
            "avatar_url": data.get("avatar_url"),
            "html_url": data.get("html_url"),
        }

    def get_org_members(
        self,
        org_name: str,
        max_pages: Optional[int] = None
    ) -> list[dict[str, Any]]:
        """
        Get public members of an organization.

        Note: Only returns members with public membership visibility.
        Some orgs have all private memberships, returning empty list.

        Args:
            org_name: GitHub organization name
            max_pages: Maximum number of pages to fetch

        Returns:
            List of member data, each containing:
            - login: Username
            - id: User ID
            - avatar_url: Avatar image URL
            - html_url: Profile URL

        Raises:
            NotFoundError: If organization doesn't exist
            GitHubAPIError: For other API errors
        """
        items = self._paginate(f"/orgs/{org_name}/public_members", max_pages=max_pages)
        return [
            {
                "login": m.get("login"),
                "id": m.get("id"),
                "avatar_url": m.get("avatar_url"),
                "html_url": m.get("html_url"),
            }
            for m in items
        ]

    def get_user_profile(self, username: str) -> dict[str, Any]:
        """
        Get detailed user profile.

        Args:
            username: GitHub username

        Returns:
            User profile data including:
            - login: Username
            - id: User ID
            - name: Display name
            - bio: User bio
            - company: Company field
            - blog: Website/blog URL
            - location: Location
            - email: Public email
            - twitter_username: Twitter handle
            - public_repos: Number of public repos
            - followers: Number of followers
            - following: Number following
            - created_at: Account creation timestamp
            - avatar_url: Avatar image URL
            - html_url: Profile URL

        Raises:
            NotFoundError: If user doesn't exist
            GitHubAPIError: For other API errors
        """
        data, _ = self._make_request(f"/users/{username}")
        return {
            "login": data.get("login"),
            "id": data.get("id"),
            "name": data.get("name"),
            "bio": data.get("bio"),
            "company": data.get("company"),
            "blog": data.get("blog"),
            "location": data.get("location"),
            "email": data.get("email"),
            "twitter_username": data.get("twitter_username"),
            "public_repos": data.get("public_repos"),
            "followers": data.get("followers"),
            "following": data.get("following"),
            "created_at": data.get("created_at"),
            "avatar_url": data.get("avatar_url"),
            "html_url": data.get("html_url"),
            "hireable": data.get("hireable"),
        }

    def get_user_orgs(
        self,
        username: str,
        max_pages: Optional[int] = None
    ) -> list[dict[str, Any]]:
        """
        Get list of public organizations a user belongs to.

        Args:
            username: GitHub username
            max_pages: Maximum number of pages to fetch

        Returns:
            List of organization data, each containing:
            - login: Organization username
            - id: Organization ID
            - description: Organization description
            - avatar_url: Avatar image URL

        Raises:
            NotFoundError: If user doesn't exist
            GitHubAPIError: For other API errors
        """
        items = self._paginate(f"/users/{username}/orgs", max_pages=max_pages)
        return [
            {
                "login": o.get("login"),
                "id": o.get("id"),
                "description": o.get("description"),
                "avatar_url": o.get("avatar_url"),
            }
            for o in items
        ]

    def get_org_repos(
        self,
        org_name: str,
        max_pages: Optional[int] = None,
        sort: str = "pushed"
    ) -> list[dict[str, Any]]:
        """
        Get public repositories of an organization.

        Args:
            org_name: GitHub organization name
            max_pages: Maximum number of pages to fetch
            sort: Sort by: pushed, full_name, created, updated

        Returns:
            List of repository data

        Raises:
            NotFoundError: If organization doesn't exist
            GitHubAPIError: For other API errors
        """
        items = self._paginate(
            f"/orgs/{org_name}/repos",
            params={"sort": sort, "type": "public"},
            max_pages=max_pages
        )
        return [
            {
                "name": r.get("name"),
                "full_name": r.get("full_name"),
                "description": r.get("description"),
                "html_url": r.get("html_url"),
                "language": r.get("language"),
                "stargazers_count": r.get("stargazers_count"),
                "forks_count": r.get("forks_count"),
                "pushed_at": r.get("pushed_at"),
                "created_at": r.get("created_at"),
            }
            for r in items
        ]

    def get_repo_contributors(
        self,
        owner: str,
        repo: str,
        max_pages: Optional[int] = None
    ) -> list[dict[str, Any]]:
        """
        Get contributors to a repository.

        Args:
            owner: Repository owner (user or org)
            repo: Repository name
            max_pages: Maximum number of pages to fetch

        Returns:
            List of contributor data, sorted by contributions descending

        Raises:
            NotFoundError: If repository doesn't exist
            GitHubAPIError: For other API errors
        """
        items = self._paginate(
            f"/repos/{owner}/{repo}/contributors",
            max_pages=max_pages
        )
        return [
            {
                "login": c.get("login"),
                "id": c.get("id"),
                "contributions": c.get("contributions"),
                "avatar_url": c.get("avatar_url"),
                "html_url": c.get("html_url"),
            }
            for c in items
        ]

    def get_user_repos(
        self,
        username: str,
        max_pages: Optional[int] = None,
        sort: str = "created"
    ) -> list[dict[str, Any]]:
        """
        Get public repositories of a user.

        Args:
            username: GitHub username
            max_pages: Maximum number of pages to fetch
            sort: Sort by: created, updated, pushed, full_name

        Returns:
            List of repository data

        Raises:
            NotFoundError: If user doesn't exist
            GitHubAPIError: For other API errors
        """
        items = self._paginate(
            f"/users/{username}/repos",
            params={"sort": sort, "type": "owner", "direction": "desc"},
            max_pages=max_pages
        )
        return [
            {
                "name": r.get("name"),
                "full_name": r.get("full_name"),
                "description": r.get("description"),
                "html_url": r.get("html_url"),
                "language": r.get("language"),
                "stargazers_count": r.get("stargazers_count"),
                "forks_count": r.get("forks_count"),
                "pushed_at": r.get("pushed_at"),
                "created_at": r.get("created_at"),
            }
            for r in items
        ]

    def check_rate_limit(self) -> dict[str, Any]:
        """
        Check current rate limit status directly from API.

        Returns:
            Rate limit data including:
            - limit: Total requests allowed per hour
            - remaining: Requests remaining
            - reset: Unix timestamp when limit resets
            - used: Requests used this hour
        """
        data, _ = self._make_request("/rate_limit")
        core = data.get("resources", {}).get("core", {})
        return {
            "limit": core.get("limit"),
            "remaining": core.get("remaining"),
            "reset": core.get("reset"),
            "used": core.get("used"),
        }


# =============================================================================
# Convenience Functions (module-level)
# =============================================================================

# Default client instance (created on first use)
_default_client: Optional[GitHubClient] = None


def get_client() -> GitHubClient:
    """Get or create the default GitHub client."""
    global _default_client
    if _default_client is None:
        _default_client = GitHubClient()
    return _default_client


def set_client(client: GitHubClient) -> None:
    """Set the default GitHub client."""
    global _default_client
    _default_client = client


def get_org_info(org_name: str) -> dict[str, Any]:
    """Get organization information using default client."""
    return get_client().get_org_info(org_name)


def get_org_members(org_name: str, max_pages: Optional[int] = None) -> list[dict[str, Any]]:
    """Get public members of an organization using default client."""
    return get_client().get_org_members(org_name, max_pages)


def get_user_profile(username: str) -> dict[str, Any]:
    """Get detailed user profile using default client."""
    return get_client().get_user_profile(username)


def get_user_orgs(username: str, max_pages: Optional[int] = None) -> list[dict[str, Any]]:
    """Get list of organizations a user belongs to using default client."""
    return get_client().get_user_orgs(username, max_pages)


def get_org_repos(org_name: str, max_pages: Optional[int] = None) -> list[dict[str, Any]]:
    """Get public repositories of an organization using default client."""
    return get_client().get_org_repos(org_name, max_pages)


def get_repo_contributors(
    owner: str,
    repo: str,
    max_pages: Optional[int] = None
) -> list[dict[str, Any]]:
    """Get contributors to a repository using default client."""
    return get_client().get_repo_contributors(owner, repo, max_pages)


def get_user_repos(
    username: str,
    max_pages: Optional[int] = None,
    sort: str = "created"
) -> list[dict[str, Any]]:
    """Get public repositories of a user using default client."""
    return get_client().get_user_repos(username, max_pages, sort)
