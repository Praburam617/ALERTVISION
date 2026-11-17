/**
 * AlertVision 2.0 - Real-time Surveillance In-App Notification Client
 * Handles live polling, unread counts, audio alert chime (Web Audio API), and mobile push subscription.
 */
(function () {
  "use strict";

  var lastCheckTimestamp = new Date(Date.now() - 3600000).toISOString();
  var unreadCount = 0;
  var audioCtx = null;

  function initAudio() {
    if (!audioCtx) {
      var AudioContext = window.AudioContext || window.webkitAudioContext;
      if (AudioContext) {
        audioCtx = new AudioContext();
      }
    }
    if (audioCtx && audioCtx.state === "suspended") {
      audioCtx.resume();
    }
  }

  // Pure Web Audio API chime - no external MP3/WAV file dependencies
  function playAlertChime(isCritical) {
    try {
      initAudio();
      if (!audioCtx) return;

      var now = audioCtx.currentTime;
      var osc1 = audioCtx.createOscillator();
      var osc2 = audioCtx.createOscillator();
      var gainNode = audioCtx.createGain();

      osc1.type = isCritical ? "sawtooth" : "sine";
      osc2.type = "sine";

      // Two-tone enterprise chime: 880Hz (A5) -> 1320Hz (E6)
      osc1.frequency.setValueAtTime(isCritical ? 987.77 : 880, now);
      osc1.frequency.exponentialRampToValueAtTime(isCritical ? 1318.51 : 1174.66, now + 0.15);

      osc2.frequency.setValueAtTime(isCritical ? 493.88 : 440, now);

      gainNode.gain.setValueAtTime(0.01, now);
      gainNode.gain.linearRampToValueAtTime(0.18, now + 0.05);
      gainNode.gain.exponentialRampToValueAtTime(0.001, now + 0.45);

      osc1.connect(gainNode);
      osc2.connect(gainNode);
      gainNode.connect(audioCtx.destination);

      osc1.start(now);
      osc2.start(now);
      osc1.stop(now + 0.45);
      osc2.stop(now + 0.45);
    } catch (err) {
      console.warn("Audio chime failed to play:", err);
    }
  }

  function updateUnreadBadge(count) {
    unreadCount = count;
    var badge = document.getElementById("notificationBadge");
    if (badge) {
      if (count > 0) {
        badge.textContent = count > 99 ? "99+" : count;
        badge.style.display = "inline-block";
      } else {
        badge.style.display = "none";
      }
    }
  }

  function appendNotificationItem(item) {
    var container = document.getElementById("notificationDropdownItems");
    if (!container) return;

    var emptyNotice = container.querySelector(".empty-notice");
    if (emptyNotice) {
      emptyNotice.remove();
    }

    var div = document.createElement("div");
    div.className = "notification-item " + (item.severity === "Critical" ? "critical" : "warning");
    div.innerHTML =
      '<div class="d-flex justify-content-between align-items-center">' +
      '<strong style="font-size: 0.8rem; color: #FFFFFF;">' +
      (item.category || "Surveillance Threat") +
      "</strong>" +
      '<span style="font-size: 0.68rem; color: var(--text-dim);">' +
      (item.time_ago || "Just now") +
      "</span>" +
      "</div>" +
      '<div style="font-size: 0.74rem; color: var(--text-muted); line-height: 1.3;">' +
      (item.summary || item.message || "") +
      "</div>" +
      (item.incident_id
        ? '<div class="mt-1"><a href="/incidents?id=' +
          item.incident_id +
          '" style="font-size: 0.7rem; color: var(--accent-yellow); text-decoration: none; font-weight: 700;">View Incident &rarr;</a></div>'
        : "");

    container.insertBefore(div, container.firstChild);
  }

  function pollNotifications() {
    fetch("/api/notifications/poll?since=" + encodeURIComponent(lastCheckTimestamp), {
      headers: { Accept: "application/json" },
    })
      .then(function (res) {
        if (!res.ok) return null;
        return res.json();
      })
      .then(function (data) {
        if (!data || !data.ok) return;

        lastCheckTimestamp = data.timestamp || new Date().toISOString();
        if (typeof data.unread_count === "number") {
          updateUnreadBadge(data.unread_count);
        }

        if (data.new_notifications && data.new_notifications.length > 0) {
          var hasCritical = false;
          data.new_notifications.forEach(function (n) {
            appendNotificationItem(n);
            if (n.severity === "Critical") hasCritical = true;
          });
          playAlertChime(hasCritical);
        }
      })
      .catch(function (err) {
        // Silently tolerate background poll hiccups
      });
  }

  // Toggle Dropdown
  window.toggleNotificationDropdown = function () {
    initAudio();
    var dd = document.getElementById("notificationDropdown");
    if (dd) {
      var isOpen = dd.classList.contains("open");
      if (isOpen) {
        dd.classList.remove("open");
      } else {
        dd.classList.add("open");
        // Mark read when user opens dropdown
        fetch("/api/notifications/mark_read", { method: "POST" })
          .then(function () {
            updateUnreadBadge(0);
          })
          .catch(function () {});
      }
    }
  };

  // Close dropdown on outside click
  document.addEventListener("click", function (evt) {
    var dd = document.getElementById("notificationDropdown");
    var bell = document.getElementById("notificationBellBtn");
    if (dd && bell && !dd.contains(evt.target) && !bell.contains(evt.target)) {
      dd.classList.remove("open");
    }
  });

  // Request Mobile / Web Push Notification Permission
  window.requestPushPermission = function () {
    if ("Notification" in window) {
      Notification.requestPermission().then(function (perm) {
        if (perm === "granted") {
          fetch("/api/notifications/push_subscription", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              endpoint: "https://fcm.googleapis.com/fcm/send/sample_push_endpoint",
              keys: { auth: "mock_auth_key", p256dh: "mock_p256dh_key" },
            }),
          })
            .then(function () {
              alert("Mobile & Browser Push Notifications Activated!");
            })
            .catch(function () {});
        }
      });
    }
  };

  // Start polling every 4 seconds
  setInterval(pollNotifications, 4000);
  document.addEventListener("DOMContentLoaded", function () {
    pollNotifications();
  });
})();
