from __future__ import annotations

from collections import deque
from time import perf_counter
from typing import Any
from uuid import uuid4

from fastapi import HTTPException

from model import model
from retriever import retriever

DIRECT_FAISS_SCORE_THRESHOLD = 0.64
DIRECT_LEXICAL_SCORE_THRESHOLD = 0.80
MIN_CONFIDENCE_THRESHOLD = 0.70  # Minimum score to pass to LLM; otherwise return offline message


class ConversationState:
    def __init__(self) -> None:
        self.history: deque[dict[str, str]] = deque(maxlen=12)
        self.pending_clarification = False
        self.last_user_question = ""


def _format_faq_answer(faq_item: dict[str, Any]) -> str:
    """Format a single FAQ result as a direct answer."""
    return faq_item.get("answer", "").strip()


def build_model_understanding(question: str, faq_results: list[dict[str, Any]]) -> str:
    """Build a model understanding by rephrasing the question in context of retrieved FAQs."""
    if not faq_results:
        return ""
    # For now, just return the first FAQ question as the understood context
    return faq_results[0].get("question", "")


class ChatService:
    def __init__(self) -> None:
        self.store: dict[str, ConversationState] = {}

    def _get_state(self, conversation_id: str) -> ConversationState:
        if conversation_id not in self.store:
            self.store[conversation_id] = ConversationState()
        return self.store[conversation_id]

    def _get_model_load_time_seconds(self) -> float:
        try:
            diagnostics = model.get_diagnostics()
            return float(diagnostics.get("model_load_time_seconds", 0.0))
        except Exception:
            return 0.0

    def chat(
        self, question: str, conversation_id: str | None = None
    ) -> dict[str, str | float | int | list[dict[str, Any]]]:
        user_q = question.strip()
        if not user_q:
            raise HTTPException(status_code=400, detail="Question cannot be empty.")

        conv_id = (conversation_id or str(uuid4())).strip()
        state = self._get_state(conv_id)

        # Retrieve relevant FAQs with debug info
        results, debug = retriever.search_with_debug(user_q, k=3)

        if not results:
            # No results found, use model to generate answer
            best = None
        else:
            best = results[0]

        # Use LLM to reason over FAQ context
        if not model.is_available:
            raise HTTPException(status_code=503, detail="Model is not available")

        try:
            # Check if FAQ match confidence is too low
            if best and best.get("score", 0.0) < MIN_CONFIDENCE_THRESHOLD:
                # Weak match: enforce system_prompt rule 2 - return offline message
                answer = "I do not have that information offline. Please consult the official NUST website or admissions office."
                think_time_seconds = 0.0
            elif not best:
                # No FAQ found: enforce system_prompt rule 2
                answer = "I do not have that information offline. Please consult the official NUST website or admissions office."
                think_time_seconds = 0.0
            else:
                # Strong match: use LLM to reason over FAQ context
                think_start = perf_counter()
                answer = model.generate_answer(user_q, results, history=list(state.history))
                think_time_seconds = perf_counter() - think_start

            state.last_user_question = user_q
            state.history.append({"role": "user", "content": user_q})
            state.history.append({"role": "assistant", "content": answer})

            return {
                "answer": answer,
                "conversation_id": conv_id,
                "matched": best.get("question", "") if best else "",
                "mode": "reasoning",
                "score": best.get("score", 0.0) if best else 0.0,
                "retrieved_faqs": results,
                "model_understanding": build_model_understanding(user_q, results),
                "faiss_raw_count": int(debug.get("faiss_raw_count", 0)),
                "faiss_filtered_count": int(debug.get("faiss_filtered_count", 0)),
                "faiss_top_score": float(debug.get("faiss_top_score", 0.0)),
                "min_similarity_threshold": float(debug.get("min_similarity_threshold", 0.0)),
                "lexical_candidate_count": int(debug.get("lexical_candidate_count", 0)),
                "lexical_returned_count": int(debug.get("lexical_returned_count", 0)),
                "min_token_overlap_ratio": float(debug.get("min_token_overlap_ratio", 0.0)),
                "retrieval_strategy": str(debug.get("retrieval_strategy", "unknown")),
                "model_status": "loaded",
                "model_error": "",
                "model_think_time_seconds": float(think_time_seconds),
                "model_load_time_seconds": self._get_model_load_time_seconds(),
            }
        except Exception as exc:
            error_msg = f"Error generating answer: {str(exc)}"
            state.history.append({"role": "user", "content": user_q})
            state.history.append({"role": "assistant", "content": error_msg})
            return {
                "answer": error_msg,
                "conversation_id": conv_id,
                "matched": best.get("question", "") if best else "",
                "mode": "error",
                "score": best.get("score", 0.0) if best else 0.0,
                "retrieved_faqs": results,
                "model_understanding": build_model_understanding(user_q, results),
                "faiss_raw_count": int(debug.get("faiss_raw_count", 0)),
                "faiss_filtered_count": int(debug.get("faiss_filtered_count", 0)),
                "faiss_top_score": float(debug.get("faiss_top_score", 0.0)),
                "min_similarity_threshold": float(debug.get("min_similarity_threshold", 0.0)),
                "lexical_candidate_count": int(debug.get("lexical_candidate_count", 0)),
                "lexical_returned_count": int(debug.get("lexical_returned_count", 0)),
                "min_token_overlap_ratio": float(debug.get("min_token_overlap_ratio", 0.0)),
                "retrieval_strategy": str(debug.get("retrieval_strategy", "unknown")),
                "model_status": "error",
                "model_error": str(exc),
                "model_think_time_seconds": 0.0,
                "model_load_time_seconds": self._get_model_load_time_seconds(),
            }


# Global chat service instance
chat_service = ChatService()

    