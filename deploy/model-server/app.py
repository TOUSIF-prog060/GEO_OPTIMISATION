"""Model server: the Champion and its best Competitor behind a small HTTP API.

    GET  /health   liveness
    GET  /model    which run is served, its scores and the expected inputs
    POST /predict  chance that an AI answer names the target brand, from both models

The model files come from one training run (src/modelling/train.py), copied into the image
by scripts/build_model_image.py. Nothing here trains or changes a model.
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

MODEL_DIR = Path(os.getenv("MODEL_DIR", Path(__file__).resolve().parent / "model"))
CHAMPION_KEY = "M1 logistic regression (L2)"
COMPETITOR_KEY = "M2 gradient boosting (check)"

app = FastAPI(title="Visibility model server", version="1.0.0")


@lru_cache
def bundle() -> dict[str, Any]:
    """The saved models. Loaded once; the file is baked into the image at build time."""
    return joblib.load(MODEL_DIR / "models.joblib")


@lru_cache
def run_info() -> dict[str, Any]:
    return json.loads((MODEL_DIR / "result.json").read_text(encoding="utf-8"))


def levels() -> dict[str, list[str]]:
    """Allowed levels per factor: the reference level plus one per one-hot column."""
    b = bundle()
    out = {f: [ref] for f, ref in b["reference_levels"].items()}
    for col in b["columns"]:
        factor, level = col.split("=", 1)
        out.setdefault(factor, []).append(level)
    return out


class Answer(BaseModel):
    """One AI answer, described by the five factors the models were trained on."""

    engine: str = Field(examples=["chatgpt"])
    question_type: str = Field(examples=["shortlist"])
    category: str = Field(examples=["foundation"])
    language: str = Field("en", examples=["en"])
    collection_method: str = Field("batched_chat", examples=["batched_chat"])


class PredictBody(BaseModel):
    answers: list[Answer] = Field(min_length=1, max_length=1000)


def encode(answers: list[Answer]) -> pd.DataFrame:
    """Answers -> the one-hot columns, in training order. Unknown levels are rejected
    rather than silently treated as the reference level."""
    b = bundle()
    allowed = levels()
    rows = []
    for i, a in enumerate(answers):
        row = dict.fromkeys(b["columns"], 0)
        for factor in b["factors"]:
            level = getattr(a, factor)
            if level not in allowed[factor]:
                raise HTTPException(
                    422, f"answers[{i}].{factor}: unknown level {level!r}; use one of "
                    f"{allowed[factor]}"
                )  # fmt: skip
            col = f"{factor}={level}"
            if col in row:
                row[col] = 1
        rows.append(row)
    return pd.DataFrame(rows, columns=b["columns"])


@app.get("/health")
def health() -> dict[str, str]:
    bundle()  # fails loudly if the model file is missing or unreadable
    return {"status": "ok"}


@app.get("/model")
def model() -> dict[str, Any]:
    b, r = bundle(), run_info()
    summary = {s["model"]: s for s in r.get("summary", [])}

    def card(key: str, role: str) -> dict[str, Any]:
        s = summary.get(key, {})
        return {
            "role": role,
            "model": key,
            "pr_auc_mean": s.get("pr_auc_mean"),
            "wins_vs_baseline": s.get("wins_vs_baseline"),
            "n_runs": s.get("n_runs"),
        }

    return {
        "target": r["dataset"]["target"],
        "chosen": b["chosen"],
        "data_sha256": b["data_sha256"],
        "mlflow_run_id": r.get("mlflow_run_id"),
        "baseline_pr_auc": next(
            (s["pr_auc_mean"] for k, s in summary.items() if k.startswith("Baseline")), None
        ),  # fmt: skip
        "models": [card(CHAMPION_KEY, "champion"), card(COMPETITOR_KEY, "competitor")],
        "inputs": levels(),
        "note": "Probabilities describe association in the training data, not cause.",
    }


@app.post("/predict")
def predict(body: PredictBody) -> dict[str, Any]:
    X = encode(body.answers)
    models = bundle()["models"]
    champ = models[CHAMPION_KEY].predict_proba(X)[:, 1]
    comp = models[COMPETITOR_KEY].predict_proba(X)[:, 1]
    return {
        "target": run_info()["dataset"]["target"],
        "predictions": [
            {**a.model_dump(), "champion": round(float(p), 4), "competitor": round(float(q), 4)}
            for a, p, q in zip(body.answers, champ, comp, strict=True)
        ],
    }
