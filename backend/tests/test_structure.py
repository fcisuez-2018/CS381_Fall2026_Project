# layers can only import from the ones below

import ast
import subprocess
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "src" / "scpp"
CORE = {"domain", "config"}
ALLOWED = {
    "domain": set(),
    "ingestion": CORE,
    "simulation": CORE,
    "spatial": CORE,
    "persistence": CORE,
    "gridfetch": CORE | {"spatial"},
    "telemetry": CORE,
    "services": CORE | {"ingestion", "simulation", "spatial", "persistence", "telemetry"},
    "api": CORE | {"services", "simulation", "telemetry"},
}


def imported_packages(path: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
        elif isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
    return {name.split(".")[1] for name in names if name.startswith("scpp.")}


def test_layers_only_import_downwards():
    wrong = [
        f"{path.relative_to(SOURCE)} imports {package}"
        for layer, allowed in ALLOWED.items() for path in (SOURCE / layer).rglob("*.py")
        for package in imported_packages(path) - allowed - {layer}
    ]
    assert wrong == []


def test_no_gui_toolkit_is_needed():
    code = "import sys, scpp.cli, scpp.api.server; print([m for m in ('tkinter', 'PyQt6', 'ee') if m in sys.modules])"
    assert subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stdout.strip() == "[]"
