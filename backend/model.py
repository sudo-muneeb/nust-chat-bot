from __future__ import annotations

import re
from pathlib import Path
from time import perf_counter
from typing import Any, cast

from llama_cpp import Llama

BASE_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = Path(__file__).resolve().parent

MODEL_PATH = BASE_DIR / "model" / "Phi-3-mini-4k-instruct-q4.gguf"
SYSTEM_PROMPT_PATH = BACKEND_DIR / "system_prompt.txt"


class Model:
    _instance: Model | None = None
    _error: str | None = None

    def __new__(cls) -> Model:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialize()
        return cls._instance

    def _initialize(self) -> None:
        try:
            start = perf_counter()
            self.system_prompt = SYSTEM_PROMPT_PATH.read_text(encoding="utf-8").strip()
            self.n_ctx = 3072
            self.max_generation_tokens = 300
            self.llm = Llama(
                model_path=str(MODEL_PATH),
                n_ctx=self.n_ctx,
                n_threads=8,
                verbose=False,
            )
            self.load_time_seconds = perf_counter() - start
            self.is_available = True
            Model._error = None
        except Exception as exc:
            self.is_available = False
            self.load_time_seconds = 0.0
            self.llm = None
            self.system_prompt = ""
            Model._error = str(exc)

    def make_prompt(
        self,
        question: str,
        faq_results: list[dict[str, Any]],
        history: list[dict[str, str]] | None = None,
    ) -> str:
        faqs_text = "\n".join(f"- Q: {f['question']}\n  A: {f['answer']}" for f in faq_results)
        conversation_text = ""
        if history:
            conversation_text = "\n".join(
                f"- {turn.get('role', 'user').capitalize()}: {turn.get('content', '')}"
                for turn in history[-6:]
            )
        prompt = (
            f"{self.system_prompt}\n\n"
            "<Recent Conversation>\n"
            f"{conversation_text or '- None'}\n"
            "</Recent Conversation>\n\n"
            "<Student Question>\n"
            f"{question}\n"
            "</Student Question>\n\n"
            "<FAQ Context>\n"r
            f"{faqs_text}\n"
            "</FAQ Context>"
        )
        return prompt

    @staticmethod
    def _clean_generated_text(text: str) -> str:
        cleaned = (text or "").strip()
        if not cleaned:
            return ""
        cleaned = re.sub(r"^\s*answer\s*:\s*", "", cleaned, flags=re.IGNORECASE)
        split_on_answer = re.split(r"\n\s*answer\s*:\s*", cleaned, flags=re.IGNORECASE)
        if split_on_answer:
            cleaned = split_on_answer[0].strip()
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", cleaned) if p.strip()]
        return paragraphs[0] if paragraphs else cleaned

    def generate_answer(
        self,
        question: str,
        faq_results: list[dict[str, Any]],
        history: list[dict[str, str]] | None = None,
    ) -> str:
        if not self.is_available:
            raise RuntimeError(f"Model not available: {Model._error}")
        prompt = self.make_prompt(question, faq_results, history=history)
        output_any = self.llm(prompt, max_tokens=self.max_generation_tokens, temperature=0.2, stream=False)
        output = cast(dict[str, Any], output_any)
        text = self._clean_generated_text(str(output["choices"][0]["text"]))
        return text or "I don't know based on the provided FAQs."

    def is_healthy(self) -> bool:
        return self.is_available

    def get_diagnostics(self) -> dict[str, Any]:
        return {
            "model_load_time_seconds": float(self.load_time_seconds),
            "is_available": self.is_available,
            "error": Model._error or "",
        }


# Singleton instance
model = Model()
