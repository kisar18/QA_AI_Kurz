#!/usr/bin/env python3
"""PostToolUse hook pro automatickou aktualizaci HTML přehledu testů a assertů.

Spouští se automaticky po každé úpravě nebo vytvoření souboru v projektu
(`write_file`, `edit_file`) a tiše přegeneruje `docs/tests_assertions_overview.html`
a `docs/tests_assertions_data.json`, aby přehled zůstal vždy aktuální.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

SKIP_FILES = {
    "tests_assertions_overview.html",
    "tests_assertions_data.json",
    "run.log",
}


def _load_generate_overview():
    """Dynamicky načte funkci `generate_overview` ze sousedního skriptu bez úpravy sys.path."""
    generator_path = Path(__file__).resolve().parent / "generate_tests_assertions_overview.py"
    spec = importlib.util.spec_from_file_location("generate_tests_assertions_overview", generator_path)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return getattr(module, "generate_overview", None)


def main() -> int:
    try:
        raw_stdin = sys.stdin.read().strip()
        payload = json.loads(raw_stdin) if raw_stdin else {}
    except Exception:
        payload = {}

    try:
        tool_call = payload.get("toolCall") or {}
        args = tool_call.get("args") or {}
        target_path = str(args.get("Path") or args.get("path") or "")

        if target_path and Path(target_path).name in SKIP_FILES:
            print("{}")
            return 0

        generate_overview = _load_generate_overview()
        if callable(generate_overview):
            generate_overview(quiet=True)
    except Exception:
        # Hook nesmí nikdy zablokovat běžnou práci v projektu
        pass

    print("{}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
