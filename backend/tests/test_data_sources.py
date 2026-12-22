from __future__ import annotations

from uuid import uuid4

from conftest import bootstrap_admin, create_factory, sign_in
import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.models import DataSource, Organization, User, utc_now


def _data_source(
    *,
    organization_id: str,
    factory_id: str,
    uploaded_by_user_id: str,
    storage_key: str | None = None,
    sha256: str | None = None,
    size_bytes: int = 128,
    file_format: str = "csv",
) -> DataSource:
    return DataSource(
        id=str(uuid4()),
        organization_id=organization_id,
        factory_id=factory_id,
        uploaded_by_user_id=uploaded_by_user_id,
        storage_key=storage_key or uuid4().hex,
        sha256=sha256 or "a" * 64,
        size_bytes=size_bytes,
        file_format=file_format,
        uploaded_at=utc_now(),
    )


def test_data_source_metadata_persists_file_identity_without_filename_or_path(system) -> None:
    bootstrap_admin(system)
    token = sign_in(system)
    factory_id = create_factory(system, token)

    source = _data_source(
        organization_id=system.organization_id,
        factory_id=factory_id,
        uploaded_by_user_id=system.admin_id,
    )
    with system.session_factory() as db:
        db.add(source)
        db.commit()
        loaded = db.scalar(select(DataSource).where(DataSource.id == source.id))

    assert loaded is not None
    assert loaded.storage_key == source.storage_key
    assert loaded.sha256 == "a" * 64
    assert loaded.size_bytes == 128
    assert loaded.file_format == "csv"
    assert loaded.uploaded_by_user_id == system.admin_id
    assert not hasattr(loaded, "filename")
    assert not hasattr(loaded, "filesystem_path")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("storage_key", "g" * 32),
        ("sha256", "g" * 64),
        ("file_format", "pdf"),
        ("size_bytes", 0),
    ],
)
def test_data_source_rejects_invalid_object_metadata(system, field: str, value) -> None:
    bootstrap_admin(system)
    token = system.client.post(
        "/api/v1/auth/login",
        json={
            "organization_slug": "north-plant",
            "email": "admin@example.test",
            "password": "A-Strong-Admin-Pass-2026",
        },
    ).json()["csrf_token"]
    factory_id = create_factory(system, token)
    kwargs = {
        "organization_id": system.organization_id,
        "factory_id": factory_id,
        "uploaded_by_user_id": system.admin_id,
    }
    kwargs[field] = value
    source = _data_source(**kwargs)

    with system.session_factory() as db:
        db.add(source)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_data_source_uploader_must_belong_to_same_organization(system) -> None:
    bootstrap_admin(system)
    token = system.client.post(
        "/api/v1/auth/login",
        json={
            "organization_slug": "north-plant",
            "email": "admin@example.test",
            "password": "A-Strong-Admin-Pass-2026",
        },
    ).json()["csrf_token"]
    factory_id = create_factory(system, token)

    other_org = Organization(
        name="Other Organization",
        slug=f"other-{uuid4().hex[:10]}",
    )
    other_user = User(
        organization_id=other_org.id,
        email=f"other-{uuid4().hex[:10]}@example.test",
        full_name="Other User",
        password_hash="test-hash",
    )
    with system.session_factory() as db:
        db.add(other_org)
        db.flush()
        other_user.organization_id = other_org.id
        db.add(other_user)
        db.flush()
        source = _data_source(
            organization_id=system.organization_id,
            factory_id=factory_id,
            uploaded_by_user_id=other_user.id,
        )
        db.add(source)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_data_source_metadata_is_append_only(system) -> None:
    bootstrap_admin(system)
    token = system.client.post(
        "/api/v1/auth/login",
        json={
            "organization_slug": "north-plant",
            "email": "admin@example.test",
            "password": "A-Strong-Admin-Pass-2026",
        },
    ).json()["csrf_token"]
    factory_id = create_factory(system, token)
    source = _data_source(
        organization_id=system.organization_id,
        factory_id=factory_id,
        uploaded_by_user_id=system.admin_id,
    )
    source_id = source.id
    with system.session_factory() as db:
        db.add(source)
        db.commit()
        with pytest.raises(IntegrityError):
            db.execute(update(DataSource).where(DataSource.id == source_id).values(size_bytes=256))
            db.commit()
        db.rollback()

    with system.session_factory() as db:
        stored_source = db.get(DataSource, source_id)
        assert stored_source is not None
        with pytest.raises(IntegrityError):
            db.delete(stored_source)
            db.commit()
        db.rollback()
