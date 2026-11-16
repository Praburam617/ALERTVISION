"""REST APIs for Incidents, Profiles, Users and Report Exports in AlertVision 2.0."""
import csv
import io
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from flask import Blueprint, Response, current_app, jsonify, request, send_file

from ..auth import get_current_user, login_required, roles_required
from ..errors import ApiError
from ..extensions import services

api_bp = Blueprint("api_v2", __name__, url_prefix="/api")
log = logging.getLogger("alertvision.api")


# --------------------------------------------------------------------------
# Incidents API
# --------------------------------------------------------------------------
@api_bp.get("/incidents")
@login_required
def list_incidents():
    db = services().db
    category = request.args.get("category")
    severity = request.args.get("severity")
    status = request.args.get("status")
    limit = int(request.args.get("limit", 100))
    offset = int(request.args.get("offset", 0))

    items = db.list_incidents(category=category, severity=severity, status=status, limit=limit, offset=offset)
    return jsonify({"incidents": items, "count": len(items)})


@api_bp.get("/incidents/<int:incident_id>")
@login_required
def get_incident(incident_id):
    db = services().db
    inc = db.get_incident(incident_id)
    if not inc:
        raise ApiError(404, "not_found", f"Incident #{incident_id} not found.")
    return jsonify(inc)


@api_bp.patch("/incidents/<int:incident_id>/status")
@roles_required("admin", "security_officer")
def update_incident_status(incident_id):
    user = get_current_user()
    reviewer_name = user.get("full_name") if user else "Administrator"
    body = request.get_json(silent=True) or {}
    new_status = body.get("status")
    notes = body.get("notes")

    if not new_status or new_status not in ("Pending Review", "Confirmed", "False Alert", "Resolved"):
        raise ApiError(400, "invalid_status", "Status must be one of: Pending Review, Confirmed, False Alert, Resolved.")

    db = services().db
    ok = db.update_incident_status(incident_id, new_status, reviewer_name, notes)
    if not ok:
        raise ApiError(404, "not_found", f"Incident #{incident_id} not found.")

    db.log_audit(
        user.get("email") if user else None,
        "INCIDENT_REVIEW",
        f"Incident #{incident_id} marked as {new_status}. Notes: {notes or 'None'}",
        request.remote_addr,
    )
    return jsonify({"ok": True, "incident": db.get_incident(incident_id)})


# --------------------------------------------------------------------------
# Surveillance Profiles API
# --------------------------------------------------------------------------
@api_bp.get("/profiles")
@login_required
def list_profiles():
    db = services().db
    return jsonify({"profiles": db.list_profiles()})


@api_bp.get("/profiles/active")
@login_required
def get_active_profile():
    db = services().db
    return jsonify(db.get_active_profile())


@api_bp.post("/profiles/active")
@roles_required("admin")
def set_active_profile():
    body = request.get_json(silent=True) or {}
    profile_id = body.get("profile_id")
    if not profile_id:
        raise ApiError(400, "invalid_profile_id", "profile_id is required.")

    db = services().db
    profile = db.get_profile(profile_id)
    if not profile:
        raise ApiError(404, "not_found", f"Surveillance profile '{profile_id}' does not exist.")

    db.set_active_profile(profile_id)
    user = get_current_user()
    db.log_audit(
        user.get("email") if user else None,
        "PROFILE_SWITCH",
        f"Switched active surveillance profile to '{profile['name']}'",
        request.remote_addr,
    )
    log.info("Switched active surveillance profile to %s", profile_id)
    return jsonify({"ok": True, "active_profile": db.get_active_profile()})


@api_bp.put("/profiles/<profile_id>")
@roles_required("admin")
def update_profile(profile_id):
    body = request.get_json(silent=True) or {}
    db = services().db
    profile = db.get_profile(profile_id)
    if not profile:
        raise ApiError(404, "not_found", f"Profile '{profile_id}' not found.")

    ok = db.update_profile(profile_id, body)
    if not ok:
        raise ApiError(500, "update_failed", "Failed to update profile.")

    user = get_current_user()
    db.log_audit(
        user.get("email") if user else None,
        "PROFILE_UPDATE",
        f"Updated profile '{profile_id}'",
        request.remote_addr,
    )
    return jsonify({"ok": True, "profile": db.get_profile(profile_id)})


# --------------------------------------------------------------------------
# User Management API (Admin only)
# --------------------------------------------------------------------------
@api_bp.get("/users")
@roles_required("admin")
def list_users():
    db = services().db
    return jsonify({"users": db.list_users()})


@api_bp.post("/users")
@roles_required("admin")
def create_user():
    body = request.get_json(silent=True) or {}
    email = body.get("email", "").strip().lower()
    password = body.get("password", "")
    full_name = body.get("full_name", "").strip()
    role = body.get("role", "viewer")

    if not email or not password or not full_name:
        raise ApiError(400, "invalid_input", "email, password, and full_name are required.")
    if role not in ("admin", "security_officer", "viewer"):
        raise ApiError(400, "invalid_role", "Role must be 'admin', 'security_officer', or 'viewer'.")
    if len(password) < 8:
        raise ApiError(400, "weak_password", "Password must be at least 8 characters long.")

    db = services().db
    existing = db.get_user_by_email(email)
    if existing:
        raise ApiError(409, "user_exists", f"User with email '{email}' already exists.")

    new_user = db.create_user(email, password, full_name, role)
    curr_user = get_current_user()
    db.log_audit(
        curr_user.get("email") if curr_user else None,
        "USER_CREATED",
        f"Created user {email} with role {role}",
        request.remote_addr,
    )
    return jsonify({"ok": True, "user": new_user}), 201


@api_bp.patch("/users/<int:user_id>")
@roles_required("admin")
def update_user(user_id):
    body = request.get_json(silent=True) or {}
    db = services().db
    user = db.get_user_by_id(user_id)
    if not user:
        raise ApiError(404, "not_found", f"User #{user_id} not found.")

    if "is_active" in body:
        db.update_user_status(user_id, bool(body["is_active"]))
    if "password" in body and body["password"]:
        if len(body["password"]) < 8:
            raise ApiError(400, "weak_password", "Password must be at least 8 characters.")
        db.update_user_password(user_id, body["password"])

    curr_user = get_current_user()
    db.log_audit(
        curr_user.get("email") if curr_user else None,
        "USER_UPDATED",
        f"Updated user #{user_id} ({user['email']})",
        request.remote_addr,
    )
    return jsonify({"ok": True, "user": db.get_user_by_id(user_id)})


# --------------------------------------------------------------------------
# Reports Export (CSV & PDF)
# --------------------------------------------------------------------------
@api_bp.get("/analytics/export/csv")
@login_required
def export_csv():
    db = services().db
    incidents = db.list_incidents(limit=1000)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Incident ID",
        "Category",
        "Severity",
        "Status",
        "Source Type",
        "Source Name",
        "Video Timestamp",
        "Detected At (UTC)",
        "Confidence",
        "Summary",
        "Reviewed By",
        "Reviewed At",
        "Notes",
    ])

    for inc in incidents:
        writer.writerow([
            inc["incident_code"],
            inc["category"],
            inc["severity"],
            inc["status"],
            inc["source_type"],
            inc["source_name"],
            inc.get("video_timestamp") or "N/A",
            inc["created_at"],
            f"{round(inc['confidence'] * 100, 1)}%" if inc.get("confidence") is not None else "N/A",
            inc["summary"],
            inc.get("reviewed_by") or "Unassigned",
            inc.get("reviewed_at") or "Pending",
            inc.get("notes") or "",
        ])

    csv_data = output.getvalue()
    filename = f"AlertVision_Incidents_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    return Response(
        csv_data,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@api_bp.get("/analytics/export/pdf")
@login_required
def export_pdf():
    db = services().db
    incidents = db.list_incidents(limit=250)
    summary = db.get_analytics_summary()

    buffer = io.BytesIO()
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

        doc = SimpleDocTemplate(
            buffer,
            pagesize=letter,
            rightMargin=36,
            leftMargin=36,
            topMargin=36,
            bottomMargin=36,
        )

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "ReportTitle",
            parent=styles["Heading1"],
            fontSize=20,
            leading=24,
            textColor=colors.HexColor("#0f172a"),
            alignment=1,
        )
        subtitle_style = ParagraphStyle(
            "ReportSubtitle",
            parent=styles["Normal"],
            fontSize=10,
            textColor=colors.HexColor("#64748b"),
            alignment=1,
        )
        section_style = ParagraphStyle(
            "SectionHeading",
            parent=styles["Heading2"],
            fontSize=13,
            leading=16,
            textColor=colors.HexColor("#1e293b"),
            spaceBefore=10,
            spaceAfter=6,
        )
        body_style = styles["Normal"]
        body_style.fontSize = 9

        story = []

        # Title & Header
        story.append(Paragraph("<b>ALERTVISION 2.0 – INCIDENT SECURITY AUDIT REPORT</b>", title_style))
        story.append(Spacer(1, 4))
        story.append(Paragraph(f"Generated on {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')} | Confidential Surveillance Audit", subtitle_style))
        story.append(Spacer(1, 14))

        # Executive Summary Table
        story.append(Paragraph("<b>1. Executive Telemetry Summary</b>", section_style))
        summary_data = [
            ["Total Incidents", "Critical Alerts", "Pending Review", "Confirmed", "False Alerts", "Resolved"],
            [
                str(summary["total_incidents"]),
                str(summary["critical_alerts"]),
                str(summary["pending_incidents"]),
                str(summary["confirmed_incidents"]),
                str(summary["false_alerts"]),
                str(summary["resolved_incidents"]),
            ],
        ]
        summary_table = Table(summary_data, colWidths=[90] * 6)
        summary_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ]))
        story.append(summary_table)
        story.append(Spacer(1, 14))

        # Incident Log Table
        story.append(Paragraph("<b>2. Incident Records Log</b>", section_style))
        table_data = [["Incident ID", "Category", "Severity", "Status", "Source", "Confidence", "Timestamp"]]
        for inc in incidents[:40]:  # limit for PDF layout
            conf = f"{round(inc['confidence'] * 100)}%" if inc.get("confidence") else "N/A"
            table_data.append([
                inc["incident_code"],
                inc["category"][:22],
                inc["severity"],
                inc["status"],
                inc["source_name"][:20],
                conf,
                inc["created_at"][:19],
            ])

        inc_table = Table(table_data, colWidths=[80, 110, 55, 75, 100, 50, 70])
        inc_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
            ("ALIGN", (0, 0), (-1, -1), "LEFT"),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#f8fafc"), colors.white]),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
        ]))
        story.append(inc_table)

        doc.build(story)
    except (ImportError, ModuleNotFoundError):
        stream_content = (
            b"BT /F1 16 Tf 50 740 Td (ALERTVISION 2.0 - INCIDENT AUDIT REPORT) Tj "
            b"/F1 10 Tf 0 -30 Td (Total Incidents: " + str(summary.get('total_incidents', 0)).encode() +
            b" | Critical: " + str(summary.get('critical_alerts', 0)).encode() +
            b" | Pending: " + str(summary.get('pending_incidents', 0)).encode() +
            b") Tj 0 -20 Td (Generated on: " + datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC').encode() +
            b") Tj ET"
        )
        stream_len = len(stream_content)
        pdf_bytes = (
            b"%PDF-1.4\n"
            b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
            b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n"
            b"4 0 obj << /Length " + str(stream_len).encode() + b" >> stream\n" + stream_content + b"\nendstream\nendobj\n"
            b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n"
            b"xref\n0 6\n0000000000 65535 f \n"
            b"0000000010 00000 n \n0000000060 00000 n \n0000000117 00000 n \n"
            b"0000000228 00000 n \n0000000300 00000 n \n"
            b"trailer << /Size 6 /Root 1 0 R >>\nstartxref\n370\n%%EOF\n"
        )
        buffer.write(pdf_bytes)
    buffer.seek(0)
    filename = f"AlertVision_Report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    return send_file(
        buffer,
        as_attachment=True,
        download_name=filename,
        mimetype="application/pdf",
    )


# ---------------- Day 2 Surveillance Engine & Video Threat Analysis ----------------

@api_bp.post("/surveillance/process_frame")
@roles_required("admin", "security_officer")
def process_surveillance_frame():
    data = request.get_json(silent=True) or {}
    frame_raw = data.get("frame")
    if not frame_raw:
        raise ApiError(400, "invalid_input", "Frame data is required.")

    svc = services()
    active_profile = svc.db.get_active_profile()
    result = svc.engine.process_frame(frame_raw, profile=active_profile)

    # Record detected threats into incidents database and AlertLog
    recorded_threats = []
    if result.get("ok") and result.get("threats"):
        for t in result["threats"]:
            inc = svc.db.create_incident({
                "category": t["category"],
                "severity": t["severity"],
                "summary": t["summary"],
                "confidence": t.get("confidence", 0.85),
                "source_name": "Optical Sensor 01",
                "source_type": "live_camera",
            })
            svc.alerts.record()
            recorded_threats.append(inc)

    return jsonify({
        "ok": True,
        "latency_ms": result.get("latency_ms", 0.0),
        "detections": result.get("detections", []),
        "threats": recorded_threats or result.get("threats", []),
        "count": result.get("count", 0),
    })


@api_bp.post("/analysis/process")
@roles_required("admin", "security_officer")
def process_analysis_video():
    svc = services()
    active_profile = svc.db.get_active_profile()

    video_file = request.files.get("video_file")
    video_path = None
    options = {}

    if request.is_json:
        req_json = request.get_json() or {}
        video_path = req_json.get("video_path")
        options = req_json.get("options", {})
    elif video_file:
        analysis_dir = Path(current_app.config["DATA_DIR"]) / "analysis"
        analysis_dir.mkdir(parents=True, exist_ok=True)
        filename = f"surveillance_{int(time.time())}_{video_file.filename or 'clip.mp4'}"
        save_path = analysis_dir / filename
        video_file.save(str(save_path))
        video_path = str(save_path)

        options = {
            "fall_detection": request.form.get("fall_detection") == "true",
            "vehicle_collision": request.form.get("vehicle_collision") == "true",
            "fight_detection": request.form.get("fight_detection") == "true",
            "restricted_zone": request.form.get("restricted_zone") == "true",
        }

    if not video_path:
        for candidate in [
            Path(current_app.config["DATA_DIR"]) / "kth" / "videos" / "walking" / "person01_walking_d1_uncomp.avi",
            Path(__file__).resolve().parent.parent.parent / "data" / "kth" / "videos" / "walking" / "person01_walking_d1_uncomp.avi",
        ]:
            if candidate.exists():
                video_path = str(candidate)
                break

    if not video_path:
        raise ApiError(400, "invalid_input", "Video file or valid video_path is required.")

    analysis_result = svc.engine.process_video_file(video_path, profile=active_profile, options=options)

    persisted_incidents = []
    for inc in analysis_result.get("incidents", []):
        record = svc.db.create_incident({
            "category": inc["category"],
            "severity": inc["severity"],
            "summary": inc["summary"],
            "confidence": inc.get("confidence", 0.85),
            "video_timestamp": inc.get("timestamp_str"),
            "source_name": inc.get("source_name", Path(video_path).name),
            "source_type": "recorded_video",
        })
        svc.alerts.record()
        persisted_incidents.append(record)

    return jsonify({
        "ok": True,
        "filename": analysis_result.get("filename"),
        "duration_seconds": analysis_result.get("duration_seconds"),
        "frames_processed": analysis_result.get("frames_processed"),
        "incidents": persisted_incidents or analysis_result.get("incidents", []),
    })


@api_bp.get("/surveillance/status")
@login_required
def surveillance_status():
    svc = services()
    camera_stat = svc.camera.status()
    active_profile = svc.db.get_active_profile()
    return jsonify({
        "ok": True,
        "camera": camera_stat,
        "active_profile": active_profile,
        "engine": {
            "status": "ready",
            "model": svc.engine.model_name,
            "imgsz": svc.engine.imgsz,
            "last_latency_ms": svc.engine.last_latency_ms,
        },
    })

