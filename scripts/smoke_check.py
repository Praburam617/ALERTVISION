#!/usr/bin/env python3
"""Post-deploy smoke check (stdlib only).

Examples:
  python scripts/smoke_check.py --base-url http://127.0.0.1:5000 --token $DASHBOARD_TOKEN
  python scripts/smoke_check.py --base-url https://host --token T \
      --header "Cookie: session=abc" --get /api/identities --get /api/admin/settings
  python scripts/smoke_check.py --base-url https://host --token T --post /api/camera/restart
"""
import argparse
import json
import sys
import urllib.error
import urllib.request


def http(base, path, headers, method="GET", timeout=10):
    req = urllib.request.Request(base.rstrip("/") + path, method=method, headers=headers)
    if method == "POST":
        req.data = b""
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    except Exception as exc:  # connection refused, DNS, timeout...
        return None, str(exc).encode()


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--base-url", required=True)
    p.add_argument("--token", default="", help="sent as X-Dashboard-Token")
    p.add_argument("--header", action="append", default=[], help='extra header "Name: value"')
    p.add_argument("--get", action="append", default=[], help="extra GET path that must return 2xx")
    p.add_argument("--post", action="append", default=[], help="extra POST path (state-changing, opt-in)")
    p.add_argument("--timeout", type=float, default=10)
    args = p.parse_args(argv)

    headers = {}
    if args.token:
        headers["X-Dashboard-Token"] = args.token
    for h in args.header:
        name, _, value = h.partition(":")
        headers[name.strip()] = value.strip()

    results = []

    def record(name, ok, detail=""):
        results.append(ok)
        print("[%s] %s %s" % ("PASS" if ok else "FAIL", name, detail))

    code, body = http(args.base_url, "/healthz", headers, timeout=args.timeout)
    status = None
    try:
        status = json.loads(body).get("status")
    except Exception:
        pass
    record("healthz", code == 200 and status in ("ok", "degraded"), "(HTTP %s, status=%s)" % (code, status))

    code, body = http(args.base_url, "/api/metrics", headers, timeout=args.timeout)
    keys_ok = False
    try:
        data = json.loads(body)
        keys_ok = all(k in data for k in ("camera", "alerts", "identities", "settings", "errors_24h"))
    except Exception:
        pass
    record("api/metrics", code == 200 and keys_ok, "(HTTP %s)" % code)

    code, body = http(args.base_url, "/dashboard", headers, timeout=args.timeout)
    record("dashboard page", code == 200 and b"alertsChart" in body, "(HTTP %s)" % code)

    for path in args.get:
        code, _ = http(args.base_url, path, headers, timeout=args.timeout)
        record("GET " + path, code is not None and 200 <= code < 300, "(HTTP %s)" % code)
    for path in args.post:
        code, _ = http(args.base_url, path, headers, method="POST", timeout=args.timeout)
        record("POST " + path, code is not None and 200 <= code < 300, "(HTTP %s)" % code)

    failed = results.count(False)
    print("\n%d/%d checks passed" % (len(results) - failed, len(results)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
