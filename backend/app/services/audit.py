from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import AuditEvent
from app.security import sanitize_metadata


def record_event(
    db: Session,
    *,
    organization_id: str,
    event_type: str,
    outcome: str,
    actor_user_id: str | None = None,
    factory_id: str | None = None,
    source_ip: str | None = None,
    metadata: dict | None = None,
) -> AuditEvent:
    event = AuditEvent(
        organization_id=organization_id,
        factory_id=factory_id,
        actor_user_id=actor_user_id,
        event_type=event_type,
        outcome=outcome,
        source_ip=source_ip,
        metadata_json=sanitize_metadata(metadata or {}),
    )
    db.add(event)
    db.flush()
    return event
