#!/usr/bin/env python3
"""Generate the single-file hosted agents in ``hosted/`` from the shared cores in ``src/``.

Usage:
    python scripts/build_hosted.py          # rewrite hosted/*.py
    python scripts/build_hosted.py --check  # exit 1 if the files are out of date

Agentverse hosted agents are one pasted file, so the pure logic (``src/textkit.py`` plus
one ``*_core.py``) is inlined into each file, followed by the Agentverse glue from
``scripts/hosted_templates/``. Edit the cores and templates, never the generated files.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOSTED = ROOT / "hosted"
TEMPLATES = ROOT / "scripts" / "hosted_templates"

PLATFORM_IMPORTS = [
    "import hashlib",
    "import requests",
    "from uagents import Agent, Context, Protocol",
    "from uagents_core.contrib.protocols.chat import (\n    ChatAcknowledgement,\n    ChatMessage,\n    StartSessionContent,\n    TextContent,\n    chat_protocol_spec,\n)",
    "import time",
    "from datetime import datetime, timezone",
    "from typing import Any",
    "from uuid import uuid4",
]

# file name -> (title, core modules to inline, template with the agent-specific code)
SPECS = {
    "echo_agent": ("Echo Agent", ["echo_core"], "echo"),
    "bounty_finder": ("Bounty Finder Agent", ["bounty_core"], "bounty"),
    "price_alert": ("Price Alert Agent", ["price_core"], "price"),
}


def template(name: str) -> str:
    """Read one template file."""
    return (TEMPLATES / f"{name}.py.txt").read_text(encoding="utf-8")


def split_module(source: str) -> tuple[list[str], str]:
    """Split a core module into (imports to hoist, body without docstring/imports)."""
    tree = ast.parse(source)
    lines = source.splitlines()
    imports: list[str] = []
    chunks: list[str] = []
    previous_end = 0
    for index, node in enumerate(tree.body):
        start = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
        gap = [ln for ln in lines[previous_end : start - 1] if ln.strip().startswith("#")]
        previous_end = node.end_lineno
        is_docstring = (
            index == 0
            and isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        )
        if is_docstring:
            continue
        text = "\n".join(lines[start - 1 : node.end_lineno])
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module == "__future__" or module.startswith("src."):
                continue
            imports.append(text)
        elif isinstance(node, ast.Import):
            imports.append(text)
        else:
            chunks.append(("\n".join(gap) + "\n" if gap else "") + text)
    return imports, "\n\n\n".join(chunks)


def render(name: str) -> str:
    """Build the text of one hosted agent file."""
    title, core_names, tail = SPECS[name]
    all_imports = list(PLATFORM_IMPORTS)
    bodies: list[str] = []
    for module in ["textkit", *core_names]:
        imports, body = split_module((ROOT / "src" / f"{module}.py").read_text(encoding="utf-8"))
        all_imports.extend(imports)
        bodies.append(f"# ----- from src/{module}.py " + "-" * (60 - len(module)) + "\n\n" + body)
    unique = sorted(set(all_imports), key=lambda text: (text.startswith("from"), text))
    header = template("header").replace("{title}", title).replace("{imports}", "\n".join(unique))
    return (
        header + "\n\n" + "\n\n\n".join(bodies) + "\n" + template("common") + template(tail) + template("footer")
    )


def main(argv: list[str] | None = None) -> int:
    """Write (or with --check, verify) the hosted files."""
    check = "--check" in (argv if argv is not None else sys.argv[1:])
    stale: list[str] = []
    for name in SPECS:
        target = HOSTED / f"{name}.py"
        text = render(name)
        if check:
            if not target.exists() or target.read_text(encoding="utf-8") != text:
                stale.append(target.name)
        else:
            target.write_text(text, encoding="utf-8")
            print(f"wrote {target.relative_to(ROOT)} ({len(text.splitlines())} lines)")
    if stale:
        print("Out of date: " + ", ".join(stale) + ". Run: python scripts/build_hosted.py", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
