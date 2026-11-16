"""AlertVision 2.0 Production Server Runner with Waitress.

Runs the multi-threaded WSGI application server with graceful shutdown.
"""
import os
import sys
from waitress import serve
from app import create_app

HOST = os.environ.get("ALERTVISION_HOST", "127.0.0.1")
PORT = int(os.environ.get("ALERTVISION_PORT", "5000"))
THREADS = int(os.environ.get("ALERTVISION_THREADS", "8"))

if __name__ == "__main__":
    app = create_app()
    print("=" * 65)
    print("  ALERTVISION 2.0 - AI INTELLIGENT SURVEILLANCE PLATFORM")
    print(f"  Production WSGI: Waitress (threads={THREADS})")
    print(f"  Active URL:      http://{HOST}:{PORT}")
    print("  Security:        Role-Based Access Control, Argon2 Hashing")
    print("=" * 65)
    try:
        serve(app, host=HOST, port=PORT, threads=THREADS)
    except KeyboardInterrupt:
        print("\nStopping AlertVision 2.0 server gracefully...")
        sys.exit(0)
