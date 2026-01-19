"""
Streamlit Cloud entry point for Fintech Developer Tracker.
"""
import sys
import os
from pathlib import Path

# Get the app directory
APP_DIR = Path(__file__).parent

# Add src to path for imports BEFORE any other imports
sys.path.insert(0, str(APP_DIR / "src"))

# Set database path to the committed database file BEFORE importing modules
DB_PATH = APP_DIR / "fintech_tracker.db"
os.environ["FINTECH_TRACKER_DB"] = str(DB_PATH)

# Now import streamlit for error display
import streamlit as st

# Debug info for troubleshooting
st.set_page_config(
    page_title="Fintech Developer Tracker",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Verify database exists
if not DB_PATH.exists():
    st.error(f"Database file not found at: {DB_PATH}")
    st.info(f"Current directory: {APP_DIR}")
    st.info(f"Files in directory: {list(APP_DIR.glob('*'))}")
    st.stop()

# Check database is readable and has data
try:
    import sqlite3
    conn = sqlite3.connect(str(DB_PATH))
    cursor = conn.execute("SELECT COUNT(*) FROM developers")
    dev_count = cursor.fetchone()[0]
    conn.close()

    if dev_count == 0:
        st.warning("Database exists but has no developers. This may indicate an issue.")
except Exception as e:
    st.error(f"Database error: {e}")
    st.stop()

# Import the database module and set the path explicitly
try:
    from fintech_tracker import database as db
    db.set_db_path(str(DB_PATH))
except Exception as e:
    st.error(f"Error importing database module: {e}")
    st.stop()

# Import remaining modules
try:
    from fintech_tracker.companies import (
        COMPANIES,
        CATEGORIES,
        Company,
        get_companies_by_category,
    )
except Exception as e:
    st.error(f"Error importing companies module: {e}")
    st.stop()

# Import and run the dashboard views
try:
    from fintech_tracker.dashboard import (
        render_alerts_feed,
        render_watch_list,
        render_talent_pool,
        render_company_directory,
        apply_custom_css,
    )
    # Apply CSS styling
    apply_custom_css()
except Exception as e:
    st.error(f"Error importing dashboard module: {e}")
    import traceback
    st.code(traceback.format_exc())
    st.stop()

# =============================================================================
# Main Dashboard
# =============================================================================

# Sidebar navigation
st.sidebar.title("🎯 Fintech Tracker")
st.sidebar.markdown("---")

# Get stats for sidebar
try:
    total_devs = db.count_developers()
    total_alerts = db.count_alerts()
    new_alerts = db.count_alerts(status="new")
    watch_count = db.count_watch_list()
except Exception as e:
    st.sidebar.error(f"Error loading stats: {e}")
    total_devs = total_alerts = new_alerts = watch_count = 0

st.sidebar.metric("Tracked Developers", total_devs)
st.sidebar.metric("Total Alerts", total_alerts)
st.sidebar.metric("New Alerts", new_alerts)
st.sidebar.metric("Watching", watch_count)

st.sidebar.markdown("---")

# Navigation
page = st.sidebar.radio(
    "Navigate",
    ["🔔 Alerts Feed", "👁️ Watch List", "👥 Talent Pool", "🏢 Companies"],
)

st.sidebar.markdown("---")
st.sidebar.caption("Built for First Round Capital")

# Render selected page
try:
    if page == "🔔 Alerts Feed":
        render_alerts_feed()
    elif page == "👁️ Watch List":
        render_watch_list()
    elif page == "👥 Talent Pool":
        render_talent_pool()
    elif page == "🏢 Companies":
        render_company_directory()
except Exception as e:
    st.error(f"Error rendering page: {e}")
    import traceback
    st.code(traceback.format_exc())
