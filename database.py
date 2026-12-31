"""SQLite persistence for the community safety course prototype.

The database stores consent metadata, face feature vectors, minimal recognition
events and audit records.  Original images are never stored by these helpers.
"""

from __future__ import annotations

import csv
import io
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"

try:
    from dotenv import load_dotenv  # type: ignore

    load_dotenv(ROOT / ".env")
except Exception:
    # python-dotenv is optional for the minimal mock test environment.
    pass

_configured_db_path = Path(os.getenv("FACE_DB_PATH", str(DATA_DIR / "community.db")))
DB_PATH = _configured_db_path if _configured_db_path.is_absolute() else ROOT / _configured_db_path
DEFAULT_RETENTION_DAYS = 7


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


@contextmanager
def connect(db_path: str | Path | None = None):
    path = Path(db_path or DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(db_path: str | Path | None = None) -> None:
    """Create all tables and initialize safe defaults."""

    with connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS residents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                building_unit TEXT NOT NULL,
                contact TEXT NOT NULL,
                consent_text_version TEXT NOT NULL DEFAULT 'v1',
                consent_at TEXT NOT NULL,
                consent_revoked_at TEXT,
                consent_status TEXT NOT NULL DEFAULT 'active',
                template_json TEXT,
                template_count INTEGER NOT NULL DEFAULT 0,
                source TEXT NOT NULL DEFAULT 'user',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS recognition_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                resident_id INTEGER,
                status TEXT NOT NULL,
                similarity REAL,
                threshold REAL NOT NULL,
                processing_ms REAL NOT NULL DEFAULT 0,
                mode TEXT NOT NULL,
                input_type TEXT NOT NULL,
                face_count INTEGER NOT NULL DEFAULT 0,
                quality REAL,
                saved_image_path TEXT,
                reviewer_status TEXT NOT NULL DEFAULT 'pending',
                reviewer_note TEXT,
                reviewed_by TEXT,
                reviewed_at TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY(resident_id) REFERENCES residents(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor_username TEXT NOT NULL,
                actor_role TEXT NOT NULL,
                action TEXT NOT NULL,
                target_type TEXT,
                target_id TEXT,
                detail TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS fairness_cases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_label TEXT NOT NULL,
                expected_label TEXT NOT NULL,
                predicted_label TEXT NOT NULL,
                score REAL,
                source TEXT NOT NULL DEFAULT 'manual',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )
        conn.execute(
            "INSERT OR IGNORE INTO settings(key, value) VALUES('retention_days', ?)",
            (str(DEFAULT_RETENTION_DAYS),),
        )
        conn.execute(
            "INSERT OR IGNORE INTO settings(key, value) VALUES('match_threshold', ?)",
            ("0.363" ,),
        )


def get_setting(key: str, default: str | None = None, db_path: str | Path | None = None) -> str | None:
    with connect(db_path) as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value: str | int | float, db_path: str | Path | None = None) -> None:
    with connect(db_path) as conn:
        conn.execute(
            "INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(value)),
        )


def _serialize_vector(vector: Iterable[float] | None) -> str | None:
    return json.dumps([float(item) for item in vector], ensure_ascii=False) if vector is not None else None


def deserialize_vector(value: str | None) -> list[float] | None:
    if not value:
        return None
    try:
        items = json.loads(value)
        return [float(item) for item in items]
    except (TypeError, ValueError, json.JSONDecodeError):
        return None


def add_resident(
    *,
    name: str,
    building_unit: str,
    contact: str,
    template: Iterable[float],
    template_count: int,
    source: str = "user",
    consent_text_version: str = "v1",
    db_path: str | Path | None = None,
) -> int:
    now = utc_now()
    with connect(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO residents(
                name, building_unit, contact, consent_text_version, consent_at,
                consent_status, template_json, template_count, source, created_at, updated_at
            ) VALUES(?, ?, ?, ?, ?, 'active', ?, ?, ?, ?, ?)
            """,
            (name.strip(), building_unit.strip(), contact.strip(), consent_text_version, now,
             _serialize_vector(template), int(template_count), source, now, now),
        )
        return int(cursor.lastrowid)


def get_residents(active_only: bool = False, db_path: str | Path | None = None) -> list[dict[str, Any]]:
    clause = " WHERE consent_status = 'active'" if active_only else ""
    with connect(db_path) as conn:
        rows = conn.execute(f"SELECT * FROM residents{clause} ORDER BY id DESC").fetchall()
    result = []
    for row in rows:
        item = _row_to_dict(row)
        item["template"] = deserialize_vector(item.pop("template_json", None))
        result.append(item)
    return result


def get_resident(resident_id: int, db_path: str | Path | None = None) -> dict[str, Any] | None:
    with connect(db_path) as conn:
        row = conn.execute("SELECT * FROM residents WHERE id = ?", (resident_id,)).fetchone()
    item = _row_to_dict(row)
    if item:
        item["template"] = deserialize_vector(item.pop("template_json", None))
    return item


def revoke_resident(resident_id: int, db_path: str | Path | None = None) -> bool:
    with connect(db_path) as conn:
        cursor = conn.execute(
            "UPDATE residents SET consent_status='revoked', consent_revoked_at=?, template_json=NULL, template_count=0, updated_at=? WHERE id=?",
            (utc_now(), utc_now(), resident_id),
        )
    return cursor.rowcount > 0


def delete_resident(resident_id: int, db_path: str | Path | None = None) -> bool:
    with connect(db_path) as conn:
        cursor = conn.execute("DELETE FROM residents WHERE id = ?", (resident_id,))
    return cursor.rowcount > 0


def insert_event(
    *,
    resident_id: int | None,
    status: str,
    similarity: float | None,
    threshold: float,
    processing_ms: float,
    mode: str,
    input_type: str,
    face_count: int,
    quality: float | None,
    saved_image_path: str | None = None,
    db_path: str | Path | None = None,
) -> int:
    with connect(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO recognition_events(
                resident_id,status,similarity,threshold,processing_ms,mode,input_type,
                face_count,quality,saved_image_path,created_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
            """,
            (resident_id, status, similarity, threshold, processing_ms, mode, input_type,
             face_count, quality, saved_image_path, utc_now()),
        )
        return int(cursor.lastrowid)


def get_events(limit: int = 200, pending_only: bool = False, db_path: str | Path | None = None) -> list[dict[str, Any]]:
    clause = " WHERE reviewer_status='pending'" if pending_only else ""
    with connect(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT e.*, r.name AS resident_name, r.building_unit
            FROM recognition_events e
            LEFT JOIN residents r ON r.id=e.resident_id
            {clause}
            ORDER BY e.id DESC LIMIT ?
            """, (limit,),
        ).fetchall()
    return [_row_to_dict(row) for row in rows]


def review_event(event_id: int, reviewer_status: str, reviewer_username: str, note: str = "", db_path: str | Path | None = None) -> bool:
    with connect(db_path) as conn:
        cursor = conn.execute(
            "UPDATE recognition_events SET reviewer_status=?, reviewed_by=?, reviewed_at=?, reviewer_note=? WHERE id=?",
            (reviewer_status, reviewer_username, utc_now(), note.strip(), event_id),
        )
    return cursor.rowcount > 0


def set_event_saved_image(event_id: int, saved_image_path: str, db_path: str | Path | None = None) -> bool:
    with connect(db_path) as conn:
        cursor = conn.execute("UPDATE recognition_events SET saved_image_path=? WHERE id=?", (saved_image_path, event_id))
    return cursor.rowcount > 0


def insert_audit(
    *,
    actor_username: str,
    actor_role: str,
    action: str,
    target_type: str | None = None,
    target_id: str | int | None = None,
    detail: str = "",
    db_path: str | Path | None = None,
) -> int:
    with connect(db_path) as conn:
        cursor = conn.execute(
            "INSERT INTO audit_logs(actor_username,actor_role,action,target_type,target_id,detail,created_at) VALUES(?,?,?,?,?,?,?)",
            (actor_username, actor_role, action, target_type, str(target_id) if target_id is not None else None, detail, utc_now()),
        )
        return int(cursor.lastrowid)


def get_audit_logs(limit: int = 500, db_path: str | Path | None = None) -> list[dict[str, Any]]:
    with connect(db_path) as conn:
        rows = conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [_row_to_dict(row) for row in rows]


def export_audit_csv(db_path: str | Path | None = None) -> str:
    rows = get_audit_logs(limit=10000, db_path=db_path)
    output = io.StringIO()
    fields = ["id", "actor_username", "actor_role", "action", "target_type", "target_id", "detail", "created_at"]
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def add_fairness_case(group_label: str, expected_label: str, predicted_label: str, score: float | None, source: str = "manual", db_path: str | Path | None = None) -> int:
    with connect(db_path) as conn:
        cursor = conn.execute(
            "INSERT INTO fairness_cases(group_label,expected_label,predicted_label,score,source,created_at) VALUES(?,?,?,?,?,?)",
            (group_label.strip(), expected_label, predicted_label, score, source, utc_now()),
        )
        return int(cursor.lastrowid)


def get_fairness_cases(db_path: str | Path | None = None) -> list[dict[str, Any]]:
    with connect(db_path) as conn:
        rows = conn.execute("SELECT * FROM fairness_cases ORDER BY id DESC").fetchall()
    return [_row_to_dict(row) for row in rows]


def clear_fairness_cases(db_path: str | Path | None = None) -> None:
    with connect(db_path) as conn:
        conn.execute("DELETE FROM fairness_cases")


def cleanup_expired_data(retention_days: int = DEFAULT_RETENTION_DAYS, db_path: str | Path | None = None) -> dict[str, int]:
    """Delete old feature vectors and recognition events while preserving consent metadata."""

    cutoff = (datetime.now(timezone.utc) - timedelta(days=int(retention_days))).replace(microsecond=0).isoformat()
    with connect(db_path) as conn:
        resident_cursor = conn.execute(
            "UPDATE residents SET template_json=NULL, template_count=0, updated_at=? WHERE updated_at < ? AND template_json IS NOT NULL",
            (utc_now(), cutoff),
        )
        event_cursor = conn.execute("DELETE FROM recognition_events WHERE created_at < ?", (cutoff,))
    return {"features": resident_cursor.rowcount, "events": event_cursor.rowcount}


def dashboard_counts(db_path: str | Path | None = None) -> dict[str, int]:
    today = datetime.now(timezone.utc).date().isoformat()
    with connect(db_path) as conn:
        residents = conn.execute("SELECT COUNT(*) FROM residents WHERE consent_status='active' AND template_json IS NOT NULL").fetchone()[0]
        recognitions = conn.execute("SELECT COUNT(*) FROM recognition_events WHERE substr(created_at,1,10)=?", (today,)).fetchone()[0]
        pending = conn.execute("SELECT COUNT(*) FROM recognition_events WHERE reviewer_status='pending' AND status IN ('unknown','unconfirmed')").fetchone()[0]
    return {"residents": int(residents), "recognitions_today": int(recognitions), "pending_reviews": int(pending)}

