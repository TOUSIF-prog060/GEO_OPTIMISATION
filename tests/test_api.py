"""API tests: the job manager, and endpoints with the database and engines replaced."""

import time
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.accounts import Access, Principal
from src.api import auth, main
from src.api.jobs import JobManager
from src.config import Settings, load_project_config

WS = "11111111-1111-1111-1111-111111111111"
OTHER_WS = "22222222-2222-2222-2222-222222222222"

# ---------------------------------------------------------------- job manager


def wait(jm: JobManager, job_id: str, timeout: float = 5.0, ws: str = WS):
    end = time.time() + timeout
    while time.time() < end:
        job = jm.get(job_id, ws)
        if job and job.status in {"done", "failed"}:
            return job
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def test_job_runs_and_reports_progress() -> None:
    jm = JobManager()

    def fn(progress):
        progress({"done": 1, "total": 2})
        return {"ok": True}

    job = wait(jm, jm.submit("demo", {"a": 1}, fn, workspace_id=WS).job_id)
    assert job.status == "done" and job.result == {"ok": True}
    assert job.progress == {"done": 1, "total": 2} and job.finished_at


def test_job_failure_is_recorded_not_raised() -> None:
    jm = JobManager()

    def fn(progress):
        raise ValueError("boom")

    job = wait(jm, jm.submit("demo", {}, fn, workspace_id=WS).job_id)
    assert job.status == "failed" and job.error == "ValueError: boom"


def test_job_list_trims_finished() -> None:
    jm = JobManager(keep=2)
    ids = [jm.submit("d", {}, lambda p: None, workspace_id=WS).job_id for _ in range(3)]
    for i in ids:
        if jm.get(i, WS):
            wait(jm, i)
    jm.submit("d", {}, lambda p: None, workspace_id=WS)
    assert len(jm.list(WS)) <= 3


def test_job_runs_inside_its_workspace_and_is_hidden_from_others() -> None:
    from src import tenancy

    jm = JobManager()
    job_id = jm.submit("d", {}, lambda p: tenancy.current_workspace(), workspace_id=WS).job_id
    job = wait(jm, job_id)
    assert job.result == WS  # connections opened by the job are scoped to it
    assert tenancy.current_workspace() is None  # and nothing leaks to this thread
    assert jm.get(job.job_id, OTHER_WS) is None and jm.list(OTHER_WS) == []


# ---------------------------------------------------------------- endpoints


class FakeConn:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def commit(self):
        pass

    def rollback(self):
        pass


OWNER = Access(principal=Principal(user_id="u1", email="ts@x.com", email_verified=True),
               workspace_id=WS, role="owner")  # fmt: skip


@pytest.fixture
def client(monkeypatch) -> TestClient:
    settings = Settings(project=load_project_config(), gemini_api_key="g")
    main.app.dependency_overrides[main.settings_dep] = lambda: settings
    main.app.dependency_overrides[main.db] = lambda: FakeConn()
    # Signed in as a workspace owner; access rules themselves are tested in test_auth.py.
    main.app.dependency_overrides[auth.workspace_role] = lambda: OWNER
    monkeypatch.setattr(main.accounts, "record", lambda *a, **k: None)
    main.jobs = JobManager()
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


def test_health(client: TestClient) -> None:
    assert client.get("/api/health").json() == {"status": "ok"}


def test_status_reports_keys_without_values(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(main, "check_connection", lambda: (True, "PostgreSQL 17"))
    monkeypatch.setattr(main.tenancy, "project_for", lambda conn, base: base)
    s = Settings(project=load_project_config(), gemini_api_key="secret-g", supabase_db_url="x")
    main.app.dependency_overrides[main.settings_dep] = lambda: s
    body = client.get("/api/status").json()
    keys = {p["name"]: p["has_key"] for p in body["providers"]}
    assert keys == {"perplexity": False, "openai": False, "gemini": True}
    assert "secret-g" not in str(body)
    assert body["db"]["ok"] is True


def test_overview_uses_reporting(client: TestClient, monkeypatch) -> None:
    hist = [{"provider": "gemini", "brand": "Sephora India", "is_target": True,
             "started_at": "2026-11-23", "n_responses": 5, "mention_rate": 0.4}]  # fmt: skip
    monkeypatch.setattr(main.reporting, "visibility_history", lambda c: hist)
    monkeypatch.setattr(main.reporting, "pipeline_counts", lambda c: {"runs": 1})
    monkeypatch.setattr(main.reporting, "category_matrix", lambda c: [])
    monkeypatch.setattr(main.reporting, "top_opportunities", lambda c, n: [])
    monkeypatch.setattr(main.reporting, "ops_stats", lambda c: [])
    body = client.get("/api/overview").json()
    assert body["kpis"][0]["value"] == 0.4 and body["leaders"] == {"gemini": "Sephora India"}


def test_discovery_job_refuses_missing_keys(client: TestClient) -> None:
    r = client.post("/api/jobs/discovery", json={"providers": ["openai"], "limit": 1})
    assert r.status_code == 400 and "openai" in r.json()["detail"]


def test_discovery_job_runs_with_progress(client: TestClient, monkeypatch) -> None:
    def fake_discover(panel, providers, repeats, limit, prompt_ids, on_progress):
        on_progress("gemini", 1, 1)
        return ["run-1"]

    monkeypatch.setattr(main.services, "discover", fake_discover)
    job = client.post("/api/jobs/discovery", json={"providers": ["gemini"], "limit": 1}).json()
    done = wait(main.jobs, job["job_id"])
    assert done.result == {"run_ids": ["run-1"]}
    assert done.progress == {"provider": "gemini", "done": 1, "total": 1}
    assert client.get(f"/api/jobs/{job['job_id']}").json()["status"] == "done"


def test_unknown_job_is_404(client: TestClient) -> None:
    assert client.get("/api/jobs/nope").status_code == 404


def test_llm_steps_need_openai_key(client: TestClient) -> None:
    r = client.post("/api/jobs/diagnose", json={"run_id": "r", "label_sentiment": True})
    assert r.status_code == 400
    assert client.post("/api/jobs/draft", json={"opportunity_id": "o"}).status_code == 400


def test_review_validates_status(client: TestClient, monkeypatch) -> None:
    calls: list[Any] = []
    monkeypatch.setattr(main, "review_recommendation", lambda *a: calls.append(a))
    ok = client.post("/api/recommendations/r1/review", json={"status": "approved"})
    assert ok.status_code == 200 and calls[0][1:] == ("r1", "approved", "ts@x.com", "")
    bad = client.post("/api/recommendations/r1/review", json={"status": "maybe"})
    assert bad.status_code == 422


def test_run_404(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(main.queries, "run_detail", lambda c, r: None)
    assert client.get("/api/runs/x").status_code == 404


def test_panels_lists_csv_versions(client: TestClient) -> None:
    panels = client.get("/api/panels").json()
    v0 = next(p for p in panels if p["version"] == "v0")
    assert len(v0["prompts"]) == 30


def test_ask_custom_questions_runs_then_measures(client: TestClient, monkeypatch) -> None:
    seen: dict = {}

    def fake_discover(panel, providers, repeats, run_type, custom_prompts, on_progress):
        seen.update(panel=panel, run_type=run_type, texts=[p.text for p in custom_prompts])
        on_progress("gemini", 1, 1)
        return ["run-9"]

    measured: list[str] = []
    monkeypatch.setattr(main.services, "discover", fake_discover)
    monkeypatch.setattr(main.services, "diagnose_run", lambda r: measured.append(r))
    body = {"questions": ["Is Sephora India legit?", "Is Sephora India legit?"],
            "providers": ["gemini"]}  # fmt: skip
    plan = client.post("/api/ask/plan", json=body).json()
    assert plan["n_calls"] == 1  # duplicate question asked once
    job = client.post("/api/jobs/ask", json=body).json()
    done = wait(main.jobs, job["job_id"])
    assert done.status == "done" and done.result["run_ids"] == ["run-9"]
    assert seen == {"panel": "custom", "run_type": "adhoc", "texts": ["Is Sephora India legit?"]}
    assert measured == ["run-9"]


def test_ask_rejects_empty_and_short(client: TestClient) -> None:
    assert client.post("/api/jobs/ask", json={"questions": []}).status_code == 400
    assert client.post("/api/jobs/ask", json={"questions": ["hi"]}).status_code == 400


def test_ask_needs_key(client: TestClient) -> None:
    r = client.post(
        "/api/jobs/ask", json={"questions": ["Best lipstick?"], "providers": ["openai"]}
    )
    assert r.status_code == 400 and "openai" in r.json()["detail"]


def test_plan_with_hand_picked_questions(client: TestClient) -> None:
    body = {"providers": ["gemini"], "prompt_ids": ["RET-002", "SER-001"], "repeats": 3}
    plan = client.post("/api/discovery/plan", json=body).json()
    assert plan["n_prompts"] == 2 and plan["n_calls"] == 6
    bad = client.post("/api/discovery/plan", json={"providers": ["gemini"], "prompt_ids": ["X"]})
    assert bad.status_code == 400


# ---------------------------------------------------------------- PDF reports


def test_report_job_and_download(client: TestClient, monkeypatch, tmp_path) -> None:
    runs_dir, eval_dir = tmp_path / "runs", tmp_path / "evals"
    runs_dir.mkdir()
    eval_dir.mkdir()
    monkeypatch.setattr(main, "REPORT_DIRS", {"run_report": runs_dir,
                                              "evaluation_report": eval_dir})  # fmt: skip

    def fake_build(run_id, out_dir):
        assert out_dir == runs_dir / WS  # each workspace has its own report folder
        out_dir.mkdir()
        p = out_dir / f"run_report_{run_id[:8]}_20260101-000000.pdf"
        p.write_bytes(b"%PDF-1.4 test")
        return p

    import src.run_report

    monkeypatch.setattr(src.run_report, "build_run_report", fake_build)
    job = client.post("/api/jobs/report", json={"kind": "run", "run_id": "abcdef1234"}).json()
    done = wait(main.jobs, job["job_id"])
    assert done.result == {"file": "run_report_abcdef12_20260101-000000.pdf", "format": "pdf"}

    r = client.get(f"/api/reports/{done.result['file']}")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert r.headers["content-type"] == "application/pdf"
    assert "attachment" in r.headers["content-disposition"]
    assert client.get("/api/reports").json()[0]["kind"] == "run"


def test_report_download_rejects_other_files(client: TestClient) -> None:
    for name in ["..%2F.env", ".env", "run_report_x.exe", "run_report_../../secret.pdf",
                 "other_report_1.pdf"]:  # fmt: skip
        assert client.get(f"/api/reports/{name}").status_code in {400, 404}
    assert client.get("/api/reports/run_report_missing_1.pdf").status_code == 404


def test_run_report_needs_run_id(client: TestClient) -> None:
    assert client.post("/api/jobs/report", json={"kind": "run"}).status_code == 400


def test_models_endpoint_returns_insights(client: TestClient, monkeypatch) -> None:
    from src.modelling import results

    monkeypatch.setattr(results, "MODELS_DIR", results.MODELS_DIR / "__none__")
    monkeypatch.setattr(
        results, "model_insights",
        lambda models_dir=None: {"main": None, "strict": None,
                                 "robustness": {"status": "no_run", "note": "x"}},
    )  # fmt: skip
    monkeypatch.setattr(main.tenancy, "load_brands", lambda conn: [])
    body = client.get("/api/models").json()
    assert body["robustness"]["status"] == "no_run"


def test_models_hide_another_brands_results(client: TestClient, monkeypatch) -> None:
    from src.config import Brand
    from src.modelling import results

    run_ = {"dataset": {"target": "Sephora India"}, "summary": []}
    monkeypatch.setattr(results, "model_insights", lambda: {"main": run_, "strict": None})
    mine = [Brand(name="Sephora India", is_target=True, aliases=["Sephora"])]
    monkeypatch.setattr(main.tenancy, "load_brands", lambda conn: mine)
    assert client.get("/api/models").json()["main"] == run_
    other = [Brand(name="Nykaa", is_target=True, aliases=["Nykaa"])]
    monkeypatch.setattr(main.tenancy, "load_brands", lambda conn: other)
    assert client.get("/api/models").json()["main"] is None
