import json
from flask import request, session
from extensions import db
from models.admin import AuditLog


def log_action(
    action: str,
    entity_type: str,
    entity_id: int | None = None,
    details: dict | None = None,
    admin_id: int | None = None,
) -> AuditLog:
    """Record an audit log entry inside the current DB session (caller commits)."""
    resolved_admin_id = admin_id if admin_id is not None else session.get("admin_id")
    ip_addr = None
    try:
        ip_addr = request.remote_addr
    except RuntimeError:
        pass

    entry = AuditLog(
        admin_id=resolved_admin_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details_json=json.dumps(details, default=str) if details else None,
        ip_address=ip_addr,
    )
    db.session.add(entry)
    return entry
