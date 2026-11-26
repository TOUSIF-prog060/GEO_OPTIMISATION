"""Log a training run to MLflow (local, under mlruns/): parameters, per-fold metrics, data
checksum, git commit and artefacts.

Runs are named by role. The **champion** is the run the dashboard uses: the newest run on the
main data set (use_in_model). Every other run is a **competitor**. After each new run the names
and the `role` tag are refreshed, so the previous champion becomes a competitor.

    python -m src.modelling.tracking      # relabel existing runs
"""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path

from src.config import ROOT_DIR
from src.modelling.models import TrainInput, TrainOutput

log = logging.getLogger(__name__)

EXPERIMENT = "visibility_models"
MLRUNS = ROOT_DIR / "mlruns"
MAIN_SET = "use_in_model"  # the data set the dashboard's models come from

SHORT_MODEL = {
    "Baseline (rate per engine x question type)": "Baseline",
    "M1 logistic regression (L2)": "M1 logistic",
    "M2 random forest": "M2 random forest",
    "M2 gradient boosting (check)": "M2 gradient boosting",
}
SET_LABEL = {"use_in_model": "main data", "use_strict": "strict data"}


def run_label(role: str, chosen: str | None, analysis_set: str | None, sha: str | None,
              started_ms: int) -> str:  # fmt: skip
    """e.g. "Champion · M1 logistic · main data · 25 Nov 00:19 · data 8d056e8b"."""
    from datetime import datetime

    when = datetime.fromtimestamp(started_ms / 1000).strftime("%d %b %H:%M")
    model = SHORT_MODEL.get(chosen or "", chosen or "model unknown")
    data = SET_LABEL.get(analysis_set or "", analysis_set or "data set unknown")
    parts = [role.capitalize(), model, data, when]
    if sha:
        parts.append(f"data {sha[:8]}")
    return " · ".join(parts)


def _tracking(root: Path):
    import mlflow

    root.mkdir(parents=True, exist_ok=True)
    mlflow.set_tracking_uri("sqlite:///" + (root / "mlflow.db").as_posix())
    return mlflow


def relabel_runs(root: Path = MLRUNS) -> dict[str, str]:
    """Name every run Champion or Competitor and set its `role` tag. Returns run_id -> name."""
    mlflow = _tracking(root)
    exp = mlflow.get_experiment_by_name(EXPERIMENT)
    if exp is None:
        return {}
    client = mlflow.MlflowClient()
    runs = client.search_runs([exp.experiment_id], order_by=["attributes.start_time DESC"])
    champion = next((r.info.run_id for r in runs
                     if r.data.tags.get("analysis_set") == MAIN_SET), None)  # fmt: skip
    names: dict[str, str] = {}
    for r in runs:
        role = "champion" if r.info.run_id == champion else "competitor"
        t = r.data.tags
        name = run_label(role, t.get("chosen_model"), t.get("analysis_set"),
                         t.get("data_sha256"), r.info.start_time)  # fmt: skip
        client.set_tag(r.info.run_id, "role", role)
        client.set_tag(r.info.run_id, "mlflow.runName", name)
        names[r.info.run_id] = name
    log.info("Relabelled %d runs; champion %s", len(names), champion)
    return names


def git_commit() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT_DIR, capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        log.warning("Could not read the git commit")
        return "unknown"


def _key(name: str) -> str:
    from src.modelling.train import BASELINE, M1, M2_GB, M2_RF

    return {BASELINE: "baseline", M1: "m1_logistic", M2_RF: "m2_rf", M2_GB: "m2_gb"}[name]


def log_run(o: TrainOutput, inp: TrainInput, out_dir: Path, root: Path = MLRUNS) -> str:
    mlflow = _tracking(root)
    if mlflow.get_experiment_by_name(EXPERIMENT) is None:
        mlflow.create_experiment(EXPERIMENT, artifact_location=(root / "artifacts").as_uri())
    mlflow.set_experiment(EXPERIMENT)
    run_name = f"{o.dataset.target} {o.dataset.analysis_set} {o.dataset.sha256[:8]}"
    with mlflow.start_run(run_name=run_name) as run:
        mlflow.set_tags(
            {
                "data_sha256": o.dataset.sha256,
                "data_file": o.dataset.frozen_copy,
                "git_commit": git_commit(),
                "target": o.dataset.target,
                "analysis_set": o.dataset.analysis_set,
                "chosen_model": o.chosen,
            }
        )
        mlflow.log_params(
            {
                "factors": ",".join(o.factors),
                "n_splits": inp.n_splits,
                "seed": inp.seed,
                "cv": "StratifiedGroupKFold by question group",
                "m1": "LogisticRegression C=1.0 (L2)",
                "m2_rf": "RandomForest n=500 min_leaf=5",
                "m2_gb": "HistGradientBoosting depth=3 lr=0.05 iter=200",
                "n_used": o.dataset.n_used,
                "n_positive": o.dataset.n_positive,
            }
        )
        for f in o.folds:
            k = _key(f.model)
            metrics = {f"{k}.f1": f.f1, f"{k}.brier": f.brier}
            if f.pr_auc is not None:
                metrics[f"{k}.pr_auc"] = f.pr_auc
            mlflow.log_metrics(metrics, step=f.fold)
        for s in o.summary:
            k = _key(s.model)
            if s.pr_auc_mean is not None:
                mlflow.log_metric(f"{k}.pr_auc_mean", s.pr_auc_mean)
            mlflow.log_metric(f"{k}.brier_mean", s.brier_mean)
        mlflow.log_artifacts(str(out_dir))
        run_id = run.info.run_id
    relabel_runs(root)  # this run may now be the champion
    return run_id


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    for rid, name in relabel_runs().items():
        print(f"{rid[:8]}  {name}")
