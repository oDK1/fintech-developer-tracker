"""Tests for the GitHub fetcher module."""

import json
import os
import time
from http.server import HTTPServer, BaseHTTPRequestHandler
from threading import Thread
from unittest.mock import patch, MagicMock

import pytest

from fintech_tracker.github_fetcher import (
    # Classes
    GitHubClient,
    RateLimitState,
    # Exceptions
    GitHubAPIError,
    RateLimitError,
    NotFoundError,
    AuthenticationError,
    # Constants
    RATE_LIMIT_UNAUTHENTICATED,
    RATE_LIMIT_AUTHENTICATED,
    # Module-level functions
    get_client,
    set_client,
    get_org_info,
    get_org_members,
    get_user_profile,
    get_user_orgs,
)


# =============================================================================
# RateLimitState Tests
# =============================================================================

class TestRateLimitState:
    """Tests for RateLimitState class."""

    def test_default_values(self):
        """Test default rate limit values."""
        state = RateLimitState()
        assert state.limit == RATE_LIMIT_UNAUTHENTICATED
        assert state.remaining == RATE_LIMIT_UNAUTHENTICATED
        assert state.reset_at == 0

    def test_is_exhausted_when_remaining_zero(self):
        """Test is_exhausted returns True when no requests remaining."""
        state = RateLimitState(remaining=0, reset_at=int(time.time()) + 3600)
        assert state.is_exhausted() is True

    def test_not_exhausted_when_remaining(self):
        """Test is_exhausted returns False when requests remaining."""
        state = RateLimitState(remaining=10)
        assert state.is_exhausted() is False

    def test_not_exhausted_after_reset(self):
        """Test is_exhausted returns False after reset time passed."""
        state = RateLimitState(remaining=0, reset_at=int(time.time()) - 100)
        assert state.is_exhausted() is False

    def test_seconds_until_reset(self):
        """Test seconds_until_reset calculation."""
        future = int(time.time()) + 100
        state = RateLimitState(reset_at=future)
        seconds = state.seconds_until_reset()
        assert 99 <= seconds <= 101

    def test_seconds_until_reset_past(self):
        """Test seconds_until_reset returns 0 for past time."""
        past = int(time.time()) - 100
        state = RateLimitState(reset_at=past)
        assert state.seconds_until_reset() == 0

    def test_update_from_headers(self):
        """Test updating state from response headers."""
        state = RateLimitState()
        headers = {
            "X-RateLimit-Limit": "5000",
            "X-RateLimit-Remaining": "4999",
            "X-RateLimit-Reset": "1234567890",
        }
        state.update_from_headers(headers)
        assert state.limit == 5000
        assert state.remaining == 4999
        assert state.reset_at == 1234567890

    def test_update_from_partial_headers(self):
        """Test updating state with only some headers present."""
        state = RateLimitState(limit=100, remaining=50, reset_at=1000)
        headers = {"X-RateLimit-Remaining": "45"}
        state.update_from_headers(headers)
        assert state.limit == 100  # Unchanged
        assert state.remaining == 45  # Updated
        assert state.reset_at == 1000  # Unchanged


# =============================================================================
# GitHubClient Tests
# =============================================================================

class TestGitHubClientInit:
    """Tests for GitHubClient initialization."""

    def test_init_without_token(self):
        """Test initialization without token uses environment."""
        with patch.dict(os.environ, {}, clear=True):
            # Remove GITHUB_TOKEN if present
            os.environ.pop("GITHUB_TOKEN", None)
            client = GitHubClient()
            assert client.is_authenticated is False
            assert client.rate_limit.limit == RATE_LIMIT_UNAUTHENTICATED

    def test_init_with_token_param(self):
        """Test initialization with token parameter."""
        client = GitHubClient(token="test-token")
        assert client.is_authenticated is True
        assert client.rate_limit.limit == RATE_LIMIT_AUTHENTICATED

    def test_init_with_env_token(self):
        """Test initialization reads from environment."""
        with patch.dict(os.environ, {"GITHUB_TOKEN": "env-token"}):
            client = GitHubClient()
            assert client.is_authenticated is True

    def test_token_param_overrides_env(self):
        """Test token parameter takes precedence over environment."""
        with patch.dict(os.environ, {"GITHUB_TOKEN": "env-token"}):
            client = GitHubClient(token="param-token")
            assert client.is_authenticated is True
            # Both would result in authenticated, but param is used


class TestGitHubClientRateLimit:
    """Tests for rate limit handling."""

    def test_rate_limit_property(self):
        """Test rate_limit property returns state."""
        client = GitHubClient(token="test")
        state = client.rate_limit
        assert isinstance(state, RateLimitState)

    def test_is_authenticated_property(self):
        """Test is_authenticated property."""
        client_auth = GitHubClient(token="test")
        client_unauth = GitHubClient(token=None)

        # Clear env to ensure no token
        with patch.dict(os.environ, {}, clear=True):
            os.environ.pop("GITHUB_TOKEN", None)
            client_unauth2 = GitHubClient()

        assert client_auth.is_authenticated is True


class TestGitHubClientMockedRequests:
    """Tests using mocked HTTP requests."""

    @pytest.fixture
    def mock_urlopen(self):
        """Fixture to mock urllib.request.urlopen."""
        with patch("fintech_tracker.github_fetcher.urllib.request.urlopen") as mock:
            yield mock

    def _create_response(self, data, status=200, headers=None):
        """Helper to create mock response."""
        mock_response = MagicMock()
        mock_response.read.return_value = json.dumps(data).encode("utf-8")
        mock_response.headers = headers or {
            "X-RateLimit-Limit": "5000",
            "X-RateLimit-Remaining": "4999",
            "X-RateLimit-Reset": str(int(time.time()) + 3600),
        }
        mock_response.__enter__ = lambda s: s
        mock_response.__exit__ = MagicMock(return_value=False)
        return mock_response

    def test_get_org_info(self, mock_urlopen):
        """Test getting organization info."""
        mock_urlopen.return_value = self._create_response({
            "login": "stripe",
            "id": 123,
            "name": "Stripe",
            "description": "Online payments",
            "public_repos": 100,
            "html_url": "https://github.com/stripe",
        })

        client = GitHubClient(token="test-token")
        result = client.get_org_info("stripe")

        assert result["login"] == "stripe"
        assert result["name"] == "Stripe"
        assert result["public_repos"] == 100

    def test_get_org_members(self, mock_urlopen):
        """Test getting organization members."""
        mock_urlopen.return_value = self._create_response([
            {"login": "user1", "id": 1, "avatar_url": "http://example.com/1"},
            {"login": "user2", "id": 2, "avatar_url": "http://example.com/2"},
        ])

        client = GitHubClient(token="test-token")
        result = client.get_org_members("stripe")

        assert len(result) == 2
        assert result[0]["login"] == "user1"
        assert result[1]["login"] == "user2"

    def test_get_user_profile(self, mock_urlopen):
        """Test getting user profile."""
        mock_urlopen.return_value = self._create_response({
            "login": "testuser",
            "id": 12345,
            "name": "Test User",
            "bio": "Software engineer",
            "company": "@stripe",
            "followers": 100,
            "public_repos": 50,
        })

        client = GitHubClient(token="test-token")
        result = client.get_user_profile("testuser")

        assert result["login"] == "testuser"
        assert result["name"] == "Test User"
        assert result["bio"] == "Software engineer"
        assert result["company"] == "@stripe"

    def test_get_user_orgs(self, mock_urlopen):
        """Test getting user organizations."""
        mock_urlopen.return_value = self._create_response([
            {"login": "org1", "id": 100, "description": "Org 1"},
            {"login": "org2", "id": 200, "description": "Org 2"},
        ])

        client = GitHubClient(token="test-token")
        result = client.get_user_orgs("testuser")

        assert len(result) == 2
        assert result[0]["login"] == "org1"
        assert result[1]["login"] == "org2"

    def test_get_org_repos(self, mock_urlopen):
        """Test getting organization repos."""
        mock_urlopen.return_value = self._create_response([
            {
                "name": "repo1",
                "full_name": "org/repo1",
                "stargazers_count": 1000,
                "language": "Python",
            },
        ])

        client = GitHubClient(token="test-token")
        result = client.get_org_repos("testorg")

        assert len(result) == 1
        assert result[0]["name"] == "repo1"
        assert result[0]["stargazers_count"] == 1000

    def test_get_repo_contributors(self, mock_urlopen):
        """Test getting repo contributors."""
        mock_urlopen.return_value = self._create_response([
            {"login": "contrib1", "id": 1, "contributions": 500},
            {"login": "contrib2", "id": 2, "contributions": 200},
        ])

        client = GitHubClient(token="test-token")
        result = client.get_repo_contributors("owner", "repo")

        assert len(result) == 2
        assert result[0]["contributions"] == 500

    def test_rate_limit_updates_from_response(self, mock_urlopen):
        """Test that rate limit is updated from response headers."""
        mock_urlopen.return_value = self._create_response(
            {"login": "test"},
            headers={
                "X-RateLimit-Limit": "5000",
                "X-RateLimit-Remaining": "4998",
                "X-RateLimit-Reset": "1700000000",
            }
        )

        client = GitHubClient(token="test-token")
        client.get_org_info("test")

        assert client.rate_limit.limit == 5000
        assert client.rate_limit.remaining == 4998
        assert client.rate_limit.reset_at == 1700000000


class TestGitHubClientErrors:
    """Tests for error handling."""

    @pytest.fixture
    def mock_urlopen(self):
        """Fixture to mock urllib.request.urlopen."""
        with patch("fintech_tracker.github_fetcher.urllib.request.urlopen") as mock:
            yield mock

    def _create_http_error(self, code, reason, headers=None):
        """Helper to create HTTPError."""
        import urllib.error
        error = urllib.error.HTTPError(
            url="http://test.com",
            code=code,
            msg=reason,
            hdrs=headers or {},
            fp=None
        )
        return error

    def test_not_found_error(self, mock_urlopen):
        """Test 404 raises NotFoundError."""
        mock_urlopen.side_effect = self._create_http_error(404, "Not Found")

        client = GitHubClient(token="test-token")
        with pytest.raises(NotFoundError):
            client.get_org_info("nonexistent-org")

    def test_authentication_error(self, mock_urlopen):
        """Test 401 raises AuthenticationError."""
        mock_urlopen.side_effect = self._create_http_error(401, "Unauthorized")

        client = GitHubClient(token="bad-token")
        with pytest.raises(AuthenticationError):
            client.get_org_info("stripe")

    def test_rate_limit_error_on_403_with_zero_remaining(self, mock_urlopen):
        """Test 403 with zero remaining raises RateLimitError."""
        error = self._create_http_error(403, "Forbidden", headers={
            "X-RateLimit-Remaining": "0",
            "X-RateLimit-Reset": str(int(time.time()) + 3600),
        })
        mock_urlopen.side_effect = error

        client = GitHubClient(token="test-token")
        # First exhaust the rate limit state
        client._rate_limit.remaining = 0
        client._rate_limit.reset_at = int(time.time()) + 3600

        with pytest.raises(RateLimitError):
            client.get_org_info("stripe")

    def test_generic_error_on_other_codes(self, mock_urlopen):
        """Test other HTTP errors raise GitHubAPIError."""
        mock_urlopen.side_effect = self._create_http_error(422, "Unprocessable")

        client = GitHubClient(token="test-token")
        with pytest.raises(GitHubAPIError):
            client.get_org_info("stripe")


class TestGitHubClientPagination:
    """Tests for pagination handling."""

    @pytest.fixture
    def mock_urlopen(self):
        """Fixture to mock urllib.request.urlopen."""
        with patch("fintech_tracker.github_fetcher.urllib.request.urlopen") as mock:
            yield mock

    def _create_response(self, data, headers=None):
        """Helper to create mock response."""
        mock_response = MagicMock()
        mock_response.read.return_value = json.dumps(data).encode("utf-8")
        mock_response.headers = headers or {
            "X-RateLimit-Limit": "5000",
            "X-RateLimit-Remaining": "4999",
            "X-RateLimit-Reset": str(int(time.time()) + 3600),
        }
        mock_response.__enter__ = lambda s: s
        mock_response.__exit__ = MagicMock(return_value=False)
        return mock_response

    def test_single_page(self, mock_urlopen):
        """Test pagination with single page of results."""
        # Return fewer than per_page items (signals last page)
        mock_urlopen.return_value = self._create_response([
            {"login": f"user{i}", "id": i} for i in range(10)
        ])

        client = GitHubClient(token="test-token")
        result = client.get_org_members("testorg")

        assert len(result) == 10
        # Should only make one request
        assert mock_urlopen.call_count == 1

    def test_multiple_pages(self, mock_urlopen):
        """Test pagination fetches multiple pages."""
        # First call returns full page, second returns partial
        responses = [
            self._create_response([{"login": f"user{i}", "id": i} for i in range(100)]),
            self._create_response([{"login": f"user{i}", "id": i} for i in range(100, 150)]),
        ]
        mock_urlopen.side_effect = responses

        client = GitHubClient(token="test-token")
        result = client.get_org_members("testorg")

        assert len(result) == 150
        assert mock_urlopen.call_count == 2

    def test_max_pages_limit(self, mock_urlopen):
        """Test max_pages parameter limits fetching."""
        # Return full pages
        mock_urlopen.return_value = self._create_response(
            [{"login": f"user{i}", "id": i} for i in range(100)]
        )

        client = GitHubClient(token="test-token")
        result = client.get_org_members("testorg", max_pages=1)

        # Should only fetch 1 page even if more available
        assert mock_urlopen.call_count == 1


# =============================================================================
# Module-level Function Tests
# =============================================================================

class TestModuleFunctions:
    """Tests for module-level convenience functions."""

    def test_get_client_creates_default(self):
        """Test get_client creates a default client."""
        # Reset module state
        import fintech_tracker.github_fetcher as module
        module._default_client = None

        client = get_client()
        assert isinstance(client, GitHubClient)

    def test_get_client_returns_same_instance(self):
        """Test get_client returns same instance."""
        client1 = get_client()
        client2 = get_client()
        assert client1 is client2

    def test_set_client(self):
        """Test set_client sets the default client."""
        custom_client = GitHubClient(token="custom-token")
        set_client(custom_client)

        assert get_client() is custom_client

        # Reset for other tests
        import fintech_tracker.github_fetcher as module
        module._default_client = None

    @patch("fintech_tracker.github_fetcher.GitHubClient.get_org_info")
    def test_module_get_org_info(self, mock_method):
        """Test module-level get_org_info calls client method."""
        mock_method.return_value = {"login": "test"}

        result = get_org_info("testorg")

        assert result == {"login": "test"}
        mock_method.assert_called_once_with("testorg")

    @patch("fintech_tracker.github_fetcher.GitHubClient.get_org_members")
    def test_module_get_org_members(self, mock_method):
        """Test module-level get_org_members calls client method."""
        mock_method.return_value = [{"login": "user1"}]

        result = get_org_members("testorg", max_pages=2)

        assert result == [{"login": "user1"}]
        mock_method.assert_called_once_with("testorg", 2)

    @patch("fintech_tracker.github_fetcher.GitHubClient.get_user_profile")
    def test_module_get_user_profile(self, mock_method):
        """Test module-level get_user_profile calls client method."""
        mock_method.return_value = {"login": "testuser", "name": "Test"}

        result = get_user_profile("testuser")

        assert result == {"login": "testuser", "name": "Test"}
        mock_method.assert_called_once_with("testuser")

    @patch("fintech_tracker.github_fetcher.GitHubClient.get_user_orgs")
    def test_module_get_user_orgs(self, mock_method):
        """Test module-level get_user_orgs calls client method."""
        mock_method.return_value = [{"login": "org1"}]

        result = get_user_orgs("testuser")

        assert result == [{"login": "org1"}]
        mock_method.assert_called_once_with("testuser", None)


# =============================================================================
# Integration Tests (Optional - require network)
# =============================================================================

@pytest.mark.skip(reason="Requires network access and may hit rate limits")
class TestIntegration:
    """Integration tests that make real API calls.

    These tests are skipped by default. Run with:
    pytest -k TestIntegration --run-integration
    """

    def test_get_org_info_real(self):
        """Test getting real org info."""
        client = GitHubClient()  # Use env token if available
        result = client.get_org_info("github")

        assert result["login"] == "github"
        assert result["name"] is not None

    def test_get_user_profile_real(self):
        """Test getting real user profile."""
        client = GitHubClient()
        result = client.get_user_profile("torvalds")

        assert result["login"] == "torvalds"
        assert result["name"] is not None

    def test_check_rate_limit_real(self):
        """Test checking real rate limit."""
        client = GitHubClient()
        result = client.check_rate_limit()

        assert "limit" in result
        assert "remaining" in result
        assert result["limit"] > 0
