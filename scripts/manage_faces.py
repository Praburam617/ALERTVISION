"""Manage registered identities.
Usage:
  python scripts\\manage_faces.py list
  python scripts\\manage_faces.py delete <person_id>"""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
from src.face.registry import FaceRegistry

USAGE = "Usage: python scripts\\manage_faces.py list | delete <person_id>"

if len(sys.argv) < 2 or sys.argv[1] not in ("list", "delete"):
    sys.exit(USAGE)

registry = FaceRegistry()
people = registry.people()

if sys.argv[1] == "list":
    if not people:
        print("No registered people.")
    for p in people:
        print(f"id={p['id']}  name={p['name']}  samples={p['samples']}  consent_at={p['consent_at']}")
    sys.exit(0)

if len(sys.argv) < 3:
    sys.exit(USAGE)
target = next((p for p in people if p["id"] == sys.argv[2]), None)
if target is None:
    sys.exit(f"No registered person with id '{sys.argv[2]}'. Run: python scripts\\manage_faces.py list")

print(f"This will permanently delete '{target['name']}' (id {target['id']}): "
      f"{target['samples']} face templates and the consent record.")
if input(f"Type the name '{target['name']}' to confirm: ").strip() != target["name"]:
    sys.exit("Name did not match. Nothing was deleted.")

registry.delete(target["id"])
print(f"Deleted '{target['name']}'. Restart the recognition script (or press R) to apply it.")