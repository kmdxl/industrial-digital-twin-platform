from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

PASSWORD_HASHER = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2, hash_len=32, salt_len=16)
DUMMY_PASSWORD_HASH = PASSWORD_HASHER.hash("idtp-not-a-real-user-dummy-password")

FORBIDDEN_METADATA_KEYS = {
    "password", "password_hash", "temporary_password", "token", "setup_token",
    "access_token", "refresh_token", "session", "session_id", "raw_session",
    "csrf", "csrf_token", "authorization", "secret", "secret_key",
    "private_key", "recovery_key", "api_key", "cookie", "set_cookie",
}
COMMON_PASSWORDS = {
    "password1234", "password123456", "123456789012", "qwerty123456", "admin1234567",
    "letmein123456", "welcome123456", "changeme12345", "iloveyou12345", "passwordpassword",
    "1234567890123", "qwertyuiop123", "administrator", "adminadmin123", "welcome1234567",
    "football123456", "monkey1234567", "sunshine12345", "princess123456", "dragon1234567",
    "passw0rd12345", "p@ssword12345", "abc123abc123", "111111111111", "000000000000",
    "123123123123", "654321654321", "qazwsxedc123", "zaq12wsx1234", "iloveyou123456",
    "trustnoone123", "whatever12345", "baseball123456", "superman123456", "starwars123456",
    "mypass1234567", "changeme123456", "letmeinplease1", "hellohello1234", "testtest123456",
    "password!2345", "Password123456", "Qwerty123456", "Admin12345678", "Welcome123456",
    "مرحبا123456789", "كلمةالسر123456", "سوريا12345678", "دمشق12345678",
}


def hash_password(password: str) -> str:
    return PASSWORD_HASHER.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return PASSWORD_HASHER.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def validate_password_policy(password: str) -> None:
    if len(password) < 12:
        raise ValueError("Password must be at least 12 characters long.")
    if password.casefold() in COMMON_PASSWORDS:
        raise ValueError("Choose a less common password.")


def new_secret(byte_count: int = 32) -> str:
    return secrets.token_urlsafe(byte_count)


def sha256_digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def keyed_digest(value: str, pepper: str) -> str:
    return hmac.new(pepper.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()


def sanitize_metadata(value: Any) -> Any:
    if isinstance(value, dict):
        cleaned = {}
        for key, item in value.items():
            normalized = str(key).casefold().replace("-", "_").replace(" ", "_")
            sensitive = normalized in FORBIDDEN_METADATA_KEYS or any(
                part in {"password", "token", "secret", "csrf", "cookie", "authorization"}
                for part in normalized.split("_")
            )
            cleaned[str(key)] = "[REDACTED]" if sensitive else sanitize_metadata(item)
        return cleaned
    if isinstance(value, list):
        return [sanitize_metadata(item) for item in value]
    if isinstance(value, tuple):
        return [sanitize_metadata(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)
