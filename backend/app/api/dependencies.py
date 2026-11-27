from __future__ import annotations

from collections.abc import Generator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.config import Settings
from app.services.auth import AuthContext, current_context


def get_db(request: Request) -> Generator[Session, None, None]:
    factory = request.app.state.session_factory
    db = factory()
    try:
        yield db
    finally:
        db.close()


def get_context(request: Request, db: Annotated[Session, Depends(get_db)]) -> AuthContext:
    settings: Settings = request.app.state.settings
    return current_context(request, db, settings)
