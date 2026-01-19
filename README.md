# Fintech Developer Tracker

A tool for tracking developers at fintech companies who show signals of starting new ventures. Designed for VC firms to identify potential founders early.

## What It Does

The Fintech Developer Tracker monitors GitHub profiles of engineers at top fintech companies and alerts you when they show signals of building something new:

### Signal Types

| Signal | What It Means | Example |
|--------|---------------|---------|
| **Left Organization** | Developer left a company's GitHub org | Sarah left Stripe's GitHub org |
| **Bio Changed** | Profile bio updated with startup keywords | Bio now says "Building something new" |
| **New Project** | Burst of new repository creation | Created 5 fintech repos this month |

### Why This Matters

The best time to meet a founder is before they're a founder. This tool catches the "imagine if" moments:

- *"Imagine if we'd found the Stripe payments team lead when she first changed her bio to 'building something new in fintech'"*
- *"Imagine if we'd noticed when the Plaid staff engineer created 3 new banking infrastructure repos"*

## Features

- **Alerts Feed** - View and triage all detected signals
- **Watch List** - Track developers you're actively monitoring with notes
- **Talent Pool** - Browse all tracked developers with filters
- **Company Directory** - See all 50+ tracked fintech companies by category

## Tracked Companies

The system tracks 50+ fintech companies across 7 categories:

- **Payments & Money Movement**: Stripe, Square, Adyen, Brex, Ramp, Wise, etc.
- **Neobanks & Consumer Banking**: Chime, Nubank, Revolut, Mercury, Monzo, etc.
- **Lending & BNPL**: Affirm, Klarna, Upstart, etc.
- **Wealth & Investing**: Robinhood, Wealthfront, Betterment, Carta, etc.
- **Crypto & Web3**: Coinbase, Fireblocks, Phantom, etc.
- **Insurance**: Lemonade, Root, Coalition, etc.
- **Infrastructure & B2B**: Plaid, Unit, Alloy, Persona, etc.

## Installation

### Prerequisites

- Python 3.9 or higher
- pip

### Setup

1. Clone the repository:
   ```bash
   git clone <repository-url>
   cd "Company Finder"
   ```

2. Create and activate a virtual environment:
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   ```

3. Install dependencies:
   ```bash
   pip install -e .
   ```

4. (Optional) Set up GitHub API token for higher rate limits:
   ```bash
   export GITHUB_TOKEN=your_github_personal_access_token
   ```

## Quick Start

### 1. Seed Demo Data

For demonstration purposes, populate the database with realistic sample data:

```bash
python scripts/seed_demo_data.py
```

To clear existing data and start fresh:

```bash
python scripts/seed_demo_data.py --clear
```

### 2. Launch the Dashboard

```bash
streamlit run src/fintech_tracker/dashboard.py
```

The dashboard will open in your browser at `http://localhost:8501`.

## CLI Commands

### Sync Developers from Companies

Fetch developers from tracked company GitHub organizations:

```bash
python -m fintech_tracker sync --company stripe --limit 50
```

Sync multiple companies:

```bash
python -m fintech_tracker sync --all-companies --limit 20
```

### Run Signal Detection

Check all developers for changes:

```bash
python -m fintech_tracker detect --all
```

Check a specific developer:

```bash
python -m fintech_tracker detect --user octocat
```

Preview what would be checked (dry run):

```bash
python -m fintech_tracker detect --all --dry-run
```

### Generate Daily Digest

Create a summary of recent alerts:

```bash
python -m fintech_tracker digest
```

Get digest as JSON:

```bash
python -m fintech_tracker digest --format json
```

## Dashboard Views

### Alerts Feed

![Alerts Feed](docs/screenshots/alerts-feed.png)

View and manage all detected signals:
- Filter by alert type (left_org, bio_changed, new_project)
- Filter by status (new, reviewed, watching, dismissed)
- Filter by date range
- One-click actions: Review, Add to Watch List, Dismiss

### Watch List

![Watch List](docs/screenshots/watch-list.png)

Track developers you're actively monitoring:
- Add custom notes
- See developer's current status
- Quick access to GitHub profiles

### Talent Pool

![Talent Pool](docs/screenshots/talent-pool.png)

Browse all tracked developers:
- Search by name or username
- Filter by company
- Filter by alert status or watch list membership

### Company Directory

![Company Directory](docs/screenshots/company-directory.png)

See all tracked companies organized by category:
- View developer count per company
- See active alert count
- Quick links to GitHub organizations

## Architecture

```
src/fintech_tracker/
    __init__.py          # Package initialization
    companies.py         # Company definitions and lookup
    database.py          # SQLite database operations
    github_fetcher.py    # GitHub API client
    detector.py          # Signal detection engine
    sync.py              # Developer sync from companies
    digest.py            # Daily digest generation
    dashboard.py         # Streamlit web interface
```

## Database Schema

The system uses SQLite with four main tables:

- **developers** - GitHub profiles and current state
- **developer_snapshots** - Historical snapshots for change detection
- **alerts** - Detected signals with details
- **watch_list** - Developers being actively tracked

## Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `GITHUB_TOKEN` | GitHub Personal Access Token | None (60 req/hr) |
| `FINTECH_TRACKER_DB` | Custom database path | `fintech_tracker.db` |

## Development

### Running Tests

```bash
pytest
```

### Project Structure

```
Company Finder/
    src/fintech_tracker/    # Main package
    scripts/                # Utility scripts
    tests/                  # Test suite
    docs/                   # Documentation
    pyproject.toml          # Package configuration
    README.md               # This file
```

## Demo

For a demo walkthrough, see [docs/DEMO_NOTES.md](docs/DEMO_NOTES.md).

## License

MIT License

## Support

For questions or issues, please open a GitHub issue.
