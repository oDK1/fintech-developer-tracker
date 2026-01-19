"""
Streamlit Cloud entry point for Fintech Developer Tracker.
"""
import sys
from pathlib import Path

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent / "src"))

# Import and run the dashboard
from fintech_tracker.dashboard import *

# Initialize database and seed demo data if empty
import fintech_tracker.database as db

db.init_schema()

# Check if we need to seed demo data
developers = db.list_developers(limit=1)
if not developers:
    # Run seed script logic inline for cloud deployment
    import subprocess
    subprocess.run([sys.executable, "scripts/seed_demo_data.py"], cwd=Path(__file__).parent)
