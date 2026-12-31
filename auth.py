"""Simple local credentials for a classroom demonstration.

The demo accounts are intentionally local and are not suitable for production
access control.  Passwords are stored as PBKDF2 hashes in this module only for
the course prototype.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass


ROLE_LABELS = {
    "admin": "管理员",
    "security": "安保人员",
    "auditor": "审计人员",
}


@dataclass(frozen=True)
class User:
    username: str
    role: str
    display_name: str

    @property
    def role_label(self) -> str:
        return ROLE_LABELS.get(self.role, self.role)


def _hash_password(password: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000).hex()


def _make_record(password: str) -> tuple[str, str]:
    salt = secrets.token_bytes(16)
    return salt.hex(), _hash_password(password, salt)


# Credentials are documented in README for the local classroom demo.
_ADMIN_SALT, _ADMIN_HASH = _make_record("admin123")
_SECURITY_SALT, _SECURITY_HASH = _make_record("security123")
_AUDITOR_SALT, _AUDITOR_HASH = _make_record("auditor123")

USERS = {
    "admin": (User("admin", "admin", "课程管理员"), _ADMIN_SALT, _ADMIN_HASH),
    "security": (User("security", "security", "值班安保"), _SECURITY_SALT, _SECURITY_HASH),
    "auditor": (User("auditor", "auditor", "课程审计员"), _AUDITOR_SALT, _AUDITOR_HASH),
}


def authenticate(username: str, password: str) -> User | None:
    record = USERS.get(username.strip().lower())
    if not record:
        return None
    user, salt_hex, expected = record
    actual = _hash_password(password, bytes.fromhex(salt_hex))
    return user if hmac.compare_digest(actual, expected) else None


def can(user: User | None, permission: str) -> bool:
    if user is None:
        return False
    permissions = {
        "admin": {"register", "delete", "withdraw", "threshold", "recognize", "review", "audit", "fairness", "cleanup"},
        "security": {"recognize", "review"},
        "auditor": {"audit"},
    }
    return permission in permissions.get(user.role, set())


def demo_credentials() -> list[tuple[str, str, str]]:
    return [
        ("admin", "admin123", "管理员，可登记和删除居民、调整阈值"),
        ("security", "security123", "安保人员，可识别和人工复核"),
        ("auditor", "auditor123", "审计人员，只查看日志和公平性数据"),
    ]

