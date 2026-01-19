"""
Weekly Digest Email System for Fintech Developer Tracker.

Generates and sends weekly email digests summarizing developer activity signals.

Email Content:
- Headline stats (new alerts, interesting developers, watch list count)
- Top 3-5 alerts with context
- Watch list activity summary
- Link to dashboard

Usage:
  python -m fintech_tracker.digest --preview    # Preview digest
  python -m fintech_tracker.digest --send       # Send digest
  python -m fintech_tracker.digest --to email   # Override recipient

Environment Variables:
  RESEND_API_KEY          - API key for Resend email service
  DIGEST_RECIPIENT_EMAIL  - Default recipient email address
  DIGEST_FROM_EMAIL       - Sender email address (default: noreply@fintech-tracker.local)
  DASHBOARD_URL           - URL to the dashboard (default: http://localhost:8501)

SMTP Alternative (if RESEND_API_KEY not set):
  SMTP_HOST               - SMTP server hostname
  SMTP_PORT               - SMTP server port (default: 587)
  SMTP_USERNAME           - SMTP username
  SMTP_PASSWORD           - SMTP password
  SMTP_USE_TLS            - Use TLS (default: true)
"""

import argparse
import logging
import os
import smtplib
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

from . import database as db

logger = logging.getLogger(__name__)

# =============================================================================
# Configuration
# =============================================================================

DEFAULT_FROM_EMAIL = "noreply@fintech-tracker.local"
DEFAULT_DASHBOARD_URL = "http://localhost:8501"
DIGEST_PERIOD_DAYS = 7
MAX_TOP_ALERTS = 5


@dataclass
class DigestConfig:
    """Configuration for digest generation and sending."""

    recipient_email: Optional[str] = None
    from_email: str = DEFAULT_FROM_EMAIL
    dashboard_url: str = DEFAULT_DASHBOARD_URL
    resend_api_key: Optional[str] = None
    smtp_host: Optional[str] = None
    smtp_port: int = 587
    smtp_username: Optional[str] = None
    smtp_password: Optional[str] = None
    smtp_use_tls: bool = True

    @classmethod
    def from_environment(cls) -> "DigestConfig":
        """Create configuration from environment variables."""
        return cls(
            recipient_email=os.environ.get("DIGEST_RECIPIENT_EMAIL"),
            from_email=os.environ.get("DIGEST_FROM_EMAIL", DEFAULT_FROM_EMAIL),
            dashboard_url=os.environ.get("DASHBOARD_URL", DEFAULT_DASHBOARD_URL),
            resend_api_key=os.environ.get("RESEND_API_KEY"),
            smtp_host=os.environ.get("SMTP_HOST"),
            smtp_port=int(os.environ.get("SMTP_PORT", "587")),
            smtp_username=os.environ.get("SMTP_USERNAME"),
            smtp_password=os.environ.get("SMTP_PASSWORD"),
            smtp_use_tls=os.environ.get("SMTP_USE_TLS", "true").lower() == "true",
        )

    def can_send_email(self) -> bool:
        """Check if email sending is configured."""
        if self.resend_api_key:
            return True
        if self.smtp_host and self.smtp_username and self.smtp_password:
            return True
        return False


# =============================================================================
# Data Gathering
# =============================================================================

@dataclass
class DigestData:
    """Data collected for the weekly digest."""

    # Stats
    total_alerts_this_week: int = 0
    developers_with_signals: int = 0
    watch_list_count: int = 0

    # Top alerts with developer info
    top_alerts: list = field(default_factory=list)

    # Watch list activity
    watch_list_alerts: list = field(default_factory=list)
    new_watch_list_entries: list = field(default_factory=list)

    # Metadata
    period_start: Optional[datetime] = None
    period_end: Optional[datetime] = None
    generated_at: Optional[datetime] = None


def get_alerts_since(
    since: datetime,
    db_path: Optional[str] = None
) -> list[dict]:
    """
    Get all alerts since a given date.

    Args:
        since: Start datetime for the period
        db_path: Optional database path

    Returns:
        List of alerts within the period
    """
    all_alerts = db.list_alerts(limit=1000, db_path=db_path)

    filtered = []
    for alert in all_alerts:
        detected_at = alert.get("detected_at")
        if not detected_at:
            continue

        try:
            if detected_at.endswith("Z"):
                detected_at = detected_at[:-1] + "+00:00"
            dt = datetime.fromisoformat(detected_at)

            # Make comparison timezone-aware
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            since_aware = since if since.tzinfo else since.replace(tzinfo=timezone.utc)

            if dt >= since_aware:
                filtered.append(alert)
        except (ValueError, TypeError):
            continue

    return filtered


def get_watch_list_activity(
    since: datetime,
    db_path: Optional[str] = None
) -> tuple[list[dict], list[dict]]:
    """
    Get watch list activity for the period.

    Returns:
        Tuple of (alerts for watched developers, new watch list entries)
    """
    watch_list = db.list_watch_list(limit=1000, db_path=db_path)
    watched_usernames = {w.get("developer_username") for w in watch_list}

    # Get alerts for watched developers
    alerts = get_alerts_since(since, db_path=db_path)
    watch_alerts = [
        a for a in alerts
        if a.get("developer_username") in watched_usernames
    ]

    # Get new watch list entries
    new_entries = []
    for entry in watch_list:
        added_at = entry.get("added_at")
        if not added_at:
            continue

        try:
            if added_at.endswith("Z"):
                added_at = added_at[:-1] + "+00:00"
            dt = datetime.fromisoformat(added_at)

            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            since_aware = since if since.tzinfo else since.replace(tzinfo=timezone.utc)

            if dt >= since_aware:
                new_entries.append(entry)
        except (ValueError, TypeError):
            continue

    return watch_alerts, new_entries


def enrich_alert_with_developer(
    alert: dict,
    db_path: Optional[str] = None
) -> dict:
    """
    Enrich an alert with developer information.

    Returns:
        Alert dict with added developer info
    """
    enriched = dict(alert)
    username = alert.get("developer_username")

    if username:
        developer = db.get_developer(username, db_path=db_path)
        if developer:
            enriched["developer_name"] = developer.get("name") or username
            enriched["developer_avatar"] = developer.get("avatar_url")
            enriched["developer_bio"] = developer.get("bio")
            enriched["developer_companies"] = developer.get("companies") or []
        else:
            enriched["developer_name"] = username
            enriched["developer_avatar"] = None
            enriched["developer_bio"] = None
            enriched["developer_companies"] = []

        enriched["github_url"] = f"https://github.com/{username}"

    return enriched


def score_alert_importance(alert: dict) -> int:
    """
    Score an alert's importance for ranking in digest.

    Higher score = more important.
    """
    score = 0
    alert_type = alert.get("alert_type", "")
    details = alert.get("details") or {}

    # Alert type scoring
    if alert_type == "left_org":
        score += 100
    elif alert_type == "bio_changed":
        score += 70
        # Add relevance score if available
        relevance = details.get("relevance_score", 0)
        score += relevance
    elif alert_type == "new_project":
        score += 50
        # Bonus for more repos
        repo_count = details.get("repo_count", 0)
        score += repo_count * 5

    # Status scoring
    status = alert.get("status", "new")
    if status == "new":
        score += 20
    elif status == "watching":
        score += 30  # On watch list = important

    return score


def gather_digest_data(
    period_days: int = DIGEST_PERIOD_DAYS,
    db_path: Optional[str] = None
) -> DigestData:
    """
    Gather all data needed for the weekly digest.

    Args:
        period_days: Number of days to look back
        db_path: Optional database path

    Returns:
        DigestData with all collected information
    """
    now = datetime.now(timezone.utc)
    period_start = now - timedelta(days=period_days)

    data = DigestData(
        period_start=period_start,
        period_end=now,
        generated_at=now,
    )

    # Get alerts from this period
    alerts = get_alerts_since(period_start, db_path=db_path)
    data.total_alerts_this_week = len(alerts)

    # Count unique developers with signals
    developers_with_alerts = {a.get("developer_username") for a in alerts}
    data.developers_with_signals = len(developers_with_alerts)

    # Get watch list count
    watch_list = db.list_watch_list(limit=1000, db_path=db_path)
    data.watch_list_count = len(watch_list)

    # Get top alerts (enriched with developer info)
    if alerts:
        # Score and sort alerts
        scored_alerts = [(alert, score_alert_importance(alert)) for alert in alerts]
        scored_alerts.sort(key=lambda x: x[1], reverse=True)

        # Take top N and enrich
        top_n = min(MAX_TOP_ALERTS, len(scored_alerts))
        data.top_alerts = [
            enrich_alert_with_developer(alert, db_path=db_path)
            for alert, score in scored_alerts[:top_n]
        ]

    # Get watch list activity
    watch_alerts, new_entries = get_watch_list_activity(period_start, db_path=db_path)
    data.watch_list_alerts = [
        enrich_alert_with_developer(a, db_path=db_path)
        for a in watch_alerts
    ]
    data.new_watch_list_entries = new_entries

    return data


# =============================================================================
# HTML Email Template
# =============================================================================

def get_alert_type_display(alert_type: str) -> tuple[str, str]:
    """Get display name and color for alert type."""
    types = {
        "left_org": ("Left Organization", "#dc3545"),
        "bio_changed": ("Bio Changed", "#ffc107"),
        "new_project": ("New Project", "#28a745"),
    }
    return types.get(alert_type, (alert_type, "#6c757d"))


def format_alert_context(alert: dict) -> str:
    """Format the context/details of an alert for display."""
    alert_type = alert.get("alert_type", "")
    details = alert.get("details") or {}

    if alert_type == "left_org":
        orgs_left = details.get("orgs_left", [])
        return f"Left: {', '.join(orgs_left)}" if orgs_left else "Left organization"

    elif alert_type == "bio_changed":
        reason = details.get("reason", "Bio updated")
        score = details.get("relevance_score", 0)
        return f"{reason} (relevance: {score}/100)"

    elif alert_type == "new_project":
        repo_count = details.get("repo_count", 0)
        repos = details.get("repos", [])
        if repos:
            repo_names = [r.get("name", "repo") for r in repos[:3]]
            return f"{repo_count} new repos: {', '.join(repo_names)}"
        return f"{repo_count} new repositories"

    return "Activity detected"


def generate_digest_html(
    db_path: Optional[str] = None,
    config: Optional[DigestConfig] = None
) -> str:
    """
    Generate HTML content for the weekly digest email.

    Args:
        db_path: Optional database path
        config: Optional configuration (uses environment if not provided)

    Returns:
        HTML string for the email body
    """
    if config is None:
        config = DigestConfig.from_environment()

    data = gather_digest_data(db_path=db_path)

    # Format dates
    period_start_str = data.period_start.strftime("%b %d") if data.period_start else "?"
    period_end_str = data.period_end.strftime("%b %d, %Y") if data.period_end else "?"

    html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Fintech Developer Tracker - Weekly Digest</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
            line-height: 1.6;
            color: #333;
            max-width: 600px;
            margin: 0 auto;
            padding: 20px;
            background-color: #f8f9fa;
        }}
        .container {{
            background-color: #ffffff;
            border-radius: 8px;
            padding: 30px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }}
        .header {{
            text-align: center;
            margin-bottom: 30px;
            padding-bottom: 20px;
            border-bottom: 2px solid #e9ecef;
        }}
        .header h1 {{
            color: #212529;
            margin: 0 0 10px 0;
            font-size: 24px;
        }}
        .header .period {{
            color: #6c757d;
            font-size: 14px;
        }}
        .stats {{
            display: flex;
            justify-content: space-around;
            margin-bottom: 30px;
            padding: 20px;
            background-color: #f8f9fa;
            border-radius: 8px;
        }}
        .stat {{
            text-align: center;
        }}
        .stat-value {{
            font-size: 28px;
            font-weight: bold;
            color: #007bff;
        }}
        .stat-label {{
            font-size: 12px;
            color: #6c757d;
            text-transform: uppercase;
        }}
        .section {{
            margin-bottom: 30px;
        }}
        .section h2 {{
            color: #212529;
            font-size: 18px;
            margin-bottom: 15px;
            padding-bottom: 10px;
            border-bottom: 1px solid #e9ecef;
        }}
        .alert-card {{
            background-color: #f8f9fa;
            border-radius: 6px;
            padding: 15px;
            margin-bottom: 12px;
            border-left: 4px solid #007bff;
        }}
        .alert-header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 8px;
        }}
        .developer-name {{
            font-weight: 600;
            color: #212529;
        }}
        .developer-name a {{
            color: #007bff;
            text-decoration: none;
        }}
        .developer-name a:hover {{
            text-decoration: underline;
        }}
        .alert-type {{
            font-size: 12px;
            padding: 2px 8px;
            border-radius: 4px;
            color: #fff;
        }}
        .alert-context {{
            font-size: 14px;
            color: #495057;
            margin-top: 8px;
        }}
        .watch-list-item {{
            padding: 10px;
            background-color: #e7f3ff;
            border-radius: 4px;
            margin-bottom: 8px;
        }}
        .cta-button {{
            display: inline-block;
            padding: 12px 24px;
            background-color: #007bff;
            color: #ffffff;
            text-decoration: none;
            border-radius: 6px;
            font-weight: 600;
            margin-top: 20px;
        }}
        .cta-button:hover {{
            background-color: #0056b3;
        }}
        .footer {{
            text-align: center;
            margin-top: 30px;
            padding-top: 20px;
            border-top: 1px solid #e9ecef;
            color: #6c757d;
            font-size: 12px;
        }}
        .no-data {{
            color: #6c757d;
            font-style: italic;
            padding: 15px;
            background-color: #f8f9fa;
            border-radius: 4px;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>Fintech Developer Tracker</h1>
            <div class="period">Weekly Digest: {period_start_str} - {period_end_str}</div>
        </div>

        <div class="stats">
            <div class="stat">
                <div class="stat-value">{data.total_alerts_this_week}</div>
                <div class="stat-label">New Alerts</div>
            </div>
            <div class="stat">
                <div class="stat-value">{data.developers_with_signals}</div>
                <div class="stat-label">Developers</div>
            </div>
            <div class="stat">
                <div class="stat-value">{data.watch_list_count}</div>
                <div class="stat-label">On Watch List</div>
            </div>
        </div>
"""

    # Top Alerts Section
    html += """
        <div class="section">
            <h2>Top Alerts This Week</h2>
"""

    if data.top_alerts:
        for alert in data.top_alerts:
            username = alert.get("developer_username", "Unknown")
            name = alert.get("developer_name", username)
            github_url = alert.get("github_url", f"https://github.com/{username}")
            alert_type = alert.get("alert_type", "unknown")
            type_display, type_color = get_alert_type_display(alert_type)
            context = format_alert_context(alert)

            html += f"""
            <div class="alert-card" style="border-left-color: {type_color};">
                <div class="alert-header">
                    <span class="developer-name">
                        <a href="{github_url}" target="_blank">@{username}</a>
                        {f" ({name})" if name != username else ""}
                    </span>
                    <span class="alert-type" style="background-color: {type_color};">{type_display}</span>
                </div>
                <div class="alert-context">{context}</div>
            </div>
"""
    else:
        html += """
            <div class="no-data">No alerts this week.</div>
"""

    html += """
        </div>
"""

    # Watch List Activity Section
    html += """
        <div class="section">
            <h2>Watch List Activity</h2>
"""

    if data.watch_list_alerts or data.new_watch_list_entries:
        if data.new_watch_list_entries:
            html += f"""
            <p><strong>{len(data.new_watch_list_entries)}</strong> new developer(s) added to watch list this week.</p>
"""

        if data.watch_list_alerts:
            html += f"""
            <p><strong>{len(data.watch_list_alerts)}</strong> alert(s) for watched developers:</p>
"""
            for alert in data.watch_list_alerts[:5]:
                username = alert.get("developer_username", "Unknown")
                alert_type = alert.get("alert_type", "unknown")
                type_display, _ = get_alert_type_display(alert_type)
                html += f"""
            <div class="watch-list-item">
                <strong>@{username}</strong> - {type_display}
            </div>
"""
        elif not data.new_watch_list_entries:
            html += """
            <div class="no-data">No activity for watched developers this week.</div>
"""
    else:
        html += """
            <div class="no-data">No watch list activity this week.</div>
"""

    html += """
        </div>
"""

    # Call to Action
    html += f"""
        <div style="text-align: center;">
            <a href="{config.dashboard_url}" class="cta-button">View Full Dashboard</a>
        </div>

        <div class="footer">
            <p>This digest was generated automatically by Fintech Developer Tracker.</p>
            <p>To unsubscribe or change settings, update your environment configuration.</p>
        </div>
    </div>
</body>
</html>
"""

    return html


# =============================================================================
# Plain Text Email Template
# =============================================================================

def generate_digest_text(
    db_path: Optional[str] = None,
    config: Optional[DigestConfig] = None
) -> str:
    """
    Generate plain text content for the weekly digest email.

    Args:
        db_path: Optional database path
        config: Optional configuration (uses environment if not provided)

    Returns:
        Plain text string for the email body
    """
    if config is None:
        config = DigestConfig.from_environment()

    data = gather_digest_data(db_path=db_path)

    # Format dates
    period_start_str = data.period_start.strftime("%b %d") if data.period_start else "?"
    period_end_str = data.period_end.strftime("%b %d, %Y") if data.period_end else "?"

    lines = [
        "=" * 60,
        "FINTECH DEVELOPER TRACKER - WEEKLY DIGEST",
        f"Period: {period_start_str} - {period_end_str}",
        "=" * 60,
        "",
        "SUMMARY",
        "-" * 40,
        f"  New Alerts:           {data.total_alerts_this_week}",
        f"  Developers w/Signals: {data.developers_with_signals}",
        f"  On Watch List:        {data.watch_list_count}",
        "",
        "TOP ALERTS THIS WEEK",
        "-" * 40,
    ]

    if data.top_alerts:
        for i, alert in enumerate(data.top_alerts, 1):
            username = alert.get("developer_username", "Unknown")
            name = alert.get("developer_name", username)
            github_url = alert.get("github_url", f"https://github.com/{username}")
            alert_type = alert.get("alert_type", "unknown")
            type_display, _ = get_alert_type_display(alert_type)
            context = format_alert_context(alert)

            lines.append(f"\n{i}. @{username}")
            if name != username:
                lines.append(f"   Name: {name}")
            lines.append(f"   Type: {type_display}")
            lines.append(f"   Details: {context}")
            lines.append(f"   GitHub: {github_url}")
    else:
        lines.append("  No alerts this week.")

    lines.extend([
        "",
        "WATCH LIST ACTIVITY",
        "-" * 40,
    ])

    if data.watch_list_alerts or data.new_watch_list_entries:
        if data.new_watch_list_entries:
            lines.append(f"  {len(data.new_watch_list_entries)} new developer(s) added to watch list.")

        if data.watch_list_alerts:
            lines.append(f"  {len(data.watch_list_alerts)} alert(s) for watched developers:")
            for alert in data.watch_list_alerts[:5]:
                username = alert.get("developer_username", "Unknown")
                alert_type = alert.get("alert_type", "unknown")
                type_display, _ = get_alert_type_display(alert_type)
                lines.append(f"    - @{username}: {type_display}")
    else:
        lines.append("  No watch list activity this week.")

    lines.extend([
        "",
        "-" * 40,
        f"View full dashboard: {config.dashboard_url}",
        "",
        "This digest was generated automatically by Fintech Developer Tracker.",
        "=" * 60,
    ])

    return "\n".join(lines)


# =============================================================================
# Email Sending
# =============================================================================

def send_via_resend(
    recipient: str,
    subject: str,
    html_content: str,
    text_content: str,
    config: DigestConfig
) -> bool:
    """
    Send email using Resend API.

    Args:
        recipient: Recipient email address
        subject: Email subject
        html_content: HTML body
        text_content: Plain text body
        config: Email configuration

    Returns:
        True if sent successfully

    Raises:
        Exception if sending fails
    """
    import urllib.request
    import urllib.error
    import json

    if not config.resend_api_key:
        raise ValueError("RESEND_API_KEY not configured")

    url = "https://api.resend.com/emails"

    payload = {
        "from": config.from_email,
        "to": [recipient],
        "subject": subject,
        "html": html_content,
        "text": text_content,
    }

    headers = {
        "Authorization": f"Bearer {config.resend_api_key}",
        "Content-Type": "application/json",
    }

    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            response_data = json.loads(response.read().decode("utf-8"))
            logger.info(f"Email sent via Resend: {response_data.get('id', 'unknown')}")
            return True
    except urllib.error.HTTPError as e:
        error_body = e.read().decode("utf-8") if e.fp else str(e)
        logger.error(f"Resend API error: {e.code} - {error_body}")
        raise Exception(f"Failed to send email via Resend: {e.code} - {error_body}")


def send_via_smtp(
    recipient: str,
    subject: str,
    html_content: str,
    text_content: str,
    config: DigestConfig
) -> bool:
    """
    Send email using SMTP.

    Args:
        recipient: Recipient email address
        subject: Email subject
        html_content: HTML body
        text_content: Plain text body
        config: Email configuration

    Returns:
        True if sent successfully

    Raises:
        Exception if sending fails
    """
    if not config.smtp_host:
        raise ValueError("SMTP_HOST not configured")

    # Create message
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = config.from_email
    msg["To"] = recipient

    # Attach both plain text and HTML versions
    part1 = MIMEText(text_content, "plain")
    part2 = MIMEText(html_content, "html")

    msg.attach(part1)
    msg.attach(part2)

    try:
        if config.smtp_use_tls:
            server = smtplib.SMTP(config.smtp_host, config.smtp_port)
            server.starttls()
        else:
            server = smtplib.SMTP(config.smtp_host, config.smtp_port)

        if config.smtp_username and config.smtp_password:
            server.login(config.smtp_username, config.smtp_password)

        server.sendmail(config.from_email, recipient, msg.as_string())
        server.quit()

        logger.info(f"Email sent via SMTP to {recipient}")
        return True

    except smtplib.SMTPException as e:
        logger.error(f"SMTP error: {e}")
        raise Exception(f"Failed to send email via SMTP: {e}")


def send_digest(
    recipient_email: str,
    html_content: str,
    text_content: str,
    config: Optional[DigestConfig] = None,
    subject: Optional[str] = None
) -> bool:
    """
    Send the digest email.

    Args:
        recipient_email: Recipient email address
        html_content: HTML body
        text_content: Plain text body
        config: Optional configuration (uses environment if not provided)
        subject: Optional custom subject line

    Returns:
        True if sent successfully

    Raises:
        ValueError if email sending is not configured
        Exception if sending fails
    """
    if config is None:
        config = DigestConfig.from_environment()

    if not config.can_send_email():
        raise ValueError(
            "Email sending not configured. "
            "Set RESEND_API_KEY or SMTP_* environment variables."
        )

    if subject is None:
        now = datetime.now(timezone.utc)
        subject = f"Fintech Tracker Weekly Digest - {now.strftime('%b %d, %Y')}"

    # Prefer Resend, fall back to SMTP
    if config.resend_api_key:
        return send_via_resend(recipient_email, subject, html_content, text_content, config)
    else:
        return send_via_smtp(recipient_email, subject, html_content, text_content, config)


# =============================================================================
# CLI Interface
# =============================================================================

def create_parser() -> argparse.ArgumentParser:
    """Create the argument parser for the digest CLI."""
    parser = argparse.ArgumentParser(
        prog="fintech-digest",
        description="Generate and send weekly digest emails",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --preview              Preview digest in terminal
  %(prog)s --preview --html       Preview HTML in terminal
  %(prog)s --send                 Send digest to configured recipient
  %(prog)s --send --to user@example.com   Send to specific recipient

Environment Variables:
  RESEND_API_KEY          Resend API key for email sending
  DIGEST_RECIPIENT_EMAIL  Default recipient email
  DIGEST_FROM_EMAIL       Sender email address
  DASHBOARD_URL           Dashboard URL to include in email

SMTP (alternative to Resend):
  SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD, SMTP_USE_TLS

Scheduling (cron):
  # Run every Monday at 8am
  0 8 * * 1 cd /path/to/project && python -m fintech_tracker.digest --send
        """
    )

    action_group = parser.add_mutually_exclusive_group(required=True)
    action_group.add_argument(
        "--preview",
        action="store_true",
        help="Preview the digest without sending"
    )
    action_group.add_argument(
        "--send",
        action="store_true",
        help="Generate and send the digest email"
    )

    parser.add_argument(
        "--to",
        metavar="EMAIL",
        help="Override recipient email address"
    )
    parser.add_argument(
        "--html",
        action="store_true",
        help="Show HTML output in preview mode"
    )
    parser.add_argument(
        "--db-path",
        metavar="PATH",
        help="Custom database path"
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Show detailed output"
    )

    return parser


def main(args: Optional[list[str]] = None) -> int:
    """
    Main entry point for the digest CLI.

    Args:
        args: Command line arguments (uses sys.argv if None)

    Returns:
        Exit code (0 for success, non-zero for errors)
    """
    parser = create_parser()
    parsed = parser.parse_args(args)

    # Configure logging
    log_level = logging.DEBUG if parsed.verbose else logging.INFO
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    # Initialize database
    db.init_schema(parsed.db_path)

    # Get configuration
    config = DigestConfig.from_environment()

    try:
        if parsed.preview:
            # Preview mode
            print("\n" + "=" * 60)
            print("DIGEST PREVIEW")
            print("=" * 60 + "\n")

            if parsed.html:
                html_content = generate_digest_html(
                    db_path=parsed.db_path,
                    config=config
                )
                print(html_content)
            else:
                text_content = generate_digest_text(
                    db_path=parsed.db_path,
                    config=config
                )
                print(text_content)

            print("\n" + "=" * 60)

            # Show configuration status
            print("\nConfiguration Status:")
            print(f"  Email sending configured: {config.can_send_email()}")
            if config.resend_api_key:
                print("  Using: Resend API")
            elif config.smtp_host:
                print(f"  Using: SMTP ({config.smtp_host})")
            else:
                print("  Using: Not configured")

            if config.recipient_email:
                print(f"  Default recipient: {config.recipient_email}")
            print(f"  Dashboard URL: {config.dashboard_url}")

            return 0

        elif parsed.send:
            # Send mode
            recipient = parsed.to or config.recipient_email

            if not recipient:
                print("Error: No recipient specified.")
                print("Use --to EMAIL or set DIGEST_RECIPIENT_EMAIL environment variable.")
                return 1

            if not config.can_send_email():
                print("Error: Email sending not configured.")
                print("Set RESEND_API_KEY or SMTP_* environment variables.")
                return 1

            print(f"Generating digest...")
            html_content = generate_digest_html(db_path=parsed.db_path, config=config)
            text_content = generate_digest_text(db_path=parsed.db_path, config=config)

            print(f"Sending digest to {recipient}...")
            try:
                send_digest(
                    recipient_email=recipient,
                    html_content=html_content,
                    text_content=text_content,
                    config=config
                )
                print("Digest sent successfully!")
                return 0
            except Exception as e:
                print(f"Error sending digest: {e}")
                return 1

    except KeyboardInterrupt:
        print("\n\nOperation cancelled.")
        return 130
    except Exception as e:
        logger.exception("Unexpected error")
        print(f"Error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
