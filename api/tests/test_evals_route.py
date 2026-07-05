import json

import routes.evals as evals_route


def test_eval_summary_requires_coordinator(client):
    resp = client.get("/evals/summary")
    assert resp.status_code == 401


def test_eval_summary_404s_when_no_report_committed(client, coordinator, monkeypatch, tmp_path):
    monkeypatch.setattr(evals_route, "REPORT_JSON_PATH", tmp_path / "does-not-exist.json")
    _, token = coordinator

    resp = client.get("/evals/summary", headers={"Authorization": f"Bearer {token}"})

    assert resp.status_code == 404


def test_eval_summary_reads_committed_report(client, coordinator, monkeypatch, tmp_path):
    report = {
        "generated_at": "2026-07-05T00:00:00+00:00",
        "good_threshold": 6,
        "total": 12,
        "accuracy": 0.75,
        "precision_at_k": {"5": 0.8, "10": 0.7, "20": None},
        "distribution": {"3": {"good": 0, "bad": 2}, "8": {"good": 5, "bad": 1}},
    }
    report_path = tmp_path / "match_eval_latest.json"
    report_path.write_text(json.dumps(report))
    monkeypatch.setattr(evals_route, "REPORT_JSON_PATH", report_path)

    _, token = coordinator
    resp = client.get("/evals/summary", headers={"Authorization": f"Bearer {token}"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 12
    assert body["accuracy"] == 0.75
    assert {"k": 5, "precision": 0.8} in body["precision_at_k"]
    assert {"k": 20, "precision": None} in body["precision_at_k"]
    assert {"score": 8, "good": 5, "bad": 1} in body["distribution"]
