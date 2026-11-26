"""Package the Champion training run into the model-server Docker image.

    python scripts/build_model_image.py              # newest main-data run (the champion)
    python scripts/build_model_image.py --run 20261124-184932_8d056e8b
    python scripts/build_model_image.py --no-build   # only stage the files

Copies models.joblib and result.json from reports/models/<run>/ into deploy/model-server/model/
(local file paths in result.json are reduced to file names, so the image does not carry them),
then builds `geo-visibility-model:<run>` and tags it `geo-visibility-model:champion`.
Run the image:  docker run --rm -p 8080:8080 geo-visibility-model:champion
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import ROOT_DIR  # noqa: E402
from src.modelling.results import MODELS_DIR, latest_runs  # noqa: E402

log = logging.getLogger(__name__)

SERVER_DIR = ROOT_DIR / "deploy" / "model-server"
IMAGE = "geo-visibility-model"
PATH_FIELDS = ("source_file", "frozen_copy", "snapshot")


def champion_run() -> str:
    """The run the dashboard uses: the newest run on the main data set."""
    run = latest_runs()["use_in_model"]
    if not run:
        raise SystemExit("No training run on the main data set. Train one first.")
    return run["run"]


def strip_paths(result: dict) -> dict:
    """Keep file names, drop the folders (they reveal this computer's layout and user name)."""
    ds = result.get("dataset", {})
    for key in PATH_FIELDS:
        if ds.get(key):
            ds[key] = Path(str(ds[key]).replace("\\", "/")).name
    if result.get("out_dir"):
        result["out_dir"] = Path(str(result["out_dir"]).replace("\\", "/")).name
    return result


def stage(run: str, dest: Path = SERVER_DIR / "model") -> Path:
    src = MODELS_DIR / run
    if not (src / "models.joblib").is_file():
        raise SystemExit(f"{src} has no models.joblib")
    shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True)
    shutil.copy2(src / "models.joblib", dest / "models.joblib")
    result = strip_paths(json.loads((src / "result.json").read_text(encoding="utf-8")))
    result.pop("folds", None)  # per-fold detail is not needed to serve predictions
    (dest / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    log.info("Staged %s into %s", run, dest)
    return dest


def build(run: str) -> str:
    tag = f"{IMAGE}:{run.lower()}"
    subprocess.run(["docker", "build", "-t", tag, "-t", f"{IMAGE}:champion", str(SERVER_DIR)],
                   check=True)  # fmt: skip
    return tag


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--run", help="folder name under reports/models (default: the champion)")
    ap.add_argument("--no-build", action="store_true", help="stage the files only")
    args = ap.parse_args()
    run = args.run or champion_run()
    stage(run)
    if args.no_build:
        return 0
    try:
        tag = build(run)
    except (OSError, subprocess.CalledProcessError) as exc:
        log.error("docker build failed: %s (is Docker Desktop running?)", exc)
        return 1
    print(f"Built {tag} (also tagged {IMAGE}:champion)")
    print(f"Run it:  docker run --rm -p 8080:8080 {IMAGE}:champion")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
