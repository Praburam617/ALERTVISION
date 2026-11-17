"""Email Alert Service for AlertVision 2.0.

Provides SMTP delivery of surveillance threat alerts, duplicate suppression,
retry logic, and delivery auditing.
"""
import email.utils
import logging
import os
import smtplib
import time
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Dict, List, Optional, Tuple

log = logging.getLogger("alertvision.email")


class EmailService:
    """Manages SMTP connection, alert formatting, and delivery auditing."""

    def __init__(self, db=None):
        self.db = db
        self._sent_cache: Dict[Tuple[str, str], float] = {}

    def get_smtp_config(self) -> Dict[str, Any]:
        """Fetch SMTP configuration from environment variables."""
        return {
            "host": os.getenv("SMTP_HOST", "").strip(),
            "port": int(os.getenv("SMTP_PORT", "587")),
            "user": os.getenv("SMTP_USER", "").strip(),
            "password": os.getenv("SMTP_PASSWORD", "").strip(),
            "from_email": os.getenv("SMTP_FROM", os.getenv("SMTP_USER", "alerts@alertvision.local")).strip(),
            "use_tls": os.getenv("SMTP_USE_TLS", "true").lower() in ("1", "true", "yes"),
        }

    def is_configured(self) -> bool:
        """Return True if an SMTP host is defined."""
        return bool(os.getenv("SMTP_HOST", "").strip())

    def _is_duplicate(self, key_id: str, destination: str, window_seconds: float = 60.0) -> bool:
        now = time.time()
        cache_key = (str(key_id), destination.lower())
        last_time = self._sent_cache.get(cache_key)
        if last_time is not None and (now - last_time) < window_seconds:
            return True
        self._sent_cache[cache_key] = now
        return False

    def build_alert_content(self, incident: Dict[str, Any], review_url: str = "http://127.0.0.1:5000/incidents") -> Tuple[str, str, str]:
        """Generate subject, plain text and HTML bodies for an incident alert email."""
        code = incident.get("incident_code", "INC-ALERT")
        category = incident.get("category", "Security Threat")
        severity = incident.get("severity", "Warning")
        source = incident.get("source_name", "Surveillance Feed")
        timestamp = incident.get("created_at", email.utils.formatdate(localtime=True))
        summary = incident.get("summary", "Automated threat detected by AlertVision 2.0 AI Computer Vision Engine.")
        confidence = incident.get("confidence")
        conf_str = f"{int(confidence * 100)}%" if confidence else "Evaluated"

        subject = f"[AlertVision 2.0 - {severity.upper()}] {category} Detected on {source}"

        text_body = f"""======================================================
ALERTVISION 2.0 - SURVEILLANCE THREAT ALERT
======================================================

INCIDENT ID:  {code}
CATEGORY:     {category}
SEVERITY:     {severity} (Confidence: {conf_str})
SOURCE:       {source}
TIME (UTC):   {timestamp}

INCIDENT SUMMARY:
{summary}

REVIEW INCIDENT & EVIDENCE:
{review_url}

--
AlertVision 2.0 Autonomous Surveillance Platform
Confidential Safety Notification
"""

        sev_color = "#DC2626" if severity == "Critical" else ("#D97706" if severity == "Warning" else "#16A34A")
        sev_bg = "#FEF2F2" if severity == "Critical" else ("#FEF3C7" if severity == "Warning" else "#F0FDF4")

        html_body = f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <title>{subject}</title>
</head>
<body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #F5F7FA; margin: 0; padding: 24px;">
  <table width="100%" border="0" cellspacing="0" cellpadding="0" style="max-width: 600px; margin: 0 auto; background-color: #FFFFFF; border-radius: 8px; border: 1px solid #E2E8F0; overflow: hidden; box-shadow: 0 4px 6px rgba(0,0,0,0.05);">
    <!-- Header -->
    <tr>
      <td style="background-color: #111827; padding: 20px 24px; text-align: left;">
        <table border="0" cellspacing="0" cellpadding="0">
          <tr>
            <td style="color: #FFFFFF; font-size: 20px; font-weight: bold; letter-spacing: -0.3px;">
              AlertVision <span style="font-size: 13px; font-weight: normal; color: #94A3B8;">Surveillance Platform</span>
            </td>
          </tr>
        </table>
      </td>
    </tr>

    <!-- Body -->
    <tr>
      <td style="padding: 24px;">
        <div style="display: inline-block; padding: 4px 10px; border-radius: 4px; font-size: 12px; font-weight: bold; background-color: {sev_bg}; color: {sev_color}; margin-bottom: 12px; border: 1px solid {sev_color}40;">
          {severity.upper()} INCIDENT ALERT
        </div>
        
        <h2 style="margin: 0 0 16px 0; color: #111827; font-size: 18px; font-weight: 700;">
          {category}
        </h2>

        <p style="color: #4B5563; font-size: 14px; line-height: 1.6; margin-bottom: 20px;">
          {summary}
        </p>

        <!-- Incident Metadata Table -->
        <table width="100%" border="0" cellspacing="0" cellpadding="8" style="background-color: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 6px; font-size: 13px; margin-bottom: 24px;">
          <tr>
            <td width="35%" style="color: #64748B; font-weight: 600; border-bottom: 1px solid #E2E8F0;">Incident Code:</td>
            <td width="65%" style="color: #111827; font-family: monospace; font-weight: bold; border-bottom: 1px solid #E2E8F0;">{code}</td>
          </tr>
          <tr>
            <td style="color: #64748B; font-weight: 600; border-bottom: 1px solid #E2E8F0;">Camera / Source:</td>
            <td style="color: #111827; border-bottom: 1px solid #E2E8F0;">{source}</td>
          </tr>
          <tr>
            <td style="color: #64748B; font-weight: 600; border-bottom: 1px solid #E2E8F0;">Detection Time (UTC):</td>
            <td style="color: #111827; font-family: monospace; border-bottom: 1px solid #E2E8F0;">{timestamp}</td>
          </tr>
          <tr>
            <td style="color: #64748B; font-weight: 600;">AI Confidence:</td>
            <td style="color: #111827; font-weight: bold;">{conf_str}</td>
          </tr>
        </table>

        <!-- Review Action Button -->
        <div style="text-align: center; margin-bottom: 24px;">
          <a href="{review_url}" style="background-color: #2563EB; color: #FFFFFF; text-decoration: none; padding: 10px 24px; border-radius: 6px; font-weight: 600; font-size: 14px; display: inline-block;">
            Open Incident Center &rarr;
          </a>
        </div>

        <p style="color: #94A3B8; font-size: 11px; line-height: 1.4; margin: 0; text-align: center;">
          This is an automated safety alert from AlertVision 2.0. If you received this in error, adjust your notification preferences in Surveillance Settings.
        </p>
      </td>
    </tr>
  </table>
</body>
</html>
"""
        return subject, text_body, html_body

    def send_incident_email(
        self,
        incident: Dict[str, Any],
        destinations: Optional[List[str]] = None,
        review_url: str = "http://127.0.0.1:5000/incidents",
    ) -> List[Dict[str, Any]]:
        """Send email alert to configured destinations with retry handling and duplicate suppression."""
        if not destinations:
            if self.db:
                settings_row = self.db.get_notification_settings()
                if not settings_row.get("email_enabled", True):
                    log.info("Email alerts disabled in settings.")
                    return []
                destinations = []
                if settings_row.get("primary_email"):
                    destinations.append(settings_row["primary_email"])
                if settings_row.get("secondary_email"):
                    destinations.append(settings_row["secondary_email"])
            else:
                destinations = ["admin@alertvision.local"]

        # Deduplicate destinations
        clean_dests = []
        for d in destinations:
            d_clean = d.strip()
            if d_clean and "@" in d_clean and d_clean not in clean_dests:
                clean_dests.append(d_clean)

        if not clean_dests:
            return []

        incident_id = incident.get("id") or incident.get("incident_code") or "test"
        subject, text_body, html_body = self.build_alert_content(incident, review_url=review_url)
        smtp_cfg = self.get_smtp_config()

        results = []
        for dest in clean_dests:
            # Check duplicate suppression (within 60 seconds)
            if self._is_duplicate(str(incident_id), dest):
                log.info("Suppressed duplicate email alert for %s -> %s", incident_id, dest)
                if self.db:
                    self.db.record_notification_history(
                        channel="Email",
                        destination=dest,
                        subject=subject,
                        status="Suppressed (Duplicate)",
                        details="Duplicate alert suppressed by cooldown filter.",
                        incident_id=incident.get("id"),
                    )
                continue

            if not smtp_cfg["host"]:
                # Real SMTP is not configured in environment variables
                log.info("SMTP host not set. Email logged locally for destination: %s", dest)
                rec = {
                    "destination": dest,
                    "status": "Ready (Pending SMTP Config)",
                    "details": "SMTP_HOST environment variable not set. Email generated and queued.",
                }
                if self.db:
                    self.db.record_notification_history(
                        channel="Email",
                        destination=dest,
                        subject=subject,
                        status="Ready (Pending SMTP Config)",
                        details="SMTP_HOST environment variable not configured. Set SMTP_HOST to deliver to remote mail server.",
                        incident_id=incident.get("id"),
                    )
                results.append(rec)
                continue

            # Attempt real SMTP delivery with 1 retry
            delivery_ok = False
            error_msg = None
            for attempt in range(2):
                try:
                    msg = MIMEMultipart("alternative")
                    msg["Subject"] = subject
                    msg["From"] = smtp_cfg["from_email"]
                    msg["To"] = dest
                    msg.attach(MIMEText(text_body, "plain", "utf-8"))
                    msg.attach(MIMEText(html_body, "html", "utf-8"))

                    with smtplib.SMTP(smtp_cfg["host"], smtp_cfg["port"], timeout=10) as server:
                        if smtp_cfg["use_tls"]:
                            server.starttls()
                        if smtp_cfg["user"] and smtp_cfg["password"]:
                            server.login(smtp_cfg["user"], smtp_cfg["password"])
                        server.send_message(msg)

                    delivery_ok = True
                    log.info("SMTP email successfully delivered to %s for incident %s", dest, incident_id)
                    break
                except Exception as ex:
                    error_msg = str(ex)
                    log.warning("SMTP delivery attempt %d failed for %s: %s", attempt + 1, dest, ex)
                    time.sleep(1.0)

            status_str = "Delivered" if delivery_ok else "Failed"
            details_str = "Delivered via SMTP" if delivery_ok else f"SMTP error: {error_msg}"
            if self.db:
                self.db.record_notification_history(
                    channel="Email",
                    destination=dest,
                    subject=subject,
                    status=status_str,
                    details=details_str,
                    incident_id=incident.get("id"),
                )
            results.append({"destination": dest, "status": status_str, "details": details_str})

        return results

    def send_test_email(self, destination: str) -> Dict[str, Any]:
        """Dispatch a verified test email to validate notification destinations."""
        test_incident = {
            "incident_code": "INC-TEST-001",
            "category": "Verification Test Notification",
            "severity": "Warning",
            "source_name": "AlertVision Test Console",
            "summary": "This is a verified test notification from the AlertVision 2.0 Autonomous Surveillance Platform.",
            "confidence": 1.0,
        }
        res = self.send_incident_email(test_incident, destinations=[destination])
        if res:
            return res[0]
        return {"destination": destination, "status": "Failed", "details": "No response from email dispatcher"}
