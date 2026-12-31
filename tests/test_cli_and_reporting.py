import json


from fde_enterprise_cdc_webhook_sync.cli import SECRET, build_adapters, main, run_demo, to_markdown

NOW = 1_767_200_000


def test_cli_demo_report(tmp_path):
    j = tmp_path / "r.json"
    m = tmp_path / "r.md"
    assert main(["--json-out", str(j), "--markdown-out", str(m)]) == 0
    report = json.loads(j.read_text())
    statuses = [r["status"] for r in report["webhook_ingestion"]]
    assert "duplicate_ignored" in statuses and statuses.count("rejected_signature") == 2
    assert report["duplicates_blocked"] == 1
    assert "Dead-Letter Queue" in m.read_text()
    assert any(a["action"] == "conflict_manual_review" for a in report["reconciliation"])
    assert "Reconciliation" in to_markdown(run_demo())
