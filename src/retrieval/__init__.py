"""Adapters that normalize retrieval backend output."""

from src.retrieval.evidence_adapter import rag_result_to_evidence, tool_result_to_evidence

__all__ = ["rag_result_to_evidence", "tool_result_to_evidence"]
