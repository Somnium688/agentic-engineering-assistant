from copy import deepcopy
from datetime import datetime, timezone
from typing import Any, Literal, TypedDict
from uuid import uuid4


class SessionMessage(TypedDict):
    role: Literal["user", "assistant", "system"]
    content: str
    turn_id: str
    created_at: str


class SessionState(TypedDict):
    session_id: str
    turn_id: str
    turn_index: int
    messages: list[SessionMessage]
    current_user_input: str
    accumulated_symptoms: list[str]
    accumulated_environment: dict[str, Any]
    accumulated_missing_information: list[str]
    confirmed_facts: list[str]
    eliminated_causes: list[str]
    user_actions: list[str]
    pending_question: str
    awaiting_user_input: bool
    previous_run_id: str | None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ordered_unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(value.strip() for value in values if value and value.strip()))


def _message(role: Literal["user", "assistant", "system"], content: str, turn_id: str) -> SessionMessage:
    return {"role": role, "content": content, "turn_id": turn_id, "created_at": _now()}


def _merge_environment(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    merged = deepcopy(old)
    for key, value in new.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge_environment(merged[key], value)
        elif isinstance(value, list) and isinstance(merged.get(key), list):
            merged[key] = list(dict.fromkeys([*merged[key], *deepcopy(value)]))
        else:
            merged[key] = deepcopy(value)
    return merged


def create_session_state(
    current_user_input: str,
    *,
    session_id: str | None = None,
    turn_id: str | None = None,
) -> SessionState:
    """Create first-turn session fields without depending on UI or persistence."""
    resolved_turn_id = turn_id or str(uuid4())
    content = current_user_input.strip()
    return {
        "session_id": session_id or str(uuid4()),
        "turn_id": resolved_turn_id,
        "turn_index": 1,
        "messages": [_message("user", content, resolved_turn_id)] if content else [],
        "current_user_input": content,
        "accumulated_symptoms": [],
        "accumulated_environment": {},
        "accumulated_missing_information": [],
        "confirmed_facts": [],
        "eliminated_causes": [],
        "user_actions": [],
        "pending_question": "",
        "awaiting_user_input": False,
        "previous_run_id": None,
    }


def _session_defaults(state: dict[str, Any]) -> SessionState:
    """Read old pre-V2.2 State safely without overwriting fields it already has."""
    session_id = state.get("session_id") or str(uuid4())
    turn_id = state.get("turn_id") or str(uuid4())
    return {
        "session_id": session_id,
        "turn_id": turn_id,
        "turn_index": int(state.get("turn_index", 0)),
        "messages": deepcopy(state.get("messages", [])),
        "current_user_input": state.get("current_user_input", state.get("user_question", "")),
        "accumulated_symptoms": list(state.get("accumulated_symptoms", state.get("symptoms", []))),
        "accumulated_environment": deepcopy(state.get("accumulated_environment", state.get("environment", {}))),
        "accumulated_missing_information": list(
            state.get("accumulated_missing_information", state.get("missing_information", []))
        ),
        "confirmed_facts": list(state.get("confirmed_facts", [])),
        "eliminated_causes": list(state.get("eliminated_causes", [])),
        "user_actions": list(state.get("user_actions", [])),
        "pending_question": state.get("pending_question", state.get("clarification_question", "")),
        "awaiting_user_input": bool(state.get("awaiting_user_input", state.get("needs_clarification", False))),
        "previous_run_id": state.get("previous_run_id"),
    }


def ensure_session_fields(state: dict[str, Any]) -> dict[str, Any]:
    """Return an old State with current in-memory session fields safely filled."""
    compatible = deepcopy(state)
    compatible.update(_session_defaults(state))
    compatible.setdefault("answered_pending_question", "")
    compatible.setdefault("turn_context", {})
    return compatible


def merge_user_turn(
    previous_state: dict[str, Any],
    current_user_input: str,
    *,
    symptoms: list[str] | None = None,
    environment: dict[str, Any] | None = None,
    missing_information: list[str] | None = None,
    confirmed_facts: list[str] | None = None,
    eliminated_causes: list[str] | None = None,
    user_actions: list[str] | None = None,
    run_id: str | None = None,
    turn_id: str | None = None,
) -> dict[str, Any]:
    """Merge a new user turn field-by-field; never replace the whole prior State."""
    merged = deepcopy(previous_state)
    session = _session_defaults(previous_state)
    resolved_turn_id = turn_id or str(uuid4())
    content = current_user_input.strip()
    old_pending = session["pending_question"] if session["awaiting_user_input"] and content else ""

    merged.update(session)
    merged.update({
        "turn_id": resolved_turn_id,
        "turn_index": session["turn_index"] + 1,
        "messages": [*session["messages"], _message("user", content, resolved_turn_id)],
        "current_user_input": content,
        "user_question": content,
        "accumulated_symptoms": _ordered_unique([*session["accumulated_symptoms"], *(symptoms or [])]),
        "accumulated_environment": _merge_environment(session["accumulated_environment"], environment or {}),
        "accumulated_missing_information": _ordered_unique([
            *(item for item in session["accumulated_missing_information"] if item != old_pending),
            *(missing_information or []),
        ]),
        "confirmed_facts": _ordered_unique([*session["confirmed_facts"], *(confirmed_facts or [])]),
        "eliminated_causes": _ordered_unique([*session["eliminated_causes"], *(eliminated_causes or [])]),
        "user_actions": _ordered_unique([*session["user_actions"], *(user_actions or [])]),
        "pending_question": "" if old_pending else session["pending_question"],
        "awaiting_user_input": False if old_pending else session["awaiting_user_input"],
        "answered_pending_question": old_pending,
        "previous_run_id": previous_state.get("run_id"),
        "run_id": run_id or str(uuid4()),
    })
    return merged


def append_assistant_turn(
    state: dict[str, Any],
    content: str,
    *,
    pending_question: str | None = None,
    confirmed_facts: list[str] | None = None,
    eliminated_causes: list[str] | None = None,
) -> dict[str, Any]:
    """Append the assistant response to the current turn and update durable conclusions."""
    merged = deepcopy(state)
    session = _session_defaults(state)
    question = (pending_question or "").strip()
    merged.update(session)
    merged.update({
        "messages": [*session["messages"], _message("assistant", content.strip(), session["turn_id"])],
        "confirmed_facts": _ordered_unique([*session["confirmed_facts"], *(confirmed_facts or [])]),
        "eliminated_causes": _ordered_unique([*session["eliminated_causes"], *(eliminated_causes or [])]),
        "pending_question": question,
        "awaiting_user_input": bool(question),
    })
    return merged


def build_turn_context(state: dict[str, Any], *, max_messages: int = 8) -> dict[str, Any]:
    """Build a serializable multi-turn context snapshot without mutating State."""
    session = _session_defaults(state)
    message_limit = max(0, max_messages)
    return {
        "session_id": session["session_id"],
        "turn_id": session["turn_id"],
        "turn_index": session["turn_index"],
        "current_user_input": session["current_user_input"],
        "messages": deepcopy(session["messages"][-message_limit:]) if message_limit else [],
        "symptoms": deepcopy(session["accumulated_symptoms"]),
        "environment": deepcopy(session["accumulated_environment"]),
        "missing_information": deepcopy(session["accumulated_missing_information"]),
        "confirmed_facts": deepcopy(session["confirmed_facts"]),
        "eliminated_causes": deepcopy(session["eliminated_causes"]),
        "user_actions": deepcopy(session["user_actions"]),
        "pending_question": session["pending_question"],
        "awaiting_user_input": session["awaiting_user_input"],
        "evidence": deepcopy(state.get("evidence", [])),
    }
