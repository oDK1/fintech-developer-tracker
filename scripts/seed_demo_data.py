#!/usr/bin/env python3
"""
Demo Data Seeding Script for Fintech Developer Tracker.

Creates realistic sample data to demonstrate the system's value for
a demo with First Round Capital.

Usage:
    python scripts/seed_demo_data.py [--clear]

Options:
    --clear    Clear existing demo data before seeding
"""

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Add src to path for imports
src_path = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(src_path))

from fintech_tracker import database as db


# =============================================================================
# Demo Developer Profiles
# =============================================================================

DEMO_DEVELOPERS = [
    {
        # Developer 1 - "The Stripe Refugee"
        "username": "sarahchen_dev",
        "name": "Sarah Chen",
        "avatar_url": "https://avatars.githubusercontent.com/u/1234567",
        "current_bio": "Building something new in fintech | ex-Stripe",
        "previous_bio": "Senior Engineer @ Stripe | Payments infrastructure",
        "current_companies": [],
        "previous_companies": ["stripe"],
        "alerts": [
            {
                "type": "left_org",
                "details": {
                    "orgs_left": ["stripe"],
                    "previous_companies": ["stripe"],
                    "current_orgs": [],
                },
                "days_ago": 14,
            },
            {
                "type": "bio_changed",
                "details": {
                    "old_bio": "Senior Engineer @ Stripe | Payments infrastructure",
                    "new_bio": "Building something new in fintech | ex-Stripe",
                    "reason": "Removed company reference and bio now contains: building, ex-\\w+",
                    "relevance_score": 90,
                    "matched_patterns": ["building", "ex-\\w+"],
                },
                "days_ago": 12,
            },
        ],
        "watch_list": False,
        "description": "The Stripe Refugee - Classic pattern of someone about to start a company",
    },
    {
        # Developer 2 - "The Stealth Founder"
        "username": "marcus_payments",
        "name": "Marcus Johnson",
        "avatar_url": "https://avatars.githubusercontent.com/u/2345678",
        "current_bio": "Stealth mode | ex-Plaid | Building the future of open banking",
        "previous_bio": "Staff Engineer @ Plaid | Financial data infrastructure",
        "current_companies": [],
        "previous_companies": ["plaid"],
        "alerts": [
            {
                "type": "left_org",
                "details": {
                    "orgs_left": ["plaid"],
                    "previous_companies": ["plaid"],
                    "current_orgs": [],
                },
                "days_ago": 21,
            },
            {
                "type": "bio_changed",
                "details": {
                    "old_bio": "Staff Engineer @ Plaid | Financial data infrastructure",
                    "new_bio": "Stealth mode | ex-Plaid | Building the future of open banking",
                    "reason": "Removed company reference and bio now contains: stealth, building, ex-\\w+",
                    "relevance_score": 95,
                    "matched_patterns": ["stealth", "building", "ex-\\w+"],
                },
                "days_ago": 20,
            },
            {
                "type": "new_project",
                "details": {
                    "repo_count": 3,
                    "repos": [
                        {
                            "name": "openbank-core",
                            "description": "Open banking infrastructure toolkit",
                            "created_at": (datetime.now(timezone.utc) - timedelta(days=18)).isoformat(),
                            "language": "Rust",
                            "stars": 12,
                        },
                        {
                            "name": "finhub-api",
                            "description": "Universal financial API gateway",
                            "created_at": (datetime.now(timezone.utc) - timedelta(days=15)).isoformat(),
                            "language": "Go",
                            "stars": 8,
                        },
                        {
                            "name": "plaid-migration-tools",
                            "description": "Tools for migrating between financial data providers",
                            "created_at": (datetime.now(timezone.utc) - timedelta(days=10)).isoformat(),
                            "language": "Python",
                            "stars": 24,
                        },
                    ],
                    "activity_summary": "Created 3 new repos recently",
                },
                "days_ago": 10,
            },
        ],
        "watch_list": True,
        "watch_notes": "Strong signal - stealth mode + fintech repos. Likely raising seed round. Follow up in 2 weeks.",
        "description": "The Stealth Founder - Multiple signals align perfectly",
    },
    {
        # Developer 3 - "The Active Builder"
        "username": "priya_fintech",
        "name": "Priya Sharma",
        "avatar_url": "https://avatars.githubusercontent.com/u/3456789",
        "current_bio": "Building open banking infrastructure | Previously @coinbase",
        "previous_bio": "Engineering Lead @ Coinbase | Crypto trading systems",
        "current_companies": [],
        "previous_companies": ["coinbase"],
        "alerts": [
            {
                "type": "left_org",
                "details": {
                    "orgs_left": ["coinbase"],
                    "previous_companies": ["coinbase"],
                    "current_orgs": [],
                },
                "days_ago": 28,
            },
            {
                "type": "bio_changed",
                "details": {
                    "old_bio": "Engineering Lead @ Coinbase | Crypto trading systems",
                    "new_bio": "Building open banking infrastructure | Previously @coinbase",
                    "reason": "Removed company reference and bio now contains: building, previously",
                    "relevance_score": 85,
                    "matched_patterns": ["building", "previously"],
                },
                "days_ago": 25,
            },
            {
                "type": "new_project",
                "details": {
                    "repo_count": 5,
                    "repos": [
                        {
                            "name": "bankbridge",
                            "description": "Universal bank account connectivity",
                            "created_at": (datetime.now(timezone.utc) - timedelta(days=22)).isoformat(),
                            "language": "TypeScript",
                            "stars": 45,
                        },
                        {
                            "name": "txn-processor",
                            "description": "High-performance transaction processing engine",
                            "created_at": (datetime.now(timezone.utc) - timedelta(days=18)).isoformat(),
                            "language": "Rust",
                            "stars": 32,
                        },
                        {
                            "name": "kyc-flow",
                            "description": "Streamlined KYC/AML workflow orchestration",
                            "created_at": (datetime.now(timezone.utc) - timedelta(days=14)).isoformat(),
                            "language": "Python",
                            "stars": 28,
                        },
                        {
                            "name": "ledger-sync",
                            "description": "Real-time ledger synchronization for multi-bank setups",
                            "created_at": (datetime.now(timezone.utc) - timedelta(days=10)).isoformat(),
                            "language": "Go",
                            "stars": 15,
                        },
                        {
                            "name": "fintech-sdk",
                            "description": "SDK for building fintech applications",
                            "created_at": (datetime.now(timezone.utc) - timedelta(days=5)).isoformat(),
                            "language": "TypeScript",
                            "stars": 67,
                        },
                    ],
                    "activity_summary": "Created 5 new repos recently",
                },
                "days_ago": 5,
            },
        ],
        "watch_list": True,
        "watch_notes": "Very active builder. 5 repos in one month - clear infrastructure play. Bankbridge getting traction. Priority outreach.",
        "description": "The Active Builder - High activity signals serious company building",
    },
    {
        # Developer 4 - "The Quiet Departure"
        "username": "david_lending",
        "name": "David Park",
        "avatar_url": "https://avatars.githubusercontent.com/u/4567890",
        "current_bio": "Software Engineer",
        "previous_bio": "Software Engineer @ Affirm | Credit decisioning",
        "current_companies": [],
        "previous_companies": ["affirm"],
        "alerts": [
            {
                "type": "left_org",
                "details": {
                    "orgs_left": ["affirm"],
                    "previous_companies": ["affirm"],
                    "current_orgs": [],
                },
                "days_ago": 7,
            },
        ],
        "watch_list": False,
        "description": "The Quiet Departure - Early stage signal, just left, worth monitoring",
    },
    {
        # Developer 5 - "The Returning Founder"
        "username": "jessica_founder",
        "name": "Jessica Williams",
        "avatar_url": "https://avatars.githubusercontent.com/u/5678901",
        "current_bio": "Founder & CEO @ FinanceFlow | Reimagining business banking | ex-Robinhood",
        "previous_bio": "Principal Engineer @ Robinhood | Trading infrastructure",
        "current_companies": ["financeflow"],
        "previous_companies": ["robinhood"],
        "alerts": [
            {
                "type": "left_org",
                "details": {
                    "orgs_left": ["robinhood"],
                    "previous_companies": ["robinhood"],
                    "current_orgs": ["financeflow"],
                },
                "days_ago": 45,
            },
            {
                "type": "bio_changed",
                "details": {
                    "old_bio": "Principal Engineer @ Robinhood | Trading infrastructure",
                    "new_bio": "Founder & CEO @ FinanceFlow | Reimagining business banking | ex-Robinhood",
                    "reason": "Bio now contains: founder, ceo, ex-\\w+",
                    "relevance_score": 100,
                    "matched_patterns": ["founder", "ceo", "ex-\\w+"],
                },
                "days_ago": 42,
            },
            {
                "type": "new_project",
                "details": {
                    "repo_count": 4,
                    "repos": [
                        {
                            "name": "financeflow-core",
                            "description": "Core banking engine for FinanceFlow",
                            "created_at": (datetime.now(timezone.utc) - timedelta(days=40)).isoformat(),
                            "language": "Go",
                            "stars": 156,
                        },
                        {
                            "name": "ff-api",
                            "description": "FinanceFlow public API",
                            "created_at": (datetime.now(timezone.utc) - timedelta(days=35)).isoformat(),
                            "language": "TypeScript",
                            "stars": 89,
                        },
                        {
                            "name": "business-banking-sdk",
                            "description": "SDK for business banking integrations",
                            "created_at": (datetime.now(timezone.utc) - timedelta(days=28)).isoformat(),
                            "language": "Python",
                            "stars": 234,
                        },
                        {
                            "name": "financeflow-docs",
                            "description": "Documentation for FinanceFlow APIs",
                            "created_at": (datetime.now(timezone.utc) - timedelta(days=20)).isoformat(),
                            "language": "MDX",
                            "stars": 45,
                        },
                    ],
                    "activity_summary": "Created 4 new repos recently",
                },
                "days_ago": 20,
            },
        ],
        "watch_list": True,
        "watch_notes": "Already founded FinanceFlow. This is the 'imagine if we found her 45 days ago' example. SDK has strong traction.",
        "description": "The Returning Founder - Perfect hindsight example",
    },
]


# =============================================================================
# Additional Developers for Realism
# =============================================================================

ADDITIONAL_DEVELOPERS = [
    {
        "username": "alex_payments",
        "name": "Alex Rivera",
        "avatar_url": "https://avatars.githubusercontent.com/u/6789012",
        "bio": "Senior Engineer @ Square | Card-present payments",
        "companies": ["square"],
    },
    {
        "username": "nina_crypto",
        "name": "Nina Patel",
        "avatar_url": "https://avatars.githubusercontent.com/u/7890123",
        "bio": "Staff Engineer @ Coinbase | DeFi protocols",
        "companies": ["coinbase"],
    },
    {
        "username": "tom_banking",
        "name": "Tom Anderson",
        "avatar_url": "https://avatars.githubusercontent.com/u/8901234",
        "bio": "Engineering Manager @ Chime | Consumer banking",
        "companies": ["chime"],
    },
    {
        "username": "lisa_data",
        "name": "Lisa Chen",
        "avatar_url": "https://avatars.githubusercontent.com/u/9012345",
        "bio": "Principal Engineer @ Plaid | Data connectivity",
        "companies": ["plaid"],
    },
    {
        "username": "raj_lending",
        "name": "Raj Mehta",
        "avatar_url": "https://avatars.githubusercontent.com/u/1123456",
        "bio": "Tech Lead @ Klarna | BNPL systems",
        "companies": ["klarna"],
    },
]


# =============================================================================
# Seeding Functions
# =============================================================================

def clear_demo_data(db_path: str = None) -> None:
    """Clear all existing data from the database."""
    print("Clearing existing data...")

    with db.get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM alerts")
        cursor.execute("DELETE FROM watch_list")
        cursor.execute("DELETE FROM developer_snapshots")
        cursor.execute("DELETE FROM developers")
        print("  - Cleared all tables")


def create_demo_developer(dev_config: dict, db_path: str = None) -> None:
    """Create a demo developer with all associated data."""
    username = dev_config["username"]
    print(f"\nCreating developer: {username}")
    print(f"  Description: {dev_config['description']}")

    # Calculate timestamps
    now = datetime.now(timezone.utc)
    first_seen_days_ago = max(
        (a["days_ago"] for a in dev_config.get("alerts", [])),
        default=30
    ) + 7
    first_seen = (now - timedelta(days=first_seen_days_ago)).isoformat()

    # Create developer with current state
    db.create_developer(
        github_username=username,
        name=dev_config["name"],
        avatar_url=dev_config["avatar_url"],
        bio=dev_config["current_bio"],
        companies=dev_config["current_companies"],
        db_path=db_path,
    )
    print(f"  - Created developer record")

    # Create historical snapshot (the "before" state)
    snapshot_time = (now - timedelta(days=first_seen_days_ago)).isoformat()

    with db.get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO developer_snapshots (github_username, bio, companies, snapshot_at)
            VALUES (?, ?, ?, ?)
        """, (
            username,
            dev_config["previous_bio"],
            json.dumps(dev_config["previous_companies"]),
            snapshot_time,
        ))
    print(f"  - Created baseline snapshot")

    # Create alerts
    for alert_config in dev_config.get("alerts", []):
        alert_time = (now - timedelta(days=alert_config["days_ago"])).isoformat()

        with db.get_connection(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO alerts (developer_username, alert_type, details, detected_at, status)
                VALUES (?, ?, ?, ?, ?)
            """, (
                username,
                alert_config["type"],
                json.dumps(alert_config["details"]),
                alert_time,
                "new",
            ))
        print(f"  - Created alert: {alert_config['type']}")

    # Add to watch list if specified
    if dev_config.get("watch_list"):
        watch_time = (now - timedelta(days=dev_config.get("alerts", [{}])[0].get("days_ago", 1) - 1)).isoformat()

        with db.get_connection(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO watch_list (developer_username, added_at, notes)
                VALUES (?, ?, ?)
            """, (
                username,
                watch_time,
                dev_config.get("watch_notes", ""),
            ))
        print(f"  - Added to watch list")


def create_additional_developer(dev_config: dict, db_path: str = None) -> None:
    """Create an additional developer (currently employed, no alerts)."""
    username = dev_config["username"]

    now = datetime.now(timezone.utc)
    first_seen = (now - timedelta(days=60)).isoformat()

    db.create_developer(
        github_username=username,
        name=dev_config["name"],
        avatar_url=dev_config["avatar_url"],
        bio=dev_config["bio"],
        companies=dev_config["companies"],
        db_path=db_path,
    )

    # Create baseline snapshot
    with db.get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO developer_snapshots (github_username, bio, companies, snapshot_at)
            VALUES (?, ?, ?, ?)
        """, (
            username,
            dev_config["bio"],
            json.dumps(dev_config["companies"]),
            first_seen,
        ))


def print_summary(db_path: str = None) -> None:
    """Print a summary of the seeded data."""
    developers = db.list_developers(limit=100, db_path=db_path)
    alerts = db.list_alerts(limit=100, db_path=db_path)
    watch_list = db.list_watch_list(limit=100, db_path=db_path)

    print("\n" + "=" * 60)
    print("DEMO DATA SEEDING COMPLETE")
    print("=" * 60)
    print(f"\nTotal developers: {len(developers)}")
    print(f"Total alerts: {len(alerts)}")
    print(f"  - left_org: {sum(1 for a in alerts if a['alert_type'] == 'left_org')}")
    print(f"  - bio_changed: {sum(1 for a in alerts if a['alert_type'] == 'bio_changed')}")
    print(f"  - new_project: {sum(1 for a in alerts if a['alert_type'] == 'new_project')}")
    print(f"Watch list entries: {len(watch_list)}")

    print("\n" + "-" * 60)
    print("DEMO DEVELOPERS:")
    print("-" * 60)

    for dev_config in DEMO_DEVELOPERS:
        username = dev_config["username"]
        dev_alerts = [a for a in alerts if a["developer_username"] == username]
        on_watch = any(w["developer_username"] == username for w in watch_list)

        print(f"\n{dev_config['name']} (@{username})")
        print(f"  {dev_config['description']}")
        print(f"  Alerts: {len(dev_alerts)} | Watch List: {'Yes' if on_watch else 'No'}")

    print("\n" + "=" * 60)
    print("NEXT STEPS:")
    print("=" * 60)
    print("\n1. Run the dashboard:")
    print("   streamlit run src/fintech_tracker/dashboard.py")
    print("\n2. Navigate to 'Alerts Feed' to see all demo alerts")
    print("3. Check 'Watch List' to see tracked developers")
    print("4. Use 'Talent Pool' to browse all developers")
    print()


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Seed demo data for Fintech Developer Tracker"
    )
    parser.add_argument(
        "--clear",
        action="store_true",
        help="Clear existing data before seeding"
    )
    parser.add_argument(
        "--db-path",
        help="Custom database path"
    )
    args = parser.parse_args()

    print("=" * 60)
    print("FINTECH DEVELOPER TRACKER - DEMO DATA SEEDER")
    print("=" * 60)

    # Initialize database schema
    print("\nInitializing database schema...")
    db.init_schema(args.db_path)

    # Clear data if requested
    if args.clear:
        clear_demo_data(args.db_path)

    # Create demo developers
    print("\n" + "-" * 60)
    print("CREATING DEMO DEVELOPERS")
    print("-" * 60)

    for dev_config in DEMO_DEVELOPERS:
        try:
            create_demo_developer(dev_config, args.db_path)
        except sqlite3.IntegrityError:
            print(f"  Skipping {dev_config['username']} (already exists)")

    # Create additional developers for realism
    print("\n" + "-" * 60)
    print("CREATING ADDITIONAL DEVELOPERS")
    print("-" * 60)

    for dev_config in ADDITIONAL_DEVELOPERS:
        try:
            create_additional_developer(dev_config, args.db_path)
            print(f"  Created: {dev_config['username']}")
        except sqlite3.IntegrityError:
            print(f"  Skipping {dev_config['username']} (already exists)")

    # Print summary
    print_summary(args.db_path)


if __name__ == "__main__":
    main()
