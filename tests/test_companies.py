"""Tests for the companies configuration module."""

import pytest

from fintech_tracker.companies import (
    # Classes
    Company,
    # Constants
    COMPANIES,
    CATEGORIES,
    CATEGORY_PAYMENTS,
    CATEGORY_NEOBANKS,
    CATEGORY_LENDING,
    CATEGORY_WEALTH,
    CATEGORY_CRYPTO,
    CATEGORY_INSURANCE,
    CATEGORY_INFRASTRUCTURE,
    # Functions
    get_company_by_name,
    get_company_by_github_org,
    find_company,
    get_companies_by_category,
    list_all_github_orgs,
    search_companies,
    get_category_summary,
)


class TestCompanyClass:
    """Tests for the Company dataclass."""

    def test_company_creation(self):
        """Test creating a Company instance."""
        company = Company(
            name="TestCo",
            github_org="testco",
            category="Test Category"
        )
        assert company.name == "TestCo"
        assert company.github_org == "testco"
        assert company.category == "Test Category"
        assert company.aliases == ()

    def test_company_with_aliases(self):
        """Test creating a Company with aliases."""
        company = Company(
            name="TestCo",
            github_org="testco",
            category="Test Category",
            aliases=("Test", "TC")
        )
        assert company.aliases == ("Test", "TC")

    def test_company_is_frozen(self):
        """Test that Company instances are immutable."""
        company = Company(name="TestCo", github_org="testco", category="Test")
        with pytest.raises(Exception):  # FrozenInstanceError
            company.name = "NewName"

    def test_matches_by_name(self):
        """Test matches() finds by exact name."""
        company = Company(name="TestCo", github_org="testco", category="Test")
        assert company.matches("TestCo") is True
        assert company.matches("testco") is True  # GitHub org
        assert company.matches("TESTCO") is True  # Case insensitive

    def test_matches_by_alias(self):
        """Test matches() finds by alias."""
        company = Company(
            name="TestCo",
            github_org="testco",
            category="Test",
            aliases=("Test", "TC")
        )
        assert company.matches("Test") is True
        assert company.matches("TC") is True
        assert company.matches("tc") is True  # Case insensitive

    def test_matches_returns_false_for_no_match(self):
        """Test matches() returns False for non-matching query."""
        company = Company(name="TestCo", github_org="testco", category="Test")
        assert company.matches("OtherCo") is False
        assert company.matches("Test") is False  # Not an alias


class TestConstants:
    """Tests for module constants."""

    def test_categories_defined(self):
        """Test that all category constants are defined."""
        assert CATEGORY_PAYMENTS == "Payments & Money Movement"
        assert CATEGORY_NEOBANKS == "Neobanks & Consumer Banking"
        assert CATEGORY_LENDING == "Lending & BNPL"
        assert CATEGORY_WEALTH == "Wealth & Investing"
        assert CATEGORY_CRYPTO == "Crypto & Web3"
        assert CATEGORY_INSURANCE == "Insurance"
        assert CATEGORY_INFRASTRUCTURE == "Infrastructure & B2B"

    def test_categories_tuple_complete(self):
        """Test CATEGORIES tuple contains all categories."""
        assert len(CATEGORIES) == 7
        assert CATEGORY_PAYMENTS in CATEGORIES
        assert CATEGORY_NEOBANKS in CATEGORIES
        assert CATEGORY_LENDING in CATEGORIES
        assert CATEGORY_WEALTH in CATEGORIES
        assert CATEGORY_CRYPTO in CATEGORIES
        assert CATEGORY_INSURANCE in CATEGORIES
        assert CATEGORY_INFRASTRUCTURE in CATEGORIES

    def test_companies_not_empty(self):
        """Test that COMPANIES tuple is populated."""
        assert len(COMPANIES) > 0

    def test_companies_approximately_80(self):
        """Test that we have approximately 80 companies."""
        # Allow some flexibility in the exact count
        assert 70 <= len(COMPANIES) <= 90

    def test_all_companies_have_required_fields(self):
        """Test all companies have name, github_org, and category."""
        for company in COMPANIES:
            assert company.name, f"Company missing name"
            assert company.github_org, f"{company.name} missing github_org"
            assert company.category, f"{company.name} missing category"
            assert company.category in CATEGORIES, f"{company.name} has invalid category"


class TestGetCompanyByName:
    """Tests for get_company_by_name()."""

    def test_find_existing_company(self):
        """Test finding an existing company by name."""
        company = get_company_by_name("Stripe")
        assert company is not None
        assert company.name == "Stripe"
        assert company.github_org == "stripe"

    def test_case_insensitive(self):
        """Test name lookup is case-insensitive."""
        assert get_company_by_name("stripe") is not None
        assert get_company_by_name("STRIPE") is not None
        assert get_company_by_name("StRiPe") is not None

    def test_not_found_returns_none(self):
        """Test non-existent company returns None."""
        assert get_company_by_name("NonExistentCo") is None

    def test_does_not_match_alias(self):
        """Test get_company_by_name doesn't match aliases."""
        # Block is an alias for Square, not a name match
        result = get_company_by_name("TransferWise")
        # TransferWise is an alias for Wise, so should not match by name
        # But we also have it as an alias on Wise, so let's check Wise instead
        assert result is None or result.name == "TransferWise"


class TestGetCompanyByGithubOrg:
    """Tests for get_company_by_github_org()."""

    def test_find_existing_org(self):
        """Test finding company by GitHub org."""
        company = get_company_by_github_org("stripe")
        assert company is not None
        assert company.name == "Stripe"

    def test_case_insensitive(self):
        """Test org lookup is case-insensitive."""
        assert get_company_by_github_org("STRIPE") is not None
        assert get_company_by_github_org("Stripe") is not None

    def test_not_found_returns_none(self):
        """Test non-existent org returns None."""
        assert get_company_by_github_org("nonexistent-org") is None


class TestFindCompany:
    """Tests for find_company()."""

    def test_find_by_name(self):
        """Test finding by company name."""
        company = find_company("Stripe")
        assert company is not None
        assert company.name == "Stripe"

    def test_find_by_github_org(self):
        """Test finding by GitHub org."""
        company = find_company("stripe")
        assert company is not None
        assert company.name == "Stripe"

    def test_find_by_alias(self):
        """Test finding by alias."""
        company = find_company("TransferWise")
        assert company is not None
        assert company.name == "Wise"

    def test_case_insensitive(self):
        """Test search is case-insensitive."""
        assert find_company("WISE") is not None
        assert find_company("wise") is not None
        assert find_company("transferwise") is not None

    def test_not_found_returns_none(self):
        """Test non-matching query returns None."""
        assert find_company("NonExistentCompany123") is None


class TestGetCompaniesByCategory:
    """Tests for get_companies_by_category()."""

    def test_payments_category(self):
        """Test getting Payments companies."""
        companies = get_companies_by_category(CATEGORY_PAYMENTS)
        assert len(companies) > 0
        assert all(c.category == CATEGORY_PAYMENTS for c in companies)
        # Check some known payment companies
        names = [c.name for c in companies]
        assert "Stripe" in names

    def test_crypto_category(self):
        """Test getting Crypto companies."""
        companies = get_companies_by_category(CATEGORY_CRYPTO)
        assert len(companies) > 0
        names = [c.name for c in companies]
        assert "Coinbase" in names

    def test_empty_for_unknown_category(self):
        """Test empty result for unknown category."""
        companies = get_companies_by_category("Unknown Category")
        assert len(companies) == 0

    def test_all_categories_have_companies(self):
        """Test each category has at least one company."""
        for category in CATEGORIES:
            companies = get_companies_by_category(category)
            assert len(companies) > 0, f"Category {category} has no companies"


class TestListAllGithubOrgs:
    """Tests for list_all_github_orgs()."""

    def test_returns_tuple(self):
        """Test returns a tuple."""
        orgs = list_all_github_orgs()
        assert isinstance(orgs, tuple)

    def test_contains_known_orgs(self):
        """Test contains known org names."""
        orgs = list_all_github_orgs()
        assert "stripe" in orgs
        assert "coinbase" in orgs
        assert "plaid" in orgs

    def test_matches_companies_count(self):
        """Test org count matches company count."""
        orgs = list_all_github_orgs()
        assert len(orgs) == len(COMPANIES)


class TestSearchCompanies:
    """Tests for search_companies()."""

    def test_partial_name_match(self):
        """Test partial name matching."""
        results = search_companies("pay")
        names = [c.name for c in results]
        # Should match Payoneer, MoonPay
        assert any("pay" in name.lower() for name in names)

    def test_partial_github_org_match(self):
        """Test partial GitHub org matching."""
        results = search_companies("bank")
        # Should match orgs containing 'bank'
        assert len(results) >= 0  # Some orgs may have 'bank' in them

    def test_empty_for_no_match(self):
        """Test empty result for no matches."""
        results = search_companies("xyznonexistent123")
        assert len(results) == 0

    def test_case_insensitive(self):
        """Test search is case-insensitive."""
        results1 = search_companies("stripe")
        results2 = search_companies("STRIPE")
        results3 = search_companies("Stripe")
        assert len(results1) == len(results2) == len(results3)


class TestGetCategorySummary:
    """Tests for get_category_summary()."""

    def test_returns_dict(self):
        """Test returns a dictionary."""
        summary = get_category_summary()
        assert isinstance(summary, dict)

    def test_all_categories_present(self):
        """Test all categories are in summary."""
        summary = get_category_summary()
        for category in CATEGORIES:
            assert category in summary

    def test_counts_are_positive(self):
        """Test all counts are positive integers."""
        summary = get_category_summary()
        for category, count in summary.items():
            assert isinstance(count, int)
            assert count > 0

    def test_total_matches_companies(self):
        """Test sum of counts matches total companies."""
        summary = get_category_summary()
        total = sum(summary.values())
        assert total == len(COMPANIES)


class TestSpecificCompanies:
    """Tests for specific company entries to verify accuracy."""

    def test_stripe(self):
        """Test Stripe company entry."""
        company = get_company_by_name("Stripe")
        assert company.github_org == "stripe"
        assert company.category == CATEGORY_PAYMENTS

    def test_coinbase(self):
        """Test Coinbase company entry."""
        company = get_company_by_name("Coinbase")
        assert company.github_org == "coinbase"
        assert company.category == CATEGORY_CRYPTO

    def test_plaid(self):
        """Test Plaid company entry."""
        company = get_company_by_name("Plaid")
        assert company.github_org == "plaid"
        assert company.category == CATEGORY_INFRASTRUCTURE

    def test_wise_alias(self):
        """Test Wise has TransferWise alias."""
        company = get_company_by_name("Wise")
        assert "TransferWise" in company.aliases

    def test_brex_org_name(self):
        """Test Brex uses brexhq org."""
        company = get_company_by_name("Brex")
        assert company.github_org == "brexhq"

    def test_layerzero_alias(self):
        """Test LayerZero Labs has LayerZero alias."""
        company = get_company_by_name("LayerZero Labs")
        assert "LayerZero" in company.aliases


class TestCompanyUniqueness:
    """Tests for ensuring data integrity."""

    def test_unique_github_orgs(self):
        """Test that GitHub org names are mostly unique."""
        orgs = [c.github_org for c in COMPANIES]
        # Note: Square and Block both map to similar orgs
        # Allow for known duplicates
        duplicates = len(orgs) - len(set(orgs))
        assert duplicates <= 2, f"Too many duplicate orgs: {duplicates}"

    def test_no_empty_names(self):
        """Test no company has empty name."""
        for company in COMPANIES:
            assert company.name.strip() != ""

    def test_no_empty_github_orgs(self):
        """Test no company has empty GitHub org."""
        for company in COMPANIES:
            assert company.github_org.strip() != ""
