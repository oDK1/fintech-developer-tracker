"""
Streamlit Dashboard for Fintech Developer Tracker.

Provides 4 views:
1. Alerts Feed - View and manage developer alerts
2. Watch List - Track developers you're actively monitoring
3. Talent Pool Browser - Browse all tracked developers
4. Company Directory - List all tracked companies by category

Run with: streamlit run src/fintech_tracker/dashboard.py
"""

import streamlit as st
from datetime import datetime, timedelta
from typing import Optional

try:
    from . import database as db
    from .companies import (
        COMPANIES,
        CATEGORIES,
        Company,
        get_companies_by_category,
    )
except ImportError:
    import fintech_tracker.database as db
    from fintech_tracker.companies import (
        COMPANIES,
        CATEGORIES,
        Company,
        get_companies_by_category,
    )

# =============================================================================
# Page Configuration (only when running directly)
# =============================================================================

# Flag to track if page was set up (for import safety)
_PAGE_CONFIGURED = False


def setup_page():
    """Set up page configuration and CSS. Safe to call multiple times."""
    global _PAGE_CONFIGURED
    if _PAGE_CONFIGURED:
        return
    _PAGE_CONFIGURED = True

    # Only call set_page_config if running directly
    # When imported, the importer handles page config
    try:
        st.set_page_config(
            page_title="Fintech Developer Tracker",
            page_icon="🎯",
            layout="wide",
            initial_sidebar_state="expanded",
        )
    except st.errors.StreamlitAPIException:
        # Page config already set (likely imported by app.py)
        pass

    # Apply custom CSS
    apply_custom_css()


def apply_custom_css():
    """Apply custom CSS styling."""
    st.markdown("""
<style>
    /* Alert type badges */
    .alert-badge-left_org {
        background-color: #ff4b4b;
        color: white;
        padding: 2px 8px;
        border-radius: 4px;
        font-size: 0.85em;
        font-weight: 500;
    }
    .alert-badge-bio_changed {
        background-color: #ffc107;
        color: #212529;
        padding: 2px 8px;
        border-radius: 4px;
        font-size: 0.85em;
        font-weight: 500;
    }
    .alert-badge-new_project {
        background-color: #28a745;
        color: white;
        padding: 2px 8px;
        border-radius: 4px;
        font-size: 0.85em;
        font-weight: 500;
    }

    /* Status badges */
    .status-badge-new {
        background-color: #007bff;
        color: white;
        padding: 2px 8px;
        border-radius: 4px;
        font-size: 0.85em;
    }
    .status-badge-reviewed {
        background-color: #6c757d;
        color: white;
        padding: 2px 8px;
        border-radius: 4px;
        font-size: 0.85em;
    }
    .status-badge-watching {
        background-color: #17a2b8;
        color: white;
        padding: 2px 8px;
        border-radius: 4px;
        font-size: 0.85em;
    }
    .status-badge-dismissed {
        background-color: #dee2e6;
        color: #495057;
        padding: 2px 8px;
        border-radius: 4px;
        font-size: 0.85em;
    }

    /* Developer card styling */
    .dev-card {
        border: 1px solid #e0e0e0;
        border-radius: 8px;
        padding: 16px;
        margin-bottom: 12px;
        background-color: #fafafa;
    }

    /* Summary metrics */
    .metric-card {
        background-color: #f8f9fa;
        border-radius: 8px;
        padding: 12px;
        text-align: center;
    }

    /* Category headers */
    .category-header {
        background-color: #e9ecef;
        padding: 8px 12px;
        border-radius: 4px;
        margin-bottom: 12px;
    }
</style>
""", unsafe_allow_html=True)


# =============================================================================
# Helper Functions
# =============================================================================

def init_database():
    """Initialize database schema if needed."""
    db.init_schema()


def format_datetime(dt_str: Optional[str]) -> str:
    """Format an ISO datetime string for display."""
    if not dt_str:
        return "Unknown"
    try:
        # Handle various ISO formats
        if dt_str.endswith("Z"):
            dt_str = dt_str[:-1] + "+00:00"
        dt = datetime.fromisoformat(dt_str)
        return dt.strftime("%Y-%m-%d %H:%M")
    except (ValueError, TypeError):
        return dt_str[:19] if len(dt_str) > 19 else dt_str


def format_relative_time(dt_str: Optional[str]) -> str:
    """Format datetime as relative time (e.g., '2 days ago')."""
    if not dt_str:
        return "Unknown"
    try:
        if dt_str.endswith("Z"):
            dt_str = dt_str[:-1] + "+00:00"
        dt = datetime.fromisoformat(dt_str)
        now = datetime.now(dt.tzinfo) if dt.tzinfo else datetime.now()
        delta = now - dt

        if delta.days > 365:
            years = delta.days // 365
            return f"{years} year{'s' if years > 1 else ''} ago"
        elif delta.days > 30:
            months = delta.days // 30
            return f"{months} month{'s' if months > 1 else ''} ago"
        elif delta.days > 0:
            return f"{delta.days} day{'s' if delta.days > 1 else ''} ago"
        elif delta.seconds > 3600:
            hours = delta.seconds // 3600
            return f"{hours} hour{'s' if hours > 1 else ''} ago"
        elif delta.seconds > 60:
            minutes = delta.seconds // 60
            return f"{minutes} minute{'s' if minutes > 1 else ''} ago"
        else:
            return "Just now"
    except (ValueError, TypeError):
        return "Unknown"


def get_alert_type_label(alert_type: str) -> str:
    """Get human-readable label for alert type."""
    labels = {
        "left_org": "Left Organization",
        "bio_changed": "Bio Changed",
        "new_project": "New Project",
    }
    return labels.get(alert_type, alert_type)


def render_alert_badge(alert_type: str) -> str:
    """Render HTML badge for alert type."""
    label = get_alert_type_label(alert_type)
    return f'<span class="alert-badge-{alert_type}">{label}</span>'


def render_status_badge(status: str) -> str:
    """Render HTML badge for status."""
    return f'<span class="status-badge-{status}">{status.title()}</span>'


def get_summary_stats() -> dict:
    """Get summary statistics for the dashboard header."""
    alerts = db.list_alerts(limit=1000)
    watch_list = db.list_watch_list(limit=1000)
    developers = db.list_developers(limit=1000)

    new_alerts = sum(1 for a in alerts if a.get("status") == "new")

    return {
        "total_alerts": len(alerts),
        "new_alerts": new_alerts,
        "watched_developers": len(watch_list),
        "total_developers": len(developers),
    }


# =============================================================================
# View: Alerts Feed
# =============================================================================

def render_alerts_feed():
    """Render the Alerts Feed view."""
    st.header("Alerts Feed")
    st.markdown("View and manage alerts for tracked developers")

    # Filters
    col1, col2, col3 = st.columns(3)

    with col1:
        alert_type_filter = st.selectbox(
            "Alert Type",
            ["All", "left_org", "bio_changed", "new_project"],
            format_func=lambda x: "All Types" if x == "All" else get_alert_type_label(x)
        )

    with col2:
        status_filter = st.selectbox(
            "Status",
            ["All", "new", "reviewed", "watching", "dismissed"],
            format_func=lambda x: "All Statuses" if x == "All" else x.title()
        )

    with col3:
        date_range = st.selectbox(
            "Date Range",
            ["All Time", "Last 7 Days", "Last 30 Days", "Last 90 Days"]
        )

    # Fetch alerts with filters
    type_arg = None if alert_type_filter == "All" else alert_type_filter
    status_arg = None if status_filter == "All" else status_filter

    alerts = db.list_alerts(
        alert_type=type_arg,
        status=status_arg,
        limit=500
    )

    # Filter by date range
    if date_range != "All Time":
        days_map = {"Last 7 Days": 7, "Last 30 Days": 30, "Last 90 Days": 90}
        days = days_map.get(date_range, 365)
        cutoff = datetime.now() - timedelta(days=days)

        filtered_alerts = []
        for alert in alerts:
            detected_at = alert.get("detected_at")
            if detected_at:
                try:
                    if detected_at.endswith("Z"):
                        detected_at = detected_at[:-1] + "+00:00"
                    dt = datetime.fromisoformat(detected_at)
                    if dt.replace(tzinfo=None) >= cutoff:
                        filtered_alerts.append(alert)
                except (ValueError, TypeError):
                    filtered_alerts.append(alert)
        alerts = filtered_alerts

    # Display alerts
    if not alerts:
        st.info("No alerts found matching your filters.")
        return

    st.markdown(f"**Showing {len(alerts)} alert(s)**")

    for alert in alerts:
        alert_id = alert.get("id")
        username = alert.get("developer_username", "Unknown")
        alert_type = alert.get("alert_type", "unknown")
        status = alert.get("status", "new")
        detected_at = alert.get("detected_at")
        details = alert.get("details") or {}

        # Create expandable card for each alert
        with st.expander(
            f"{get_alert_type_label(alert_type)} - @{username} ({format_relative_time(detected_at)})",
            expanded=(status == "new")
        ):
            # Header with badges
            col1, col2, col3 = st.columns([2, 1, 1])
            with col1:
                st.markdown(f"**Developer:** [@{username}](https://github.com/{username})")
            with col2:
                st.markdown(render_alert_badge(alert_type), unsafe_allow_html=True)
            with col3:
                st.markdown(render_status_badge(status), unsafe_allow_html=True)

            st.markdown(f"**Detected:** {format_datetime(detected_at)}")

            # Show details based on alert type
            st.markdown("---")
            if alert_type == "left_org":
                orgs_left = details.get("orgs_left", [])
                st.markdown(f"**Organizations Left:** {', '.join(orgs_left)}")
                prev_companies = details.get("previous_companies", [])
                if prev_companies:
                    st.markdown(f"**Previous Companies:** {', '.join(prev_companies)}")

            elif alert_type == "bio_changed":
                old_bio = details.get("old_bio") or "(empty)"
                new_bio = details.get("new_bio") or "(empty)"
                reason = details.get("reason", "")
                score = details.get("relevance_score", 0)

                st.markdown(f"**Reason:** {reason}")
                st.markdown(f"**Relevance Score:** {score}/100")

                col1, col2 = st.columns(2)
                with col1:
                    st.markdown("**Previous Bio:**")
                    st.text(old_bio[:200] + "..." if len(old_bio) > 200 else old_bio)
                with col2:
                    st.markdown("**New Bio:**")
                    st.text(new_bio[:200] + "..." if len(new_bio) > 200 else new_bio)

            elif alert_type == "new_project":
                repo_count = details.get("repo_count", 0)
                repos = details.get("repos", [])
                st.markdown(f"**New Repositories:** {repo_count}")
                for repo in repos[:5]:
                    st.markdown(f"- **{repo.get('name')}**: {repo.get('description', 'No description')}")

            # Action buttons
            st.markdown("---")
            col1, col2, col3, col4 = st.columns(4)

            with col1:
                if st.button("Mark Reviewed", key=f"review_{alert_id}"):
                    db.update_alert_status(alert_id, "reviewed")
                    st.rerun()

            with col2:
                if st.button("Add to Watch List", key=f"watch_{alert_id}"):
                    if not db.is_on_watch_list(username):
                        # Check if developer exists, if not create them
                        developer = db.get_developer(username)
                        if not developer:
                            db.create_developer(github_username=username)
                        db.add_to_watch_list(username, notes=f"Added from alert: {get_alert_type_label(alert_type)}")
                        st.success(f"Added @{username} to watch list")
                    else:
                        st.info(f"@{username} is already on watch list")
                    db.update_alert_status(alert_id, "watching")
                    st.rerun()

            with col3:
                if st.button("Dismiss", key=f"dismiss_{alert_id}"):
                    db.update_alert_status(alert_id, "dismissed")
                    st.rerun()

            with col4:
                st.link_button("View on GitHub", f"https://github.com/{username}")


# =============================================================================
# View: Watch List
# =============================================================================

def render_watch_list():
    """Render the Watch List view."""
    st.header("Watch List")
    st.markdown("Developers you're actively tracking")

    watch_list = db.list_watch_list(limit=500)

    if not watch_list:
        st.info("Your watch list is empty. Add developers from the Alerts Feed or Talent Pool.")
        return

    st.markdown(f"**Tracking {len(watch_list)} developer(s)**")

    for entry in watch_list:
        username = entry.get("developer_username")
        added_at = entry.get("added_at")
        notes = entry.get("notes") or ""

        # Get developer details
        developer = db.get_developer(username)
        name = developer.get("name") if developer else None
        avatar_url = developer.get("avatar_url") if developer else None
        companies = developer.get("companies") if developer else []
        bio = developer.get("bio") if developer else None

        with st.container():
            col1, col2, col3 = st.columns([1, 4, 2])

            with col1:
                if avatar_url:
                    st.image(avatar_url, width=60)
                else:
                    st.markdown("**[No Avatar]**")

            with col2:
                display_name = name or username
                st.markdown(f"### [@{username}](https://github.com/{username})")
                if name and name != username:
                    st.markdown(f"**{name}**")
                if companies:
                    st.markdown(f"**Companies:** {', '.join(companies)}")
                st.markdown(f"*Added: {format_relative_time(added_at)}*")

            with col3:
                if st.button("Remove", key=f"remove_{username}"):
                    db.remove_from_watch_list(username)
                    st.rerun()

                st.link_button("View on GitHub", f"https://github.com/{username}")

            # Notes section
            with st.expander("Notes", expanded=bool(notes)):
                new_notes = st.text_area(
                    "Notes",
                    value=notes,
                    key=f"notes_{username}",
                    label_visibility="collapsed"
                )
                if st.button("Save Notes", key=f"save_notes_{username}"):
                    db.update_watch_list_notes(username, new_notes)
                    st.success("Notes saved")

            st.markdown("---")


# =============================================================================
# View: Talent Pool Browser
# =============================================================================

def render_talent_pool():
    """Render the Talent Pool Browser view."""
    st.header("Talent Pool Browser")
    st.markdown("Browse all tracked developers")

    # Filters
    col1, col2, col3 = st.columns(3)

    with col1:
        search_query = st.text_input("Search by name or username", "")

    with col2:
        # Get unique companies from database
        all_devs = db.list_developers(limit=1000)
        all_companies = set()
        for dev in all_devs:
            companies = dev.get("companies") or []
            all_companies.update(companies)
        company_options = ["All Companies"] + sorted(all_companies)
        company_filter = st.selectbox("Filter by Company", company_options)

    with col3:
        filter_options = st.multiselect(
            "Additional Filters",
            ["Has Active Alerts", "On Watch List", "Recently Seen"],
            default=[]
        )

    # Fetch developers
    if company_filter != "All Companies":
        developers = db.list_developers(company=company_filter, limit=500)
    else:
        developers = db.list_developers(limit=500)

    # Apply search filter
    if search_query:
        query_lower = search_query.lower()
        developers = [
            d for d in developers
            if query_lower in d.get("github_username", "").lower()
            or query_lower in (d.get("name") or "").lower()
        ]

    # Apply additional filters
    if "Has Active Alerts" in filter_options:
        all_alerts = db.list_alerts(status="new", limit=1000)
        usernames_with_alerts = {a.get("developer_username") for a in all_alerts}
        developers = [d for d in developers if d.get("github_username") in usernames_with_alerts]

    if "On Watch List" in filter_options:
        watch_list = db.list_watch_list(limit=1000)
        watched_usernames = {w.get("developer_username") for w in watch_list}
        developers = [d for d in developers if d.get("github_username") in watched_usernames]

    if "Recently Seen" in filter_options:
        cutoff = datetime.now() - timedelta(days=7)
        filtered = []
        for dev in developers:
            last_checked = dev.get("last_checked_at")
            if last_checked:
                try:
                    if last_checked.endswith("Z"):
                        last_checked = last_checked[:-1] + "+00:00"
                    dt = datetime.fromisoformat(last_checked)
                    if dt.replace(tzinfo=None) >= cutoff:
                        filtered.append(dev)
                except (ValueError, TypeError):
                    pass
        developers = filtered

    if not developers:
        st.info("No developers found matching your filters.")
        return

    st.markdown(f"**Showing {len(developers)} developer(s)**")

    # Get watch list for quick lookup
    watch_list = db.list_watch_list(limit=1000)
    watched_usernames = {w.get("developer_username") for w in watch_list}

    # Display developers in a grid
    for i in range(0, len(developers), 2):
        cols = st.columns(2)
        for j, col in enumerate(cols):
            if i + j >= len(developers):
                break

            dev = developers[i + j]
            username = dev.get("github_username", "unknown")
            name = dev.get("name")
            avatar_url = dev.get("avatar_url")
            bio = dev.get("bio") or ""
            companies = dev.get("companies") or []

            with col:
                with st.container():
                    inner_col1, inner_col2 = st.columns([1, 3])

                    with inner_col1:
                        if avatar_url:
                            st.image(avatar_url, width=70)
                        else:
                            st.markdown("**[No Avatar]**")

                    with inner_col2:
                        st.markdown(f"**[@{username}](https://github.com/{username})**")
                        if name and name != username:
                            st.markdown(f"{name}")
                        if companies:
                            st.markdown(f"*{', '.join(companies[:3])}*")

                    # Bio snippet
                    if bio:
                        bio_snippet = bio[:100] + "..." if len(bio) > 100 else bio
                        st.markdown(f"> {bio_snippet}")

                    # Action buttons
                    btn_col1, btn_col2 = st.columns(2)
                    with btn_col1:
                        if username in watched_usernames:
                            st.markdown("*On Watch List*")
                        else:
                            if st.button("Add to Watch List", key=f"add_watch_{username}"):
                                db.add_to_watch_list(username, notes="Added from Talent Pool")
                                st.success(f"Added @{username}")
                                st.rerun()

                    with btn_col2:
                        st.link_button("GitHub", f"https://github.com/{username}")

                    st.markdown("---")


# =============================================================================
# View: Company Directory
# =============================================================================

def render_company_directory():
    """Render the Company Directory view."""
    st.header("Company Directory")
    st.markdown("All tracked fintech companies by category")

    # Get all developers to calculate stats
    all_developers = db.list_developers(limit=10000)
    all_alerts = db.list_alerts(status="new", limit=10000)

    # Build company stats
    company_dev_counts = {}
    for dev in all_developers:
        companies = dev.get("companies") or []
        for company in companies:
            company_lower = company.lower()
            company_dev_counts[company_lower] = company_dev_counts.get(company_lower, 0) + 1

    # Count alerts per company (based on developers)
    dev_to_companies = {}
    for dev in all_developers:
        username = dev.get("github_username")
        companies = dev.get("companies") or []
        dev_to_companies[username] = [c.lower() for c in companies]

    company_alert_counts = {}
    for alert in all_alerts:
        username = alert.get("developer_username")
        companies = dev_to_companies.get(username, [])
        for company in companies:
            company_alert_counts[company] = company_alert_counts.get(company, 0) + 1

    # Display by category
    for category in CATEGORIES:
        companies_in_category = get_companies_by_category(category)

        with st.expander(f"{category} ({len(companies_in_category)} companies)", expanded=True):
            # Create table data
            for company in companies_in_category:
                col1, col2, col3, col4 = st.columns([3, 2, 2, 2])

                github_org = company.github_org.lower()
                dev_count = company_dev_counts.get(github_org, 0)
                alert_count = company_alert_counts.get(github_org, 0)

                with col1:
                    st.markdown(f"**{company.name}**")
                    if company.aliases:
                        st.markdown(f"*Also: {', '.join(company.aliases)}*")

                with col2:
                    st.metric("Developers", dev_count)

                with col3:
                    st.metric("Active Alerts", alert_count)

                with col4:
                    st.link_button(
                        "GitHub Org",
                        f"https://github.com/{company.github_org}",
                        use_container_width=True
                    )

                st.markdown("---")


# =============================================================================
# Sidebar Navigation
# =============================================================================

def render_sidebar():
    """Render the sidebar with navigation and summary stats."""
    with st.sidebar:
        st.title("Fintech Tracker")

        # Summary stats
        stats = get_summary_stats()

        st.markdown("### Summary")
        col1, col2 = st.columns(2)
        with col1:
            st.metric("New Alerts", stats["new_alerts"])
            st.metric("Watched", stats["watched_developers"])
        with col2:
            st.metric("Total Alerts", stats["total_alerts"])
            st.metric("Developers", stats["total_developers"])

        st.markdown("---")

        # Navigation
        st.markdown("### Navigation")
        page = st.radio(
            "Select View",
            ["Alerts Feed", "Watch List", "Talent Pool", "Company Directory"],
            label_visibility="collapsed"
        )

        st.markdown("---")

        # Quick actions
        st.markdown("### Quick Actions")
        if st.button("Refresh Data", use_container_width=True):
            st.rerun()

        st.markdown("---")
        st.markdown("*Fintech Developer Tracker v0.1.0*")

        return page


# =============================================================================
# Main Application
# =============================================================================

def main():
    """Main entry point for the Streamlit dashboard."""
    # Set up page configuration and CSS
    setup_page()

    # Initialize database
    init_database()

    # Render sidebar and get selected page
    page = render_sidebar()

    # Render the selected view
    if page == "Alerts Feed":
        render_alerts_feed()
    elif page == "Watch List":
        render_watch_list()
    elif page == "Talent Pool":
        render_talent_pool()
    elif page == "Company Directory":
        render_company_directory()


if __name__ == "__main__":
    main()
