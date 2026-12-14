"""The hosted files are generated from src/. This test fails if they are out of date."""

from __future__ import annotations

import ast
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_builder():
    spec = importlib.util.spec_from_file_location("build_hosted", ROOT / "scripts" / "build_hosted.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["build_hosted"] = module
    spec.loader.exec_module(module)
    return module


def test_hosted_files_match_the_generator() -> None:
    builder = load_builder()
    for name in builder.SPECS:
        on_disk = (ROOT / "hosted" / f"{name}.py").read_text(encoding="utf-8")
        assert on_disk == builder.render(name), f"{name}.py is stale: run python scripts/build_hosted.py"


def test_hosted_files_are_self_contained() -> None:
    """No hosted file may import from this repo's src/ package (it is pasted on its own)."""
    for path in (ROOT / "hosted").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                assert not (node.module or "").startswith("src"), f"{path.name} imports {node.module}"
            if isinstance(node, ast.Import):
                assert all(not alias.name.startswith("src") for alias in node.names)


def test_hosted_files_do_not_use_future_imports() -> None:
    """The hosting platform may add code before ours, so a __future__ import could break."""
    for path in (ROOT / "hosted").glob("*.py"):
        assert "from __future__" not in path.read_text(encoding="utf-8"), path.name
