# AlertVision app package (Stage 6D + 7)

Copy into your project root (next to `src/`, `config/`, `scripts/`):

```
app/            wsgi.py   dashboard.py   templates/alertvision_dashboard.html
scripts/smoke_check.py    tests/ (6 files)    requirements_app.txt
```
If you already have `tests/conftest.py` or `tests/__init__.py`, merge instead of overwriting.
If a top-level `app.py` exists, rename it (it clashes with the `app/` package).

## Environment (PowerShell)

```
pip install -r requirements_app.txt
$env:APP_ENV="production"
$env:SECRET_KEY="<32+ random chars>"       # python -c "import secrets;print(secrets.token_hex(32))"
$env:ADMIN_TOKEN="<20+ random chars>"
waitress-serve --listen=127.0.0.1:5000 wsgi:app
```
Production refuses to start without SECRET_KEY / ADMIN_TOKEN (16+ chars).
Optional: DATA_DIR, LOG_DIR, LOG_LEVEL, CAMERA_AUTOSTART, CAMERA_RESTART_COOLDOWN (default 5s),
SESSION_COOKIE_SECURE=true (only behind HTTPS), DASHBOARD_REFRESH_SECONDS.

## Connecting your real camera pipeline

Write a callable `factory(settings: dict)` returning an object with `start()`, `stop()`,
`is_running()` (optional `fps`, `latency_ms`), then set:
`$env:CAMERA_FACTORY="src.yourmodule:your_factory"`.
`settings` holds FACE_ONLY_WHEN_PERSON_SEEN, DETECT_EVERY_N_FRAMES, FACE_EVERY_N_FRAMES, YOLO_IMAGE_SIZE.
Settings changes take effect on the next camera restart.
Without CAMERA_FACTORY a simulated camera is used (state only, no video).

## Hooks you may want

- Alerts on the dashboard: call `current_app.extensions["alertvision"].alerts.record()` when an alert fires.
- Erase face embeddings on identity deletion:
  `app.extensions["alertvision"].identities.add_anonymise_hook(lambda identity_id: ...)`.

## Endpoints (all need `Authorization: Bearer <ADMIN_TOKEN>` unless noted)

GET /healthz (public) | GET /dashboard, /api/metrics (admin or login session) | GET /admin/login
GET/POST /api/identities | GET/DELETE /api/identities/<id> (DELETE = irreversible anonymisation)
GET /api/admin/settings | PUT/PATCH /api/admin/settings
GET /api/admin/camera | POST /api/admin/camera/restart (429 + Retry-After during cooldown)

## Verify

```
python -m pytest -q
python scripts/smoke_check.py --base-url http://127.0.0.1:5000 --token "$env:ADMIN_TOKEN" --get /api/identities --get /api/admin/settings
```
