from copy import deepcopy

from src.agent.service import build_initial_state
from src.models.session import append_assistant_turn, build_turn_context, merge_user_turn


def test_first_turn_session_initialization() -> None:
    state = build_initial_state("The service will not start", session_id="session-a")
    assert state["session_id"] == "session-a"
    assert state["turn_index"] == 1
    assert state["current_user_input"] == "The service will not start"
    assert state["messages"][0]["role"] == "user"
    assert state["previous_run_id"] is None


def test_second_turn_merges_and_deduplicates_symptoms() -> None:
    state = build_initial_state("first")
    state["accumulated_symptoms"] = ["timeout"]
    merged = merge_user_turn(state, "It also returns 502", symptoms=["timeout", "502"])
    assert merged["turn_index"] == 2
    assert merged["accumulated_symptoms"] == ["timeout", "502"]
    assert [message["role"] for message in merged["messages"]] == ["user", "user"]


def test_environment_information_is_updated_and_supplemented() -> None:
    state = build_initial_state("first")
    state["accumulated_environment"] = {"os": "Windows", "runtime": {"python": "3.11"}, "tags": ["local"]}
    merged = merge_user_turn(state, "Now on Linux", environment={
        "os": "Linux", "runtime": {"venv": True}, "tags": ["docker"],
    })
    assert merged["accumulated_environment"] == {
        "os": "Linux", "runtime": {"python": "3.11", "venv": True}, "tags": ["local", "docker"],
    }


def test_pending_question_is_cleared_when_user_answers() -> None:
    state = append_assistant_turn(build_initial_state("first"), "Which Python?", pending_question="Python version")
    merged = merge_user_turn(state, "Python 3.11", environment={"python": "3.11"})
    assert merged["pending_question"] == ""
    assert merged["awaiting_user_input"] is False


def test_eliminated_causes_confirmed_facts_and_actions_are_retained() -> None:
    state = build_initial_state("first")
    state = merge_user_turn(state, "Not a network issue", eliminated_causes=["network"],
                            confirmed_facts=["service is running"], user_actions=["restarted service"])
    state = merge_user_turn(state, "Still failing", eliminated_causes=["network"], user_actions=["checked logs"])
    assert state["eliminated_causes"] == ["network"]
    assert state["confirmed_facts"] == ["service is running"]
    assert state["user_actions"] == ["restarted service", "checked logs"]


def test_different_sessions_are_isolated() -> None:
    first = build_initial_state("first", session_id="one")
    second = build_initial_state("second", session_id="two")
    changed = merge_user_turn(first, "new", symptoms=["timeout"])
    assert changed["session_id"] == "one"
    assert second["session_id"] == "two"
    assert second["accumulated_symptoms"] == []


def test_old_state_without_session_fields_is_compatible() -> None:
    old = {"run_id": "old-run", "session_id": "legacy", "user_question": "old",
           "symptoms": ["crash"], "environment": {"os": "Windows"}, "evidence": []}
    merged = merge_user_turn(old, "new details", symptoms=["timeout"], run_id="new-run")
    assert merged["session_id"] == "legacy"
    assert merged["previous_run_id"] == "old-run"
    assert merged["run_id"] == "new-run"
    assert merged["accumulated_symptoms"] == ["crash", "timeout"]


def test_evidence_and_citation_ids_are_not_modified() -> None:
    state = build_initial_state("first")
    state["evidence"] = [{"evidence_id": "id", "citation_id": "E1", "source_type": "project",
                          "source": "README.md", "locator": None, "content": "fact", "relevance": None,
                          "status": "accepted", "supports": [], "metadata": {}}]
    original = deepcopy(state["evidence"])
    merged = merge_user_turn(state, "second", symptoms=["new"])
    context = build_turn_context(merged)
    assert merged["evidence"] == original
    assert context["evidence"] == original
    assert merged["evidence"] is not state["evidence"]
