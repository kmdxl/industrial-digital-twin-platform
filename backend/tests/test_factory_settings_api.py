"""Factory language and unit-profile API, authorization, and audit tests."""
from __future__ import annotations

from uuid import uuid4

from conftest import bootstrap_admin, create_factory, csrf_headers, insert_user, sign_in
from sqlalchemy import select

from app.models import AuditEvent, Factory, Organization, User


def test_admin_must_supply_factory_language_and_unit_system_on_creation(system):
    bootstrap_admin(system)
    csrf = sign_in(system)
    missing = system.client.post(
        "/api/v1/admin/factories",
        headers=csrf_headers(csrf),
        json={"name": "Missing Profile Factory", "timezone": "Europe/Istanbul"},
    )
    assert missing.status_code == 422

    created = system.client.post(
        "/api/v1/admin/factories",
        headers=csrf_headers(csrf),
        json={
            "name": "Explicit Profile Factory",
            "timezone": "Europe/Istanbul",
            "language": "en",
            "unit_system": "imperial",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["language"] == "en"
    assert created.json()["unit_system"] == "imperial"
    with system.session_factory() as db:
        event = db.scalar(
            select(AuditEvent).where(
                AuditEvent.organization_id == system.organization_id,
                AuditEvent.factory_id == created.json()["id"],
                AuditEvent.event_type == "organization.factory_created",
            )
        )
        assert event is not None
        assert event.metadata_json["language"] == "en"
        assert event.metadata_json["unit_system"] == "imperial"


def test_admin_can_list_and_update_only_organization_factory_presentation_settings(system):
    bootstrap_admin(system)
    csrf = sign_in(system)
    factory_id = create_factory(system, csrf)

    listed = system.client.get("/api/v1/admin/factories")
    assert listed.status_code == 200, listed.text
    assert [item["id"] for item in listed.json()["items"]] == [factory_id]

    updated = system.client.put(
        f"/api/v1/admin/factories/{factory_id}/settings",
        headers=csrf_headers(csrf),
        json={"language": "en", "unit_system": "imperial"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["language"] == "en"
    assert updated.json()["unit_system"] == "imperial"

    denied = system.client.get(f"/api/v1/factories/{factory_id}")
    assert denied.status_code == 404

    invalid = system.client.put(
        f"/api/v1/admin/factories/{factory_id}/settings",
        headers=csrf_headers(csrf),
        json={"language": "fr", "unit_system": "si"},
    )
    assert invalid.status_code == 422
    with system.session_factory() as db:
        factory = db.get(Factory, factory_id)
        assert factory is not None
        assert (factory.language, factory.unit_system) == ("en", "imperial")
        assert factory.timezone == "Europe/Istanbul"
        assert factory.is_demo is False
        event = db.scalar(
            select(AuditEvent)
            .where(
                AuditEvent.organization_id == system.organization_id,
                AuditEvent.factory_id == factory_id,
                AuditEvent.event_type == "organization.factory_settings_updated",
            )
            .order_by(AuditEvent.occurred_at.desc())
        )
        assert event is not None
        assert event.metadata_json == {
            "language_from": "ar",
            "language_to": "en",
            "unit_system_from": "metric",
            "unit_system_to": "imperial",
        }
        before_count = db.scalar(
            select(AuditEvent.id).where(
                AuditEvent.organization_id == system.organization_id,
                AuditEvent.factory_id == factory_id,
                AuditEvent.event_type == "organization.factory_settings_updated",
            )
        )
    no_op = system.client.put(
        f"/api/v1/admin/factories/{factory_id}/settings",
        headers=csrf_headers(csrf),
        json={"language": "en", "unit_system": "imperial"},
    )
    assert no_op.status_code == 200
    with system.session_factory() as db:
        after_count = db.scalar(
            select(AuditEvent.id).where(
                AuditEvent.organization_id == system.organization_id,
                AuditEvent.factory_id == factory_id,
                AuditEvent.event_type == "organization.factory_settings_updated",
            )
        )
        assert after_count == before_count


def test_factory_member_can_read_profile_but_cannot_manage_organization_settings(system):
    bootstrap_admin(system)
    admin_csrf = sign_in(system)
    factory_id = create_factory(system, admin_csrf)
    user = insert_user(
        system,
        org_id=system.organization_id,
        email="factory-settings-manager@example.test",
        name="Factory Settings Manager",
    )
    with system.session_factory() as db:
        stored_user = db.get(User, user.id)
        assert stored_user is not None
        stored_user.must_change_password = False
        db.commit()

    assigned = system.client.post(
        f"/api/v1/admin/users/{user.id}/factory-memberships",
        headers=csrf_headers(admin_csrf),
        json={"factory_id": factory_id, "role": "Factory Manager"},
    )
    assert assigned.status_code == 201, assigned.text

    system.client.cookies.clear()
    manager_csrf = sign_in(
        system,
        email="factory-settings-manager@example.test",
        password="Temporary-Password-2026",
    )
    member_read = system.client.get(f"/api/v1/factories/{factory_id}")
    assert member_read.status_code == 200, member_read.text
    assert member_read.json()["language"] == "ar"
    assert member_read.json()["unit_system"] == "metric"

    denied_list = system.client.get("/api/v1/admin/factories")
    assert denied_list.status_code == 403
    denied_update = system.client.put(
        f"/api/v1/admin/factories/{factory_id}/settings",
        headers=csrf_headers(manager_csrf),
        json={"language": "en", "unit_system": "imperial"},
    )
    assert denied_update.status_code == 403


def test_admin_cannot_change_another_organizations_factory_settings(system):
    bootstrap_admin(system)
    csrf = sign_in(system)
    with system.session_factory() as db:
        other = Organization(
            name="Other Factory Settings Org",
            slug=f"other-settings-{uuid4().hex[:10]}",
        )
        db.add(other)
        db.flush()
        foreign_factory = Factory(
            organization_id=other.id,
            name="Foreign Factory",
            timezone="Europe/Berlin",
            language="en",
            unit_system="imperial",
        )
        db.add(foreign_factory)
        db.commit()
        foreign_id = foreign_factory.id

    response = system.client.put(
        f"/api/v1/admin/factories/{foreign_id}/settings",
        headers=csrf_headers(csrf),
        json={"language": "ar", "unit_system": "metric"},
    )
    assert response.status_code == 404


def test_only_explicit_admin_factory_creation_marks_a_factory_as_demo(system):
    bootstrap_admin(system)
    csrf = sign_in(system)
    response = system.client.post(
        "/api/v1/admin/factories",
        headers=csrf_headers(csrf),
        json={
            "name": "Synthetic Demo Factory",
            "timezone": "Europe/Istanbul",
            "language": "ar",
            "unit_system": "metric",
            "is_demo": True,
        },
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    assert payload["is_demo"] is True

    with system.session_factory() as db:
        factory = db.get(Factory, payload["id"])
        assert factory is not None and factory.is_demo is True
        event = db.scalar(
            select(AuditEvent).where(
                AuditEvent.organization_id == system.organization_id,
                AuditEvent.factory_id == factory.id,
                AuditEvent.event_type == "organization.factory_created",
            )
        )
        assert event is not None
        assert event.metadata_json["is_demo"] is True
