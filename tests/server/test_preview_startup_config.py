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
