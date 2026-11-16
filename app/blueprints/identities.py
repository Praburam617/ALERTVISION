"""Identity API. DELETE anonymises (irreversible) instead of removing the row."""
from flask import Blueprint, jsonify, request

from ..auth import admin_required
from ..errors import ApiError
from ..extensions import services

bp = Blueprint("identities", __name__, url_prefix="/api/identities")

MAX_NAME = 100
MAX_NOTES = 500


def _json_object():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError(400, "invalid_json", "Request body must be a JSON object.")
    return data


def _int_arg(name, default, low, high):
    raw = request.args.get(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ApiError(400, "validation_error", "%s must be an integer" % name)
    if not low <= value <= high:
        raise ApiError(400, "validation_error", "%s must be between %d and %d" % (name, low, high))
    return value


@bp.route("", methods=["GET"])
@admin_required
def list_identities():
    include = request.args.get("include_anonymised", "").lower() in ("1", "true", "yes")
    limit = _int_arg("limit", 100, 1, 500)
    offset = _int_arg("offset", 0, 0, 10_000_000)
    items = services().identities.list(include_anonymised=include, limit=limit, offset=offset)
    return jsonify({"identities": items, "count": len(items)})


@bp.route("", methods=["POST"])
@admin_required
def create_identity():
    data = _json_object()
    errors = {}
    name = data.get("name")
    notes = data.get("notes")
    if not isinstance(name, str) or not name.strip():
        errors["name"] = "required, non-empty string"
    elif len(name.strip()) > MAX_NAME:
        errors["name"] = "must be at most %d characters" % MAX_NAME
    if notes is not None:
        if not isinstance(notes, str):
            errors["notes"] = "must be a string"
        elif len(notes) > MAX_NOTES:
            errors["notes"] = "must be at most %d characters" % MAX_NOTES
    if errors:
        raise ApiError(400, "validation_error", "Invalid identity data.", details=errors)
    record = services().identities.create(name.strip(), notes)
    resp = jsonify(record)
    resp.status_code = 201
    return resp


@bp.route("/<int:identity_id>", methods=["GET"])
@admin_required
def get_identity(identity_id):
    record = services().identities.get(identity_id)
    if record is None:
        raise ApiError(404, "not_found", "Identity not found.")
    return jsonify(record)


@bp.route("/<int:identity_id>", methods=["DELETE"])
@admin_required
def delete_identity(identity_id):
    result = services().identities.anonymise(identity_id)
    if result is None:
        raise ApiError(404, "not_found", "Identity not found.")
    record, failures = result
    return jsonify({"identity": record, "cleanup_failed": failures})
