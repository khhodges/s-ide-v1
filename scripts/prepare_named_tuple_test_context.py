"""Repair only a copied Namespace for the symbolic-tuple browser acceptance."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server.boot_image import generated_thread_assignment


def repair(directory):
    directory = Path(directory).resolve()
    if directory == ROOT or ROOT in directory.parents:
        raise ValueError("Tuple acceptance setup requires a disposable directory outside the workspace")
    state_path = directory / "lumps" / "ns-state.json"
    config_path = directory / "boot-config.json"
    for copied, original in (
        (state_path, ROOT / "server/lumps/ns-state.json"),
        (config_path, ROOT / "server/boot-config.json"),
    ):
        if copied.is_symlink() or copied.stat().st_nlink != 1 or copied.samefile(original):
            raise ValueError("Tuple acceptance setup requires ordinary private copies")
    config = json.loads(config_path.read_text())
    state = json.loads(state_path.read_text())
    rows = state["abstractions"]
    # This bounded acceptance keeps the copied image's original bootstrap.
    # Actor-admission experiments are not dependencies of tuple initialization.
    actors = {16: "ide.Alice", 17: "ide.Mallory"}
    changed = []
    for row in rows:
        if generated_thread_assignment(row, config):
            row["type"] = "Thread"
            changed.append(f"NS[{row['slot']}] generated Thread label")
        if row["slot"] in actors:
            if row.get("name") != actors[row["slot"]] or row.get("boot"):
                raise ValueError("Disposable actor assignment changed; review the acceptance profile")
            row.update(resident=False, boot_resident=False, load_policy="Lazy")
            changed.append(f"NS[{row['slot']}] unrelated actor left lazy")
    state_path.write_text(json.dumps(state, indent=2) + "\n")
    return changed


if __name__ == "__main__":
    for change in repair(sys.argv[1]):
        print("Disposable tuple context:", change)
