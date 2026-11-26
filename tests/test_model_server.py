"""Model server (deploy/model-server/app.py) and the image build staging, on a small fake model."""

from __future__ import annotations

import importlib.util
import json
import sys

import joblib
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression

from src.config import ROOT_DIR

COLUMNS = ["engine=gemini", "engine=perplexity", "question_type=shortlist"]
REFS = {"engine": "chatgpt", "question_type": "budget"}


def _load_app():
    spec = importlib.util.spec_from_file_location(
        "model_server_app", ROOT_DIR / "deploy" / "model-server" / "app.py"
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod  # FastAPI resolves the type hints through the module
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def server(tmp_path, monkeypatch):
    rng = np.random.default_rng(0)
    X = pd.DataFrame(rng.integers(0, 2, (200, 3)), columns=COLUMNS)
    y = (X["question_type=shortlist"] & ~X["engine=perplexity"]).astype(int)
    models = {
        "M1 logistic regression (L2)": LogisticRegression().fit(X, y),
        "M2 gradient boosting (check)": HistGradientBoostingClassifier(max_iter=20).fit(X, y),
    }
    joblib.dump({"models": models, "columns": COLUMNS, "factors": list(REFS),
                 "reference_levels": REFS, "chosen": "M1 logistic regression (L2)",
                 "data_sha256": "ab" * 32}, tmp_path / "models.joblib")  # fmt: skip
    result = {"dataset": {"target": "Sephora India"}, "mlflow_run_id": "r1",
              "summary": [{"model": "Baseline (rate per engine x question type)",
                           "pr_auc_mean": 0.2},
                          {"model": "M1 logistic regression (L2)", "pr_auc_mean": 0.25,
                           "wins_vs_baseline": 6, "n_runs": 10}]}  # fmt: skip
    (tmp_path / "result.json").write_text(json.dumps(result), encoding="utf-8")
    mod = _load_app()
    monkeypatch.setattr(mod, "MODEL_DIR", tmp_path)
    mod.bundle.cache_clear()
    mod.run_info.cache_clear()
    return TestClient(mod.app)


def test_health_and_model_info(server) -> None:
    assert server.get("/health").json() == {"status": "ok"}
    info = server.get("/model").json()
    assert info["target"] == "Sephora India" and info["baseline_pr_auc"] == 0.2
    assert [m["role"] for m in info["models"]] == ["champion", "competitor"]
    assert info["inputs"]["engine"] == ["chatgpt", "gemini", "perplexity"]


def test_predict_scores_both_models(server) -> None:
    first = {"engine": "chatgpt", "question_type": "shortlist", "category": "x"}
    second = {"engine": "perplexity", "question_type": "budget", "category": "x"}
    body = {"answers": [first, second]}
    preds = server.post("/predict", json=body).json()["predictions"]
    assert len(preds) == 2
    assert all(0 <= p[k] <= 1 for p in preds for k in ("champion", "competitor"))
    assert preds[0]["champion"] > preds[1]["champion"]  # planted: shortlist on chatgpt is named


def test_unknown_level_is_rejected_not_guessed(server) -> None:
    r = server.post(
        "/predict",
        json={"answers": [{"engine": "bing", "question_type": "budget", "category": "x"}]},
    )
    assert r.status_code == 422 and "bing" in r.json()["detail"]
    assert server.post("/predict", json={"answers": []}).status_code == 422


def test_staging_strips_local_paths(tmp_path, monkeypatch) -> None:
    spec = importlib.util.spec_from_file_location(
        "build_model_image", ROOT_DIR / "scripts" / "build_model_image.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    run = tmp_path / "models" / "20260101-000000_abcd1234"
    run.mkdir(parents=True)
    (run / "models.joblib").write_bytes(b"x")
    result = {"dataset": {"source_file": "C:\\Users\\someone\\Downloads\\data.csv",
                          "frozen_copy": "G:\\proj\\data\\raw\\data_ab.csv",
                          "snapshot": "G:/proj/features.csv", "target": "T"},
              "out_dir": "G:\\proj\\reports\\models\\x", "folds": [1, 2]}  # fmt: skip
    (run / "result.json").write_text(json.dumps(result), encoding="utf-8")
    monkeypatch.setattr(mod, "MODELS_DIR", tmp_path / "models")
    dest = mod.stage(run.name, tmp_path / "staged")
    staged = json.loads((dest / "result.json").read_text(encoding="utf-8"))
    assert staged["dataset"]["source_file"] == "data.csv"
    assert staged["dataset"]["frozen_copy"] == "data_ab.csv" and staged["out_dir"] == "x"
    assert "folds" not in staged and (dest / "models.joblib").exists()
    assert "someone" not in (dest / "result.json").read_text(encoding="utf-8")
