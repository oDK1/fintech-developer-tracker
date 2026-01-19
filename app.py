"""
Streamlit Cloud entry point for Fintech Developer Tracker.
"""
import sys
import os
from pathlib import Path

# Get the app directory
APP_DIR = Path(__file__).parent

# Add src to path for imports
sys.path.insert(0, str(APP_DIR / "src"))

# Set database path to the committed database file
DB_PATH = str(APP_DIR / "fintech_tracker.db")
os.environ["FINTECH_TRACKER_DB"] = DB_PATH

# Import and run the dashboard
from fintech_tracker.dashboard import *
