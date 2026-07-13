from pathlib import Path

from src.agent.service import build_initial_state
from src.core.config import DEFAULT_MAX_TOOL_CALLS, DEFAULT_SESSION_DB_PATH
from src.core.version import (APP_NAME, APP_VERSION, EVALUATION_REPORT_SCHEMA_VERSION,
                              STATE_SCHEMA_VERSION)
from src.storage.session_store import load_session_state, save_session_state
from src.utils.history_manager import _record_from_state


def test_version_single_source_and_schema_distinction() -> None:
    state = build_initial_state("test")
    assert (state["app_version"], state["schema_version"]) == (APP_VERSION, STATE_SCHEMA_VERSION)
    assert APP_VERSION == "2.3.0"
    assert STATE_SCHEMA_VERSION == EVALUATION_REPORT_SCHEMA_VERSION == "2.3"
    assert APP_VERSION != STATE_SCHEMA_VERSION
    assert state["execution_budget"]["max_tool_calls"] == DEFAULT_MAX_TOOL_CALLS
    assert DEFAULT_SESSION_DB_PATH.name == "sessions.db"


def test_cli_and_streamlit_reference_shared_identity() -> None:
    root = Path(__file__).resolve().parents[1]
    for relative in ("src/main.py", "streamlit_app.py"):
        source = (root / relative).read_text(encoding="utf-8")
        assert "from src.core.version import APP_NAME, APP_VERSION" in source
        assert '"Agentic Engineering Assistant V' not in source


def test_old_checkpoint_loads_and_new_history_has_app_version(tmp_path: Path) -> None:
    db = tmp_path / "sessions.db"
    old = build_initial_state("old", session_id="legacy")
    old["schema_version"] = "2.0"
    old.pop("app_version")
    save_session_state(old, db)
    assert load_session_state("legacy", db)["schema_version"] == "2.0"
    record = _record_from_state(build_initial_state("new"), "now")
    assert record["app_version"] == APP_VERSION
