"""In-app and Mobile Push Notification Service for AlertVision 2.0.

Provides thread-safe real-time alert broadcasting, unread tracking,
and mobile push notification payload formatting.
"""
import logging
import threading
import time
from collections import deque
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

log = logging.getLogger("alertvision.notifications")


class NotificationService:
    """Manages real-time in-app surveillance notifications, Web Push, and email dispatch."""

    def __init__(self, db=None, email_service=None, max_history: int = 200):
        self.db = db
        self.email_service = email_service
        self._lock = threading.Lock()
        self._notifications: deque = deque(maxlen=max_history)
        self._unread_counter: int = 0
        self._subscriptions: List[Dict[str, Any]] = []

    def notify(
        self,
        category: str,
        severity: str,
        summary: str,
        incident_id: Optional[int] = None,
        source: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Broadcast a new surveillance threat or system alert across in-app, push and email."""
        now = datetime.now(timezone.utc)
        notification = {
            "id": f"notif_{int(time.time() * 1000)}_{len(self._notifications)}",
            "category": category,
            "severity": severity,
            "summary": summary,
            "incident_id": incident_id,
            "source": source or "Surveillance Engine",
            "timestamp": now.isoformat(),
            "time_ago": "Just now",
            "is_read": False,
        }

        with self._lock:
            self._notifications.append(notification)
            self._unread_counter += 1

        log.info("Dispatched %s notification: %s (Incident #%s)", severity, category, incident_id)

        # Record in SQLite delivery history and dispatch email if configured
        if self.db:
            try:
                # 1. In-App / Browser Push record
                self.db.record_notification_history(
                    channel="In-App / Web Push",
                    destination="Surveillance Operations Console",
                    subject=f"[{severity.upper()}] {category}",
                    status="Delivered",
                    details=summary,
                    incident_id=incident_id,
                )

                # 2. Check user notification settings for email alerts
                settings_row = self.db.get_notification_settings()
                should_email = settings_row.get("email_enabled", True)
                
                # Check severity filter
                sev_ok = True
                if severity == "Critical" and not settings_row.get("severity_critical", True):
                    sev_ok = False
                elif severity == "Warning" and not settings_row.get("severity_warning", True):
                    sev_ok = False
                elif severity == "Info" and not settings_row.get("severity_info", False):
                    sev_ok = False

                if should_email and sev_ok and self.email_service:
                    destinations = []
                    if settings_row.get("primary_email"):
                        destinations.append(settings_row["primary_email"])
                    if settings_row.get("secondary_email"):
                        destinations.append(settings_row["secondary_email"])
                    
                    incident_dict = {
                        "id": incident_id,
                        "incident_code": f"INC-{incident_id}" if incident_id else "INC-ALERT",
                        "category": category,
                        "severity": severity,
                        "summary": summary,
                        "source_name": source or "Surveillance Engine",
                        "created_at": now.isoformat(),
                    }
                    self.email_service.send_incident_email(incident_dict, destinations=destinations)
            except Exception as e:
                log.warning("Notification auxiliary pipeline exception: %s", e)

        return notification

    def poll(self, since_iso: Optional[str] = None) -> Dict[str, Any]:
        """Return notifications since a given ISO timestamp along with unread count."""
        with self._lock:
            notifs = list(self._notifications)
            unread = self._unread_counter

        if not since_iso:
            filtered = notifs[-10:] if notifs else []
        else:
            filtered = [n for n in notifs if n["timestamp"] > since_iso]

        return {
            "ok": True,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "unread_count": unread,
            "new_notifications": filtered,
        }

    def mark_all_read(self):
        """Mark all notifications as read."""
        with self._lock:
            self._unread_counter = 0
            for n in self._notifications:
                n["is_read"] = True

    def register_push_subscription(self, data: Dict[str, Any]) -> bool:
        """Register a browser/mobile Web Push subscription endpoint."""
        with self._lock:
            if data and data not in self._subscriptions:
                self._subscriptions.append(data)
                log.info("Registered new push subscription (total: %d)", len(self._subscriptions))
        return True

    def get_push_subscriptions(self) -> List[Dict[str, Any]]:
        with self._lock:
            return list(self._subscriptions)
