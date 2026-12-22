from __future__ import annotations

import signal
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from app import worker


class _FakeConnection:
    def execute(self, _statement):
        return None


class _FakeEngine:
    def __init__(self):
        self.disposed = False

    def connect(self):
        return nullcontext(_FakeConnection())

    def dispose(self):
        self.disposed = True


@pytest.mark.parametrize("stop_signal", [signal.SIGTERM, signal.SIGINT])
def test_worker_main_stops_cleanly_on_process_signal(monkeypatch, stop_signal):
    registered_handlers = {}
    engine = _FakeEngine()
    settings = SimpleNamespace(
        database_url="postgresql+psycopg://test",
        log_level="INFO",
        worker_poll_seconds=0.01,
        job_lease_seconds=60,
        job_heartbeat_seconds=15,
    )

    monkeypatch.setattr(worker, "get_settings", lambda: settings)
    monkeypatch.setattr(worker, "build_engine", lambda _url: engine)
    monkeypatch.setattr(worker, "build_session_factory", lambda _engine: object())
    monkeypatch.setattr(worker.logging, "basicConfig", lambda **_kwargs: None)
    monkeypatch.setattr(
        worker.signal,
        "signal",
        lambda signal_number, handler: registered_handlers.__setitem__(signal_number, handler),
    )

    def request_shutdown(*_args, **_kwargs):
        registered_handlers[stop_signal](stop_signal, None)
        return False

    monkeypatch.setattr(worker, "run_once", request_shutdown)

    worker.main()

    assert signal.SIGTERM in registered_handlers
    assert signal.SIGINT in registered_handlers
    assert engine.disposed is True
