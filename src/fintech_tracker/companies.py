"""
Company configuration for Fintech Developer Tracker.

Contains the list of tracked fintech companies organized by category,
with mappings from company names to their GitHub organization names.
"""

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Company:
    """A tracked fintech company."""
    name: str
    github_org: str
    category: str
    aliases: tuple[str, ...] = ()

    def matches(self, query: str) -> bool:
        """Check if query matches this company's name or aliases (case-insensitive)."""
        query_lower = query.lower()
        if query_lower == self.name.lower():
            return True
        if query_lower == self.github_org.lower():
            return True
        return any(query_lower == alias.lower() for alias in self.aliases)


# =============================================================================
# Company Categories
# =============================================================================

CATEGORY_PAYMENTS = "Payments & Money Movement"
CATEGORY_NEOBANKS = "Neobanks & Consumer Banking"
CATEGORY_LENDING = "Lending & BNPL"
CATEGORY_WEALTH = "Wealth & Investing"
CATEGORY_CRYPTO = "Crypto & Web3"
CATEGORY_INSURANCE = "Insurance"
CATEGORY_INFRASTRUCTURE = "Infrastructure & B2B"

CATEGORIES = (
    CATEGORY_PAYMENTS,
    CATEGORY_NEOBANKS,
    CATEGORY_LENDING,
    CATEGORY_WEALTH,
    CATEGORY_CRYPTO,
    CATEGORY_INSURANCE,
    CATEGORY_INFRASTRUCTURE,
)


# =============================================================================
# Company List
# =============================================================================

COMPANIES: tuple[Company, ...] = (
    # -------------------------------------------------------------------------
    # Payments & Money Movement
    # -------------------------------------------------------------------------
    Company(name="Stripe", github_org="stripe", category=CATEGORY_PAYMENTS),
    Company(name="Square", github_org="square", category=CATEGORY_PAYMENTS, aliases=("Block",)),
    Company(name="Block", github_org="block", category=CATEGORY_PAYMENTS, aliases=("Square",)),
    Company(name="Adyen", github_org="adyen", category=CATEGORY_PAYMENTS),
    Company(name="Checkout.com", github_org="checkout", category=CATEGORY_PAYMENTS),
    Company(name="Marqeta", github_org="marqeta", category=CATEGORY_PAYMENTS),
    Company(name="Brex", github_org="brexhq", category=CATEGORY_PAYMENTS),
    Company(name="Ramp", github_org="ramp-development", category=CATEGORY_PAYMENTS),
    Company(name="Wise", github_org="transferwise", category=CATEGORY_PAYMENTS, aliases=("TransferWise",)),
    Company(name="Remitly", github_org="remitly", category=CATEGORY_PAYMENTS),
    Company(name="Payoneer", github_org="payoneer", category=CATEGORY_PAYMENTS),
    Company(name="Thunes", github_org="thunes", category=CATEGORY_PAYMENTS),
    Company(name="MoonPay", github_org="moonpay", category=CATEGORY_PAYMENTS),
    Company(name="Airwallex", github_org="airwallex", category=CATEGORY_PAYMENTS),

    # -------------------------------------------------------------------------
    # Neobanks & Consumer Banking
    # -------------------------------------------------------------------------
    Company(name="Chime", github_org="chime", category=CATEGORY_NEOBANKS),
    Company(name="Nubank", github_org="nubank", category=CATEGORY_NEOBANKS),
    Company(name="Revolut", github_org="nickmcdowall", category=CATEGORY_NEOBANKS),  # Note: Official org may differ
    Company(name="N26", github_org="n26", category=CATEGORY_NEOBANKS),
    Company(name="Mercury", github_org="mercurybank", category=CATEGORY_NEOBANKS),
    Company(name="Monzo", github_org="monzo", category=CATEGORY_NEOBANKS),
    Company(name="Current", github_org="current-dev", category=CATEGORY_NEOBANKS),
    Company(name="Varo", github_org="varobank", category=CATEGORY_NEOBANKS),
    Company(name="SoFi", github_org="sofiinc", category=CATEGORY_NEOBANKS),
    Company(name="KOHO", github_org="kohofinancial", category=CATEGORY_NEOBANKS),
    Company(name="Neo Financial", github_org="neo-financial", category=CATEGORY_NEOBANKS),
    Company(name="Dave", github_org="dave-inc", category=CATEGORY_NEOBANKS),
    Company(name="Zopa", github_org="zopauk", category=CATEGORY_NEOBANKS),

    # -------------------------------------------------------------------------
    # Lending & BNPL
    # -------------------------------------------------------------------------
    Company(name="Affirm", github_org="affirm", category=CATEGORY_LENDING),
    Company(name="Klarna", github_org="klarna", category=CATEGORY_LENDING),
    Company(name="Upstart", github_org="upstart-network", category=CATEGORY_LENDING),
    Company(name="LendingClub", github_org="lendingclub", category=CATEGORY_LENDING),
    Company(name="Sunbit", github_org="sunbit", category=CATEGORY_LENDING),
    Company(name="Lendbuzz", github_org="lendbuzz", category=CATEGORY_LENDING),
    Company(name="Wisetack", github_org="wisetack", category=CATEGORY_LENDING),
    Company(name="iwoca", github_org="iwoca", category=CATEGORY_LENDING),
    Company(name="Pipe", github_org="pipe-technologies", category=CATEGORY_LENDING),

    # -------------------------------------------------------------------------
    # Wealth & Investing
    # -------------------------------------------------------------------------
    Company(name="Robinhood", github_org="robinhood", category=CATEGORY_WEALTH),
    Company(name="Public.com", github_org="public-com", category=CATEGORY_WEALTH, aliases=("Public",)),
    Company(name="Wealthfront", github_org="wealthfront", category=CATEGORY_WEALTH),
    Company(name="Betterment", github_org="betterment", category=CATEGORY_WEALTH),
    Company(name="Carta", github_org="carta", category=CATEGORY_WEALTH),
    Company(name="AngelList", github_org="angellist", category=CATEGORY_WEALTH),
    Company(name="Titan", github_org="titan-investing", category=CATEGORY_WEALTH),
    Company(name="Pantera Capital", github_org="panteracapital", category=CATEGORY_WEALTH),

    # -------------------------------------------------------------------------
    # Crypto & Web3
    # -------------------------------------------------------------------------
    Company(name="Coinbase", github_org="coinbase", category=CATEGORY_CRYPTO),
    Company(name="Anchorage", github_org="anchorage", category=CATEGORY_CRYPTO),
    Company(name="Fireblocks", github_org="fireblocks", category=CATEGORY_CRYPTO),
    Company(name="BitGo", github_org="bitgo", category=CATEGORY_CRYPTO),
    Company(name="Phantom", github_org="phantom", category=CATEGORY_CRYPTO),
    Company(name="LayerZero Labs", github_org="layerzero-labs", category=CATEGORY_CRYPTO, aliases=("LayerZero",)),
    Company(name="Wintermute", github_org="wintermute-trading", category=CATEGORY_CRYPTO),
    Company(name="Flowdesk", github_org="flowdesk", category=CATEGORY_CRYPTO),

    # -------------------------------------------------------------------------
    # Insurance
    # -------------------------------------------------------------------------
    Company(name="Lemonade", github_org="lemonade-hq", category=CATEGORY_INSURANCE),
    Company(name="Root", github_org="root-insurance", category=CATEGORY_INSURANCE),
    Company(name="Hippo", github_org="hippo-insurance", category=CATEGORY_INSURANCE),
    Company(name="Coalition", github_org="coalitioninc", category=CATEGORY_INSURANCE),
    Company(name="Kin Insurance", github_org="kin-insurance", category=CATEGORY_INSURANCE, aliases=("Kin",)),
    Company(name="Marshmallow", github_org="marshmallow-insurance", category=CATEGORY_INSURANCE),
    Company(name="INSHUR", github_org="inshur", category=CATEGORY_INSURANCE),

    # -------------------------------------------------------------------------
    # Infrastructure & B2B
    # -------------------------------------------------------------------------
    Company(name="Plaid", github_org="plaid", category=CATEGORY_INFRASTRUCTURE),
    Company(name="MX", github_org="mxenabled", category=CATEGORY_INFRASTRUCTURE),
    Company(name="Unit", github_org="unit-finance", category=CATEGORY_INFRASTRUCTURE),
    Company(name="Alloy", github_org="alloy-automation", category=CATEGORY_INFRASTRUCTURE),
    Company(name="Sardine", github_org="sardine-ai", category=CATEGORY_INFRASTRUCTURE),
    Company(name="Persona", github_org="persona-id", category=CATEGORY_INFRASTRUCTURE),
    Company(name="Taktile", github_org="taktile-org", category=CATEGORY_INFRASTRUCTURE),
    Company(name="Behavox", github_org="behavox", category=CATEGORY_INFRASTRUCTURE),
    Company(name="NYMBUS", github_org="nymbus", category=CATEGORY_INFRASTRUCTURE),
    Company(name="Clear Street", github_org="clear-street", category=CATEGORY_INFRASTRUCTURE),
    Company(name="Drip Capital", github_org="dripcapital", category=CATEGORY_INFRASTRUCTURE),
)


# =============================================================================
# Lookup Functions
# =============================================================================

def get_company_by_name(name: str) -> Optional[Company]:
    """
    Get a company by exact name match (case-insensitive).

    Args:
        name: Company name to look up

    Returns:
        Company if found, None otherwise
    """
    name_lower = name.lower()
    for company in COMPANIES:
        if company.name.lower() == name_lower:
            return company
    return None


def get_company_by_github_org(org: str) -> Optional[Company]:
    """
    Get a company by its GitHub organization name.

    Args:
        org: GitHub organization name

    Returns:
        Company if found, None otherwise
    """
    org_lower = org.lower()
    for company in COMPANIES:
        if company.github_org.lower() == org_lower:
            return company
    return None


def find_company(query: str) -> Optional[Company]:
    """
    Find a company by name, alias, or GitHub org (case-insensitive).

    Args:
        query: Search query

    Returns:
        Company if found, None otherwise
    """
    for company in COMPANIES:
        if company.matches(query):
            return company
    return None


def get_companies_by_category(category: str) -> tuple[Company, ...]:
    """
    Get all companies in a category.

    Args:
        category: Category name

    Returns:
        Tuple of companies in the category
    """
    return tuple(c for c in COMPANIES if c.category == category)


def list_all_github_orgs() -> tuple[str, ...]:
    """
    Get list of all GitHub organization names.

    Returns:
        Tuple of GitHub org names
    """
    return tuple(c.github_org for c in COMPANIES)


def search_companies(query: str) -> tuple[Company, ...]:
    """
    Search companies by partial name match (case-insensitive).

    Args:
        query: Partial name to search for

    Returns:
        Tuple of matching companies
    """
    query_lower = query.lower()
    results = []
    for company in COMPANIES:
        if query_lower in company.name.lower():
            results.append(company)
        elif query_lower in company.github_org.lower():
            results.append(company)
        elif any(query_lower in alias.lower() for alias in company.aliases):
            results.append(company)
    return tuple(results)


def get_category_summary() -> dict[str, int]:
    """
    Get count of companies per category.

    Returns:
        Dict mapping category name to company count
    """
    summary = {}
    for category in CATEGORIES:
        summary[category] = len(get_companies_by_category(category))
    return summary
