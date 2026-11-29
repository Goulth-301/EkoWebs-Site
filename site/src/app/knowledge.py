"""FAQ knowledge base (stored in Firestore, with a JSON copy in the repo) and its search.

Search is plain keyword scoring (TF-IDF style): words in the question count most, then
tags, then the answer. No external service, so it is fast, free and easy to test.
"""
import json
import logging
import math
import os
import re
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger("uvicorn.error")
FAQ_FILE = Path(__file__).parent / "data" / "faq.json"
MIN_SCORE = 2.0
_STOP = {"the", "a", "an", "is", "are", "do", "does", "i", "my", "me", "you", "we", "to", "of",
         "in", "on", "for", "and", "or", "how", "what", "can", "it", "this", "that", "with", "be"}


@dataclass(frozen=True)
class Faq:
    id: str
    question: str
    answer: str
    tags: tuple[str, ...]


def tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words if w not in _STOP]


def _from_rows(rows: list[dict]) -> list[Faq]:
    return [Faq(str(r["id"]), str(r["question"]), str(r["answer"]), tuple(map(str, r.get("tags", []))))
            for r in rows if r.get("active", True)]


def _load_firestore() -> list[Faq]:
    from firebase_admin import firestore
    from google.cloud.firestore_v1.base_query import FieldFilter

    from src.app.firebase_app import ensure_app

    ensure_app()
    query = firestore.client().collection("faq").where(filter=FieldFilter("active", "==", True))
    return _from_rows([snap.to_dict() | {"id": snap.id} for snap in query.stream()])


def load() -> tuple[list[Faq], str]:
    wanted = os.environ.get("KNOWLEDGE_SOURCE") or (
        "firestore" if os.environ.get("CATALOG_SOURCE") == "firestore" else "json")
    if wanted == "firestore":
        try:
            items = _load_firestore()
            if items:
                return items, "firestore"
            log.warning("FAQ: Firestore collection is empty, using the JSON file")
        except Exception as exc:
            log.warning("FAQ: Firestore not available (%s), using the JSON file", type(exc).__name__)
    return _from_rows(json.loads(FAQ_FILE.read_text(encoding="utf-8"))), "json"


FAQS, FAQ_SOURCE = load()


def search(query: str, limit: int = 3, faqs: list[Faq] | None = None) -> list[tuple[Faq, float]]:
    docs = faqs if faqs is not None else FAQS
    query_tokens = set(tokens(query))
    if not query_tokens or not docs:
        return []
    fields = [(set(tokens(f.question)), set(tokens(" ".join(f.tags))), set(tokens(f.answer))) for f in docs]
    scored = []
    for faq, (q_set, t_set, a_set) in zip(docs, fields):
        score = 0.0
        for word in query_tokens:
            containing = sum(1 for (q, t, a) in fields if word in q or word in t or word in a)
            if containing == 0:
                continue
            idf = math.log(1 + len(docs) / containing)
            score += idf * (3 * (word in q_set) + 2 * (word in t_set) + 1 * (word in a_set))
        if score >= MIN_SCORE:
            scored.append((faq, score))
    return sorted(scored, key=lambda pair: pair[1], reverse=True)[:limit]
