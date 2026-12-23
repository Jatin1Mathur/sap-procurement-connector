"""Suggest a material group for lines that buyers typed by hand.

1. A small text model (TF-IDF + logistic regression) learns from lines that already have a group.
2. If the model is unsure and an LLM is available, the LLM picks from the allowed groups.
3. If there is still no safe answer, the line goes to a person: group "REVIEW".
"""

from collections.abc import Callable

import httpx
import pandas as pd
from pydantic import BaseModel, ValidationError, field_validator
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from .catalog import MATERIAL_GROUPS

REVIEW = "REVIEW"


class GroupAnswer(BaseModel):
    """The only answer we accept from the LLM: one of the known groups."""

    material_group: str

    @field_validator("material_group")
    @classmethod
    def known_group(cls, value: str) -> str:
        if value not in MATERIAL_GROUPS:
            raise ValueError(f"unknown material group {value}")
        return value


def ollama_ask(model: str = "llama3.2", url: str = "http://localhost:11434") -> Callable[[str], str]:
    """Ask a local LLM. The order text does not leave the computer."""
    groups = "\n".join(f"- {code}: {name}" for code, name in MATERIAL_GROUPS.items())

    def ask(text: str) -> str:
        prompt = (
            "You sort purchase order lines of a high-voltage equipment maker into material groups.\n"
            f"Allowed groups:\n{groups}\n"
            f"Line (English or German): {text}\n"
            'Answer only with JSON: {"material_group": "<code>"}'
        )
        body = {
            "model": model,
            "stream": False,
            "format": GroupAnswer.model_json_schema(),
            "options": {"temperature": 0},
            "messages": [{"role": "user", "content": prompt}],
        }
        response = httpx.post(f"{url}/api/chat", json=body, timeout=60)
        response.raise_for_status()
        return response.json()["message"]["content"]

    return ask


class GroupClassifier:
    def __init__(self, min_confidence: float = 0.4, ask_llm: Callable[[str], str] | None = None):
        self.min_confidence = min_confidence
        self.ask_llm = ask_llm
        # Pieces of words (3 to 5 letters) cope with short forms and German compound words
        self.model = make_pipeline(
            TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), lowercase=True, sublinear_tf=True),
            LogisticRegression(C=20, max_iter=1000),
        )

    def fit(self, texts, groups) -> "GroupClassifier":
        self.model.fit(list(texts), list(groups))
        return self

    def predict(self, texts) -> pd.DataFrame:
        texts = list(texts)
        columns = ["item_text", "material_group", "confidence", "source"]
        if not texts:
            return pd.DataFrame(columns=columns)
        rows = []
        for text, probabilities in zip(texts, self.model.predict_proba(texts), strict=True):
            best = probabilities.argmax()
            confidence = float(probabilities[best])
            if confidence >= self.min_confidence:
                rows.append((text, self.model.classes_[best], confidence, "model"))
            else:
                group = self._llm_group(text)
                rows.append((text, group, confidence, "review" if group == REVIEW else "llm"))
        return pd.DataFrame(rows, columns=columns)

    def _llm_group(self, text: str) -> str:
        if self.ask_llm is None:
            return REVIEW
        try:
            return GroupAnswer.model_validate_json(self.ask_llm(text)).material_group
        except (ValidationError, httpx.HTTPError, KeyError):
            return REVIEW  # a wrong or missing LLM answer must never enter the data
