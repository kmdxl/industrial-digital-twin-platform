# Database migrations

Production migrations must run with `IDTP_MIGRATION_DATABASE_URL` using the `app_migrator` login. `migrations/env.py` switches to the non-login `app_owner` role before applying DDL. The API and worker must use `app_runtime` only.

Do not use `Base.metadata.create_all()` in production. It is reserved for SQLite test fixtures and the explicit local-development command.
