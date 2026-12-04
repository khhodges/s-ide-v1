"""Build the canonical bridge download with its pure Genesis dependencies.

No hardware, live server, catalog or user configuration is imported. Modules
are embedded directly from reviewed source, not independently maintained copies.
"""
from pathlib import Path


MODULES = (
    "shared.bridge_connection_policy",
    "shared.namespace_header",
    "shared.genesis_image",
    "shared.genesis_framing",
    "hardware.genesis_link",
    "hardware.genesis_upload",
    "hardware.genesis_ack",
)


def bridge_download(root):
    root = Path(root)
    sources = [(name, (root / (name.replace(".", "/") + ".py")).read_text())
               for name in MODULES]
    bridge = (root / "hardware/wukong_bridge.py").read_text()
    bootstrap = (
        "#!/usr/bin/env python3\n"
        "# Canonical standalone bridge; pure Genesis support is bundled below.\n"
        "def _load_genesis_support():\n"
        "    import sys, types\n"
        "    for name in ('shared', 'hardware'):\n"
        "        if name not in sys.modules:\n"
        "            package = types.ModuleType(name)\n"
        "            package.__path__ = []\n"
        "            sys.modules[name] = package\n"
        f"    for name, source in {sources!r}:\n"
        "        module = types.ModuleType(name)\n"
        "        module.__file__ = '<bundled/' + name.replace('.', '/') + '.py>'\n"
        "        module.__package__ = name.rpartition('.')[0]\n"
        "        sys.modules[name] = module\n"
        "        exec(compile(source, module.__file__, 'exec'), module.__dict__)\n"
        "        parent, _, child = name.rpartition('.')\n"
        "        setattr(sys.modules[parent], child, module)\n"
        "_load_genesis_support()\n"
        "del _load_genesis_support\n\n"
    )
    return (bootstrap + bridge).encode("utf-8")
