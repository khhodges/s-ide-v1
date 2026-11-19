"""The default Run action must start the complete development routing chain."""
from pathlib import Path
import tomllib


def test_run_button_starts_preview_services_without_test_suites():
    config = tomllib.loads(
        (Path(__file__).resolve().parents[2] / ".replit").read_text()
    )
    workflows = config["workflows"]
    selected = next(
        w for w in workflows["workflow"] if w["name"] == workflows["runButton"]
    )
    tasks = selected["tasks"]
    assert all(t["task"] == "workflow.run" for t in tasks)
    assert {t["args"] for t in tasks} == {
        "Church Machine IDE",
        "artifacts/church-machine-ide-introduction: web",
        "artifacts/development-image: web",
    }


def test_next_publish_keeps_public_port_binding():
    root = Path(__file__).resolve().parents[2]
    config = tomllib.loads((root / ".replit").read_text())
    public_ports = [row["localPort"] for row in config["ports"] if row["externalPort"] == 80]
    assert len(public_ports) == 1
    port = public_ports[0]
    run = config["deployment"]["run"]
    assert run[run.index("--bind") + 1] == f"0.0.0.0:{port}"
