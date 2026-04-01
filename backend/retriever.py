from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import faiss
import numpy as np
import pandas as pd
from sentence_transformers import SentenceTransformer

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
FAQ_CANDIDATE_PATHS = [
    DATA_DIR / "nust-edu-pk-data-cleaned.csv",
]
EMBED_MODEL_NAME = "all-MiniLM-L6-v2"
TOP_K = 3
MIN_SIMILARITY_SCORE = 0.60
MIN_TOKEN_OVERLAP_RATIO = 0.34
TOKEN_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "at",
    "be",
    "by",
    "can",
    "did",
    "do",
    "does",
    "for",
    "from",
    "i",
    "if",
    "in",
    "is",
    "it",
    "me",
    "my",
    "of",
    "on",
    "or",
    "the",
    "to",
    "with",
    "you",
    "your",
}


class Retriever:
    def __init__(self, faq_path: Path | None = None) -> None:
        selected_path = faq_path
        if selected_path is None:
            selected_path = next((p for p in FAQ_CANDIDATE_PATHS if p.exists()), None)

        if selected_path is None or not selected_path.exists():
            searched = ", ".join(str(p) for p in FAQ_CANDIDATE_PATHS)
            raise FileNotFoundError(f"FAQ file not found. Checked: {searched}")

        self.df = pd.read_csv(selected_path)
        self.df.columns = [str(c).strip().lower() for c in self.df.columns]

        question_col = self._pick_column(
            self.df,
            ["question", "questions", "query", "queries"],
            fallback_index=0,
        )
        answer_col = self._pick_column(
            self.df,
            ["answer", "answers", "response", "responses"],
            fallback_index=1,
        )
        link_col = self._find_optional_column(
            self.df,
            ["helping links", "helping link", "links", "link", "url", "urls"],
            exclude={question_col, answer_col},
        )

        selected_cols = [question_col, answer_col] + ([link_col] if link_col else [])
        self.df = self.df[selected_cols].copy()
        self.df.columns = ["question", "answer"] + (["link"] if link_col else [])
        self.df["question"] = self.df["question"].fillna("").astype(str).str.strip()
        self.df["answer"] = self.df["answer"].fillna("").astype(str).str.strip()
        if "link" not in self.df.columns:
            self.df["link"] = ""
        self.df["link"] = self.df["link"].fillna("").astype(str).str.strip()
        self.df = self.df[self.df["question"] != ""]

        self.questions = self.df["question"].tolist()
        self.answers = self.df["answer"].tolist()
        self.links = self.df["link"].tolist()

        if not self.questions:
            raise ValueError("FAQ file is empty. Add at least one FAQ row.")

        os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
        self.model = self._load_embedding_model()
        embeddings = self.model.encode(
            self.questions,
            normalize_embeddings=True,
            convert_to_numpy=True,
        ).astype("float32")

        # Inner product on normalized vectors approximates cosine similarity.
        self.index = faiss.IndexFlatIP(embeddings.shape[1])
        self.index.add(embeddings)

    @staticmethod
    def _load_embedding_model() -> SentenceTransformer:
        try:
            return SentenceTransformer(EMBED_MODEL_NAME, local_files_only=True)
        except Exception:
            return SentenceTransformer(EMBED_MODEL_NAME)

    @staticmethod
    def _pick_column(df: pd.DataFrame, preferred_names: list[str], fallback_index: int) -> str:
        for name in preferred_names:
            if name in df.columns:
                return name

        non_unnamed = [
            col for col in df.columns if col and not str(col).strip().lower().startswith("unnamed:")
        ]
        if not non_unnamed:
            raise ValueError("FAQ CSV has no usable columns.")

        # Fall back to positional non-empty columns when expected names are not present.
        if fallback_index < len(non_unnamed):
            return non_unnamed[fallback_index]
        return non_unnamed[0]

    @staticmethod
    def _find_optional_column(
        df: pd.DataFrame,
        preferred_names: list[str],
        exclude: set[str] | None = None,
    ) -> str | None:
        skip = exclude or set()
        for name in preferred_names:
            if name in df.columns and name not in skip:
                return name
        return None

    @staticmethod
    def _tokenize(text: str) -> set[str]:
        tokens = re.findall(r"[a-z0-9]+", text.lower())
        return {t for t in tokens if len(t) > 2 and t not in TOKEN_STOPWORDS}

    def _lexical_fallback(self, query: str, k: int) -> tuple[list[dict[str, Any]], int]:
        query_tokens = self._tokenize(query)
        if not query_tokens:
            return [], 0

        candidates: list[tuple[float, int]] = []
        for idx, question in enumerate(self.questions):
            q_tokens = self._tokenize(question)
            if not q_tokens:
                continue
            overlap = query_tokens.intersection(q_tokens)
            if not overlap:
                continue

            score = len(overlap) / len(query_tokens)
            if score >= MIN_TOKEN_OVERLAP_RATIO:
                candidates.append((float(score), idx))

        candidates.sort(key=lambda x: x[0], reverse=True)
        selected = candidates[:k]
        results: list[dict[str, Any]] = [
            {
                "question": self.questions[idx],
                "answer": self.answers[idx],
                "link": self.links[idx],
                "score": float(score),
                "retrieval_method": "lexical",
            }
            for score, idx in selected
        ]
        return results, len(candidates)

    def search(self, query: str, k: int = TOP_K) -> list[dict[str, Any]]:
        results, _ = self.search_with_debug(query, k=k)
        return results

    def search_with_debug(self, query: str, k: int = TOP_K) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        cleaned = (query or "").strip()
        if not cleaned:
            return [], {
                "faiss_k": 0,
                "faiss_raw_count": 0,
                "faiss_filtered_count": 0,
                "faiss_top_score": 0.0,
                "min_similarity_threshold": MIN_SIMILARITY_SCORE,
                "lexical_candidate_count": 0,
                "lexical_returned_count": 0,
                "min_token_overlap_ratio": MIN_TOKEN_OVERLAP_RATIO,
                "retrieval_strategy": "none",
            }

        k = max(1, min(k, len(self.questions)))
        q_emb = self.model.encode(
            [cleaned],
            normalize_embeddings=True,
            convert_to_numpy=True,
        ).astype("float32")

        scores, indices = self.index.search(q_emb, k=k)
        raw_scores = [float(s) for s in scores[0]]

        results: list[dict[str, Any]] = []
        for rank, idx in enumerate(indices[0]):
            score = float(scores[0][rank])
            if score < MIN_SIMILARITY_SCORE:
                continue
            results.append(
                {
                    "question": self.questions[idx],
                    "answer": self.answers[idx],
                    "link": self.links[idx],
                    "score": score,
                }
            )
        debug = {
            "faiss_k": k,
            "faiss_raw_count": len(raw_scores),
            "faiss_filtered_count": len(results),
            "faiss_top_score": max(raw_scores) if raw_scores else 0.0,
            "min_similarity_threshold": MIN_SIMILARITY_SCORE,
            "lexical_candidate_count": 0,
            "lexical_returned_count": 0,
            "min_token_overlap_ratio": MIN_TOKEN_OVERLAP_RATIO,
            "retrieval_strategy": "faiss",
        }

        if results:
            for item in results:
                item["retrieval_method"] = "faiss"
            return results, debug

        lexical_results, lexical_candidate_count = self._lexical_fallback(cleaned, k)
        debug["lexical_candidate_count"] = lexical_candidate_count
        debug["lexical_returned_count"] = len(lexical_results)
        debug["retrieval_strategy"] = "lexical" if lexical_results else "none"

        if lexical_results:
            return lexical_results, debug

        return results, debug


retriever = Retriever()


def search(query: str, k: int = TOP_K) -> list[dict[str, Any]]:
    return retriever.search(query, k=k)


def search_with_debug(query: str, k: int = TOP_K) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    return retriever.search_with_debug(query, k=k)
