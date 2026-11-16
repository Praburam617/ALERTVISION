# AlertVision Stage 7: dashboard package

## Files (copy into your project root, keeping this layout)

```
dashboard.py
templates/alertvision_dashboard.html
scripts/smoke_check.py
tests/test_app_dashboard.py
```

## app.py integration (only part you must adapt)

```python
import os
from dashboard import dashboard_bp, install_error_counter

install_error_counter()  # call AFTER your logging setup

app.config["DASHBOARD_TOKEN"] = os.environ.get("DASHBOARD_TOKEN")  # for smoke script / API clients
# Optional: let your existing admin login protect the browser dashboard.
# app.config["DASHBOARD_ACCESS_CHECK"] = lambda: <your "current user is admin" check>
app.config["DASHBOARD_REFRESH_SECONDS"] = 30
app.config["DASHBOARD_PROVIDERS"] = {
    # Each is a zero-arg function returning the shape shown. Replace the bodies
    # with calls into your own code. Any provider may be omitted.
    "health_db":      lambda: True,   # e.g. run "SELECT 1" via SQLAlchemy, return True
    "health_camera":  lambda: True,   # e.g. camera thread is alive
    "camera_status":  lambda: {"status": "running", "fps": 0.0, "latency_ms": 0,
                               "last_restart": None, "uptime_seconds": 0},
    "alerts":         lambda: [],     # list of datetimes / epoch seconds / ISO strings (last 24h+)
    "identities":     lambda: {"total": 0, "anonymised": 0, "deleted": 0},
    "settings":       lambda: {"version": 1, "last_changed": None},
}
app.register_blueprint(dashboard_bp)
```

Security behaviour:
- `/healthz` is public and returns only ok/degraded/fail.
- `/api/metrics` and `/dashboard` need `DASHBOARD_ACCESS_CHECK` returning True, or header
  `X-Dashboard-Token`. With neither configured they are closed (403) unless Flask is in debug/testing.
- Only whitelisted fields are exposed; extra keys your providers return are dropped.

## Run

```
python -m pytest tests/test_app_dashboard.py -q
python scripts/smoke_check.py --base-url http://127.0.0.1:5000 --token "$DASHBOARD_TOKEN" \
    --get /api/identities --get /api/admin/settings
# state-changing, opt-in:
python scripts/smoke_check.py --base-url ... --token ... --post /api/camera/restart
```

Chart.js 4.4.1 loads from cdn.jsdelivr.net. If your server has no internet access for browsers,
download `chart.umd.min.js` into `static/` and change the `<script src>` in the template.
