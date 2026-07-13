import json
import re
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from src.models.session import ensure_session_fields
from src.core.config import DEFAULT_SESSION_DB_PATH
from src.core.version import STATE_SCHEMA_VERSION


CURRENT_SUPPORTED_SCHEMA = STATE_SCHEMA_VERSION
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SESSION_DB = DEFAULT_SESSION_DB_PATH
_RUNTIME_KEYS = {"compiled_graph", "graph", "client", "llm_client", "embedding_client"}
_SECRET_KEY = re.compile(r"(?:api[_-]?key|access[_-]?token|secret|password)$", re.I)
_SECRET_LINE = re.compile(r"(?im)^([A-Z][A-Z0-9_]*(?:API_KEY|TOKEN|SECRET|PASSWORD)\s*[:=]\s*).*$")


def _db_path(db_path: str | Path | None) -> Path:
    return Path(db_path).resolve() if db_path is not None else DEFAULT_SESSION_DB.resolve()


def _connect(db_path: str | Path | None) -> sqlite3.Connection:
    path = _db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    return connection


def init_session_store(db_path: str | Path | None = None) -> Path:
    path = _db_path(db_path)
    with _connect(path) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                latest_run_id TEXT NOT NULL,
                turn_index INTEGER NOT NULL,
                schema_version TEXT NOT NULL,
                state_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
    return path


def _is_dotenv_source(value: Any) -> bool:
    source = str(value or "").replace("\\", "/").casefold()
    return source.rsplit("/", 1)[-1] == ".env"


def _json_safe(value: Any, *, parent: dict[str, Any] | None = None) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        if isinstance(value, str):
            return _SECRET_LINE.sub(r"\1[REDACTED]", value)
        return value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        dotenv = _is_dotenv_source(value.get("source")) or _is_dotenv_source(
            value.get("parameters", {}).get("file_path") if isinstance(value.get("parameters"), dict) else None
        )
        result: dict[str, Any] = {}
        for key, item in value.items():
            key_text = str(key)
            if key_text in _RUNTIME_KEYS or callable(item):
                continue
            if _SECRET_KEY.search(key_text):
                result[key_text] = "[REDACTED]"
            elif dotenv and key_text == "content":
                result[key_text] = "[REDACTED .env content]"
            else:
                result[key_text] = _json_safe(item, parent=value)
        return result
    if isinstance(value, (list, tuple)):
        return [_json_safe(item, parent=parent) for item in value if not callable(item)]
    raise TypeError(f"State contains unsupported value: {type(value).__name__}")


def _schema_tuple(version: str) -> tuple[int, ...]:
    try:
        return tuple(int(part) for part in version.split("."))
    except ValueError as exc:
        raise ValueError(f"Invalid schema_version: {version!r}") from exc


def _check_schema(version: str) -> None:
    if _schema_tuple(version) > _schema_tuple(CURRENT_SUPPORTED_SCHEMA):
        raise ValueError(
            f"Unsupported future schema_version {version}; maximum supported is {CURRENT_SUPPORTED_SCHEMA}"
        )


def save_session_state(state: dict[str, Any], db_path: str | Path | None = None) -> None:
    session_id = str(state.get("session_id", "")).strip()
    run_id = str(state.get("run_id", "")).strip()
    if not session_id or not run_id:
        raise ValueError("State requires non-empty session_id and run_id")
    schema_version = str(state.get("schema_version", CURRENT_SUPPORTED_SCHEMA))
    _check_schema(schema_version)
    safe_state = _json_safe(state)
    state_json = json.dumps(safe_state, ensure_ascii=False, separators=(",", ":"))
    now = datetime.now(timezone.utc).isoformat()
    init_session_store(db_path)
    with _connect(db_path) as connection:
        connection.execute(
            """
            INSERT INTO sessions (
                session_id, latest_run_id, turn_index, schema_version, state_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                latest_run_id=excluded.latest_run_id,
                turn_index=excluded.turn_index,
                schema_version=excluded.schema_version,
                state_json=excluded.state_json,
                updated_at=excluded.updated_at
            """,
            (session_id, run_id, int(state.get("turn_index", 0)), schema_version, state_json, now, now),
        )


def load_session_state(session_id: str, db_path: str | Path | None = None) -> dict[str, Any]:
    init_session_store(db_path)
    with _connect(db_path) as connection:
        row = connection.execute(
            "SELECT schema_version, state_json FROM sessions WHERE session_id = ?", (session_id,),
        ).fetchone()
    if row is None:
        raise KeyError(f"Session not found: {session_id}")
    _check_schema(str(row["schema_version"]))
    state = json.loads(row["state_json"])
    if not isinstance(state, dict):
        raise ValueError("Stored session State must be a JSON object")
    _check_schema(str(state.get("schema_version", row["schema_version"])))
    compatible = ensure_session_fields(state)
    compatible.setdefault("schema_version", str(row["schema_version"]))
    return compatible


def list_sessions(limit: int = 50, db_path: str | Path | None = None) -> list[dict[str, Any]]:
    init_session_store(db_path)
    with _connect(db_path) as connection:
        rows = connection.execute(
            """SELECT session_id, latest_run_id, turn_index, schema_version, created_at, updated_at
               FROM sessions ORDER BY updated_at DESC, session_id ASC LIMIT ?""",
            (max(0, limit),),
        ).fetchall()
    return [dict(row) for row in rows]


def delete_session(session_id: str, db_path: str | Path | None = None) -> bool:
    init_session_store(db_path)
    with _connect(db_path) as connection:
        cursor = connection.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
    return cursor.rowcount > 0


def session_exists(session_id: str, db_path: str | Path | None = None) -> bool:
    init_session_store(db_path)
    with _connect(db_path) as connection:
        row = connection.execute("SELECT 1 FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
    return row is not None
