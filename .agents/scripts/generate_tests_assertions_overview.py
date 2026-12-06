#!/usr/bin/env python3
"""Generátor dynamického AT/AI HTML přehledu projektu (testy, kvalita, pokrytí, běh, chyby, projekt, agentická vrstva).

Staticky analyzuje testovací soubory (`tests/`), Page Objecty (`pages/`), manuální test casy
(`manual_tests/`), User Stories (`user stories/`), výstupy běhů a chyb (`reports/`),
git stav a agentickou vrstvu (`.agents/`). Generuje interaktivní HTML přehled s auto-refreshem
po 10 s a strojově čitelný JSON snapshot.

U každého nálezu uvádí přesný soubor a číslo řádku (`soubor:řádek`), aby šlo každé číslo ověřit.

Použití:
    python .agents/scripts/generate_tests_assertions_overview.py
    python .agents/scripts/generate_tests_assertions_overview.py --quiet
    python .agents/scripts/generate_tests_assertions_overview.py --watch
    python .agents/scripts/generate_tests_assertions_overview.py --log-run "Popis běhu"
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import html
import json
import re
import subprocess
import sys
import time
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

# Zajištění UTF-8 výstupu na Windows
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


def find_project_root() -> Path:
    """Spolehlivě určí kořenový adresář projektu."""
    curr = Path(__file__).resolve().parent
    for _ in range(5):
        if (curr / "pyproject.toml").exists() or (curr / "tests").exists():
            return curr
        curr = curr.parent
    return Path(__file__).resolve().parents[2]


PROJECT_ROOT = find_project_root()
TESTS_DIR = PROJECT_ROOT / "tests"
PAGES_DIR = PROJECT_ROOT / "pages"
MANUAL_TESTS_DIR = PROJECT_ROOT / "manual_tests"
USER_STORIES_DIR = PROJECT_ROOT / "user stories"
REPORTS_DIR = PROJECT_ROOT / "reports"
DATA_DIR = PROJECT_ROOT / "data"
AGENTS_DIR = PROJECT_ROOT / ".agents"

OUTPUT_HTML = PROJECT_ROOT / "docs" / "tests_assertions_overview.html"
OUTPUT_JSON = PROJECT_ROOT / "docs" / "tests_assertions_data.json"
RUN_LOG_FILE = PROJECT_ROOT / "run.log"
PRODUCTION_BUGS_FILE = DATA_DIR / "production_bugs.json"

TC_PATTERN = re.compile(r"\[?(TC-US\d+-\d+)\]?", re.IGNORECASE)
US_PATTERN = re.compile(r"US-?(\d+)", re.IGNORECASE)

RESILIENT_LOCATOR_METHODS = {
    "get_by_test_id": "test-id",
    "get_by_role": "role",
    "get_by_label": "label",
    "get_by_placeholder": "placeholder",
    "get_by_text": "text",
    "get_by_alt_text": "alt-text",
    "get_by_title": "title",
}

DIRECT_LOCATOR_METHODS = set(RESILIENT_LOCATOR_METHODS.keys()) | {
    "locator",
    "query_selector",
    "query_selector_all",
    "eval_on_selector",
    "eval_on_selector_all",
}


# ---------------------------------------------------------------------------
# Datové modely
# ---------------------------------------------------------------------------


@dataclass
class AssertionRecord:
    """Záznam jednoho assertu uvnitř automatizovaného testu."""

    line: int
    kind: str  # "expect" | "assert" | "pytest.raises"
    matcher: str
    category: str
    negated: bool
    target: str
    code: str
    conditional: bool = False
    warnings: list[str] = field(default_factory=list)


@dataclass
class TestRecord:
    """Záznam jednoho automatizovaného testu."""

    id: str
    name: str
    class_name: str
    file: str
    area: str
    line: int
    tc_id: str
    us_id: str
    docstring: str
    markers: list[str]
    steps_count: int
    assertions: list[AssertionRecord] = field(default_factory=list)

    @property
    def warning_count(self) -> int:
        count = sum(len(a.warnings) for a in self.assertions)
        if len(self.assertions) == 0:
            count += 1
        return count


# ---------------------------------------------------------------------------
# Pomocné AST a klasifikační funkce
# ---------------------------------------------------------------------------


def _safe_unparse(node: ast.AST, source: str) -> str:
    """Vrátí zdrojový kód uzlu AST (jednořádkově a čistě)."""
    segment = ast.get_source_segment(source, node)
    if segment:
        return " ".join(line.strip() for line in segment.splitlines())
    try:
        return ast.unparse(node)
    except Exception:
        return "<unavailable>"


def _extract_expect_chain(node: ast.Call) -> tuple[bool, ast.Call | None, str, bool]:
    """Rozpozná vnější volání Playwright `expect(target).matcher(...)`."""
    if not isinstance(node.func, ast.Attribute):
        return False, None, "", False

    matcher_name = node.func.attr
    negated = matcher_name.startswith("not_")
    curr: ast.AST = node.func.value

    while isinstance(curr, ast.Attribute):
        if curr.attr in ("not_", "not"):
            negated = True
        curr = curr.value

    if (
        isinstance(curr, ast.Call)
        and isinstance(curr.func, ast.Name)
        and curr.func.id == "expect"
    ):
        return True, curr, matcher_name, negated

    return False, None, "", False


def _contains_is_visible(node: ast.AST) -> bool:
    """Zjistí, zda AST výraz obsahuje statické volání `.is_visible()`."""
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute):
            if sub.func.attr == "is_visible":
                return True
    return False


def _is_meaningless_assert(node: ast.Assert) -> str | None:
    """Odhalí assert, který nic neověřuje (konstanta nebo porovnání se sebou samým)."""
    test = node.test
    if isinstance(test, ast.Constant):
        if bool(test.value):
            return "Prázdný/triviální assert (vždy pravdivá konstanta)"
        return "Triviální assert s konstantou"
    if isinstance(test, ast.Compare) and len(test.ops) == 1 and len(test.comparators) == 1:
        if isinstance(test.ops[0], (ast.Eq, ast.Is, ast.In)):
            try:
                left = ast.dump(test.left)
                right = ast.dump(test.comparators[0])
                if left == right:
                    return "Assert porovnává hodnotu se sebou samou"
            except Exception:
                pass
    return None


def _classify_assertion(kind: str, matcher: str, target: str, code: str) -> str:
    """Zařadí assert do srozumitelné funkční kategorie."""
    m = matcher.lower()
    c = code.lower()
    t = target.lower()

    if kind == "pytest.raises":
        return "Byznysové pravidlo / API"

    if m in ("to_have_url", "not_to_have_url", "to_have_title", "not_to_have_title") or (
        kind == "assert" and ".url" in c
    ):
        return "Navigace a URL"

    if any(
        k in m
        for k in (
            "to_contain_text",
            "to_have_text",
            "to_have_value",
            "to_have_attribute",
            "to_have_css",
            "to_have_js_property",
            "to_have_class",
        )
    ):
        return "Text a hodnoty na stránce"

    if any(
        k in m
        for k in (
            "to_be_visible",
            "to_be_hidden",
            "to_be_enabled",
            "to_be_disabled",
            "to_be_focused",
            "to_be_checked",
            "to_be_editable",
            "to_be_attached",
            "to_be_in_viewport",
            "to_be_empty",
        )
    ):
        return "Viditelnost a stav UI"

    if "to_have_count" in m or (kind == "assert" and ("len(" in c or "count" in c)):
        return "Počty a kolekce"

    if kind == "assert" and any(
        k in c for k in ("status", "cookie", "token", "csrf", "scrollwidth", "clientwidth", "response", "resp")
    ):
        return "Byznysové pravidlo / API"

    if "page" in t and "url" in c:
        return "Navigace a URL"

    return "Byznysové pravidlo / API"


class TestBodyVisitor(ast.NodeVisitor):
    """AST návštěvník extrahující asserty, kroky, tvrdá čekání a lokátory mimo POM v těle testu."""

    def __init__(self, source: str, rel_file: str, test_name: str) -> None:
        self.source = source
        self.rel_file = rel_file
        self.test_name = test_name
        self.assertions: list[AssertionRecord] = []
        self.steps_count: int = 0
        self.if_depth: int = 0
        self.hard_waits: list[dict[str, Any]] = []
        self.locators_in_test: list[dict[str, Any]] = []
        self._visited_expect_inner_ids: set[int] = set()

    def visit_If(self, node: ast.If) -> None:
        self.if_depth += 1
        for stmt in node.body:
            self.visit(stmt)
        for stmt in node.orelse:
            self.visit(stmt)
        self.if_depth -= 1

    def visit_With(self, node: ast.With) -> None:
        for item in node.items:
            ctx = item.context_expr
            if isinstance(ctx, ast.Call) and self._is_pytest_raises(ctx):
                code = _safe_unparse(ctx, self.source)
                target = _safe_unparse(ctx.args[0], self.source) if ctx.args else ""
                warnings: list[str] = []
                if self.if_depth > 0:
                    warnings.append("Podmíněný assert uvnitř bloku if/else")
                self.assertions.append(
                    AssertionRecord(
                        line=ctx.lineno,
                        kind="pytest.raises",
                        matcher="pytest.raises",
                        category=_classify_assertion("pytest.raises", "pytest.raises", target, code),
                        negated=False,
                        target=target,
                        code=code,
                        conditional=self.if_depth > 0,
                        warnings=warnings,
                    )
                )
        self.generic_visit(node)

    def visit_Assert(self, node: ast.Assert) -> None:
        code = _safe_unparse(node, self.source)
        target = _safe_unparse(node.test, self.source)
        warnings: list[str] = []
        if self.if_depth > 0:
            warnings.append("Podmíněný assert uvnitř bloku if/else")
        if _contains_is_visible(node.test):
            warnings.append("Statický assert locator.is_visible() – použij web-first expect(...)")
        meaningless = _is_meaningless_assert(node)
        if meaningless:
            warnings.append(meaningless)

        self.assertions.append(
            AssertionRecord(
                line=node.lineno,
                kind="assert",
                matcher="assert",
                category=_classify_assertion("assert", "assert", target, code),
                negated=isinstance(node.test, ast.UnaryOp) and isinstance(node.test.op, ast.Not),
                target=target,
                code=code,
                conditional=self.if_depth > 0,
                warnings=warnings,
            )
        )
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        # Počítání step(...)
        if isinstance(node.func, ast.Name) and node.func.id == "step":
            self.steps_count += 1

        # Detekce natvrdo zadaného čekání (time.sleep, wait_for_timeout)
        if isinstance(node.func, ast.Attribute):
            attr = node.func.attr
            if attr == "wait_for_timeout":
                self.hard_waits.append(
                    {
                        "file": self.rel_file,
                        "line": node.lineno,
                        "test": self.test_name,
                        "kind": "wait_for_timeout",
                        "code": _safe_unparse(node, self.source),
                    }
                )
            elif (
                attr == "sleep"
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "time"
            ):
                self.hard_waits.append(
                    {
                        "file": self.rel_file,
                        "line": node.lineno,
                        "test": self.test_name,
                        "kind": "time.sleep",
                        "code": _safe_unparse(node, self.source),
                    }
                )

            # Detekce lokátorů přímo v testech mimo POM
            if attr in DIRECT_LOCATOR_METHODS:
                receiver = _safe_unparse(node.func.value, self.source)
                if receiver in ("page", "self.page") or receiver.endswith(".page") or receiver.startswith("tab_"):
                    self.locators_in_test.append(
                        {
                            "file": self.rel_file,
                            "line": node.lineno,
                            "test": self.test_name,
                            "method": attr,
                            "code": _safe_unparse(node, self.source),
                        }
                    )

        # Detekce vnějšího expect(target).matcher(...)
        is_expect, inner_call, matcher, negated = _extract_expect_chain(node)
        if is_expect and inner_call is not None:
            self._visited_expect_inner_ids.add(id(inner_call))
            target = _safe_unparse(inner_call.args[0], self.source) if inner_call.args else ""
            code = _safe_unparse(node, self.source)
            warnings: list[str] = []
            if self.if_depth > 0:
                warnings.append("Podmíněný expect(...) uvnitř bloku if/else")

            self.assertions.append(
                AssertionRecord(
                    line=node.lineno,
                    kind="expect",
                    matcher=matcher,
                    category=_classify_assertion("expect", matcher, target, code),
                    negated=negated,
                    target=target,
                    code=code,
                    conditional=self.if_depth > 0,
                    warnings=warnings,
                )
            )
            for arg in node.args:
                self.visit(arg)
            for kw in node.keywords:
                self.visit(kw.value)
            return

        if id(node) in self._visited_expect_inner_ids:
            return

        self.generic_visit(node)

    @staticmethod
    def _is_pytest_raises(node: ast.Call) -> bool:
        return (
            isinstance(node.func, ast.Attribute)
            and node.func.attr == "raises"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "pytest"
        )


def _extract_markers(decorators: list[ast.expr], source: str) -> list[str]:
    """Extrahuje pytest markery z dekorátorů funkce/třídy."""
    markers: list[str] = []
    for dec in decorators:
        text = _safe_unparse(dec, source)
        if "pytest.mark." in text:
            m = re.search(r"pytest\.mark\.([a-zA-Z0-9_]+)", text)
            if m:
                markers.append(m.group(1))
    return markers


def _extract_tc_and_us(name: str, docstring: str) -> tuple[str, str]:
    """Extrahuje TC ID (např. TC-US03-01) a US ID (např. US-03) z docstringu nebo názvu testu."""
    tc_id = ""
    us_id = ""

    m_tc = TC_PATTERN.search(docstring)
    if m_tc:
        tc_id = m_tc.group(1).upper()
    else:
        m_name = re.search(r"tc_us(\d+)_(\d+)", name, re.IGNORECASE)
        if m_name:
            tc_id = f"TC-US{m_name.group(1).zfill(2)}-{m_name.group(2).zfill(2)}"

    source_for_us = tc_id or docstring or name
    m_us = US_PATTERN.search(source_for_us)
    if m_us:
        us_id = f"US-{m_us.group(1).zfill(2)}"

    return tc_id, us_id


def parse_test_file(
    filepath: Path,
) -> tuple[list[TestRecord], list[dict[str, Any]], list[dict[str, Any]]]:
    """Analyzuje jeden testovací soubor pomocí AST."""
    source = filepath.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(filepath))

    rel_path = filepath.relative_to(PROJECT_ROOT).as_posix()
    rel_parts = filepath.relative_to(TESTS_DIR).parts
    area = rel_parts[0] if len(rel_parts) > 1 else "root"

    records: list[TestRecord] = []
    hard_waits: list[dict[str, Any]] = []
    locators_in_test: list[dict[str, Any]] = []

    def process_func(
        func_node: ast.FunctionDef | ast.AsyncFunctionDef,
        class_name: str,
        class_markers: list[str],
    ) -> None:
        if not func_node.name.startswith("test_"):
            return
        docstring = (ast.get_docstring(func_node) or "").strip()
        first_doc_line = docstring.splitlines()[0].strip() if docstring else ""
        tc_id, us_id = _extract_tc_and_us(func_node.name, docstring)

        markers = list(dict.fromkeys(class_markers + _extract_markers(func_node.decorator_list, source)))

        visitor = TestBodyVisitor(source, rel_path, func_node.name)
        for stmt in func_node.body:
            visitor.visit(stmt)
        visitor.assertions.sort(key=lambda a: a.line)

        hard_waits.extend(visitor.hard_waits)
        locators_in_test.extend(visitor.locators_in_test)

        test_id = f"{rel_path}::{class_name}::{func_node.name}" if class_name else f"{rel_path}::{func_node.name}"
        records.append(
            TestRecord(
                id=test_id,
                name=func_node.name,
                class_name=class_name,
                file=rel_path,
                area=area,
                line=func_node.lineno,
                tc_id=tc_id,
                us_id=us_id,
                docstring=first_doc_line,
                markers=markers,
                steps_count=visitor.steps_count,
                assertions=visitor.assertions,
            )
        )

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            process_func(node, "", [])
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            cls_markers = _extract_markers(node.decorator_list, source)
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    process_func(item, node.name, cls_markers)

    return records, hard_waits, locators_in_test


# ---------------------------------------------------------------------------
# Analýza lokátorů a tvrdých čekání v Page Objectech (`pages/`)
# ---------------------------------------------------------------------------


def analyze_page_objects() -> dict[str, Any]:
    """Analyzuje lokátory (odolné vs. křehké) a tvrdá čekání ve všech souborech v `pages/`."""
    resilient_counts: Counter[str] = Counter()
    fragile_counts: Counter[str] = Counter()
    fragile_findings: list[dict[str, Any]] = []
    page_hard_waits: list[dict[str, Any]] = []
    total_locators = 0

    if not PAGES_DIR.exists():
        return {
            "total": 0,
            "resilient_total": 0,
            "fragile_total": 0,
            "resilient_breakdown": [],
            "fragile_breakdown": [],
            "fragile_findings": [],
            "page_hard_waits": [],
        }

    for py_file in sorted(PAGES_DIR.rglob("*.py")):
        if "__pycache__" in py_file.parts or py_file.name == "__init__.py":
            continue
        rel_path = py_file.relative_to(PROJECT_ROOT).as_posix()
        source = py_file.read_text(encoding="utf-8")
        try:
            tree = ast.parse(source, filename=str(py_file))
        except SyntaxError:
            continue

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            attr = node.func.attr
            code = _safe_unparse(node, source)

            # Tvrdé čekání v Page Objectech
            if attr == "wait_for_timeout":
                page_hard_waits.append(
                    {"file": rel_path, "line": node.lineno, "test": "(Page Object)", "kind": "wait_for_timeout", "code": code}
                )
            elif attr == "sleep" and isinstance(node.func.value, ast.Name) and node.func.value.id == "time":
                page_hard_waits.append(
                    {"file": rel_path, "line": node.lineno, "test": "(Page Object)", "kind": "time.sleep", "code": code}
                )

            # Odolné lokátory
            if attr in RESILIENT_LOCATOR_METHODS:
                total_locators += 1
                resilient_counts[RESILIENT_LOCATOR_METHODS[attr]] += 1
            elif attr in ("locator", "query_selector", "query_selector_all"):
                total_locators += 1
                arg0 = ""
                if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                    arg0 = node.args[0].value
                else:
                    arg0 = _safe_unparse(node.args[0], source) if node.args else ""

                # Rozlišení typu CSS / XPath
                if arg0.startswith("//") or arg0.startswith("xpath=") or "xpath" in arg0.lower():
                    kind = "XPath"
                    reason = "Křehký XPath lokátor"
                elif ":nth-child" in arg0 or ":nth-of-type" in arg0:
                    kind = "CSS (:nth-child)"
                    reason = "Křehký poziční CSS selektor (:nth-child)"
                elif ">" in arg0 or len(arg0.split()) >= 3 or arg0.count(".") >= 2:
                    kind = "Dlouhý CSS selektor"
                    reason = "Křehký dlouhý/řetězený CSS selektor"
                elif attr.startswith("query_selector"):
                    kind = "query_selector"
                    reason = "Nízkoúrovňový query_selector bez auto-waiting"
                else:
                    kind = "CSS selektor"
                    reason = "Obecný CSS lokátor (preferuj data-testid nebo get_by_role)"

                fragile_counts[kind] += 1
                fragile_findings.append(
                    {
                        "file": rel_path,
                        "line": node.lineno,
                        "kind": kind,
                        "reason": reason,
                        "code": code,
                    }
                )

    return {
        "total": total_locators,
        "resilient_total": sum(resilient_counts.values()),
        "fragile_total": sum(fragile_counts.values()),
        "resilient_breakdown": [
            {"type": k, "count": v} for k, v in resilient_counts.most_common()
        ],
        "fragile_breakdown": [
            {"type": k, "count": v} for k, v in fragile_counts.most_common()
        ],
        "fragile_findings": sorted(fragile_findings, key=lambda x: (x["file"], x["line"])),
        "page_hard_waits": page_hard_waits,
    }


# ---------------------------------------------------------------------------
# Analýza pokrytí (User Stories + Manuální TC + Automatizované testy)
# ---------------------------------------------------------------------------


def collect_coverage(all_tests: list[TestRecord]) -> dict[str, Any]:
    """Sestaví matici pokrytí User Stories, poměr pozitivních/negativních testů a kritické scénáře."""
    # 1. Načtení seznamu User Stories ze specifikace
    us_titles: dict[str, str] = {}
    us_spec_file = USER_STORIES_DIR / "požadavky_ust_podle_src_kontrola.md"
    if not us_spec_file.exists():
        us_spec_file = USER_STORIES_DIR / "požadavky_ust_podle_src.md"

    if us_spec_file.exists():
        spec_text = us_spec_file.read_text(encoding="utf-8")
        for m in re.finditer(r"^#{3,4}\s+(US-\d+)\s*[:–-]\s*(.+)$", spec_text, re.MULTILINE):
            us_id = m.group(1).upper()
            us_titles[us_id] = m.group(2).strip()
        # Fallback z mindmapy, kdyby některá US neměla #### nadpis
        for m in re.finditer(r"^\s+(US-\d+)\s+(.+)$", spec_text, re.MULTILINE):
            us_id = m.group(1).upper()
            us_titles.setdefault(us_id, m.group(2).strip())

    # 2. Načtení manuálních TC (typ: Pozitivní/Negativní/Hraniční, priorita: High/Medium/Low)
    tc_meta: dict[str, dict[str, str]] = {}
    us_manual_tcs: dict[str, list[str]] = {}

    if MANUAL_TESTS_DIR.exists():
        for md_file in sorted(MANUAL_TESTS_DIR.glob("TC_US-*.md")):
            content = md_file.read_text(encoding="utf-8")
            sections = re.split(r"(?=^###\s+\[TC-US\d+-\d+\])", content, flags=re.MULTILINE)
            for sec in sections:
                hdr = re.match(r"^###\s+\[(TC-US\d+-\d+)\]\s*(.+)", sec.strip())
                if not hdr:
                    continue
                tc_id = hdr.group(1).upper()
                title = hdr.group(2).strip()
                m_us = US_PATTERN.search(tc_id)
                us_id = f"US-{m_us.group(1).zfill(2)}" if m_us else ""
                m_type = re.search(r"\*\*Typ testu:\*\*\s*([^\r\n]+)", sec)
                m_prio = re.search(r"\*\*Priorita:\*\*\s*([^\r\n]+)", sec)
                raw_type = m_type.group(1).strip() if m_type else "Neuvedeno"
                raw_prio = m_prio.group(1).strip() if m_prio else "Medium"

                # Normalizace typu
                tl = raw_type.lower()
                if "negat" in tl or "bezpeč" in tl:
                    norm_type = "Negativní"
                elif "hranič" in tl or "edge" in tl:
                    norm_type = "Hraniční"
                elif "pozit" in tl:
                    norm_type = "Pozitivní"
                else:
                    norm_type = raw_type

                tc_meta[tc_id] = {
                    "tc_id": tc_id,
                    "us_id": us_id,
                    "title": title,
                    "type": norm_type,
                    "priority": raw_prio,
                    "manual_file": md_file.relative_to(PROJECT_ROOT).as_posix(),
                }
                if us_id:
                    us_manual_tcs.setdefault(us_id, []).append(tc_id)

    # 3. Mapování automatizovaných testů na US a TC
    tests_by_us: dict[str, list[TestRecord]] = {}
    tests_by_tc: dict[str, list[TestRecord]] = {}
    for t in all_tests:
        if t.us_id:
            tests_by_us.setdefault(t.us_id, []).append(t)
        if t.tc_id:
            tests_by_tc.setdefault(t.tc_id, []).append(t)

    # Doplnit případné US z testů, které nejsou ve specifikaci
    for us_id in tests_by_us:
        us_titles.setdefault(us_id, us_id)

    # 4. Sestavení stavu každé User Story
    user_stories_list: list[dict[str, Any]] = []
    status_counts: Counter[str] = Counter()

    sorted_us_ids = sorted(
        us_titles.keys(),
        key=lambda u: int(re.search(r"\d+", u).group(0)) if re.search(r"\d+", u) else 999,
    )

    for us_id in sorted_us_ids:
        manual_tcs = us_manual_tcs.get(us_id, [])
        us_tests = tests_by_us.get(us_id, [])
        covered_tcs = {t.tc_id for t in us_tests if t.tc_id}
        missing_tcs = [tc for tc in manual_tcs if tc not in covered_tcs]
        skipped_tests = [t for t in us_tests if "skip" in t.markers]

        if len(manual_tcs) == 0 and len(us_tests) == 0:
            status = "mimo rozsah"
            status_note = "Funkce není v aplikaci implementována ani specifikována v manuálních TC"
        elif len(us_tests) == 0:
            status = "chybí test"
            status_note = f"Chybí všechny automatizované testy ({len(manual_tcs)} TC)"
        elif len(missing_tcs) > 0 or len(skipped_tests) > 0:
            status = "částečně"
            parts = []
            if missing_tcs:
                parts.append(f"chybí {len(missing_tcs)} TC")
            if skipped_tests:
                parts.append(f"{len(skipped_tests)} skip/blokováno")
            status_note = ", ".join(parts)
        else:
            status = "plně"
            status_note = f"Všech {len(manual_tcs) or len(us_tests)} TC pokryto"

        status_counts[status] += 1

        test_items = []
        for t in us_tests:
            meta = tc_meta.get(t.tc_id, {})
            test_items.append(
                {
                    "name": t.name,
                    "tc_id": t.tc_id,
                    "file": t.file,
                    "line": t.line,
                    "assertions": len(t.assertions),
                    "type": meta.get("type", "Pozitivní"),
                    "priority": meta.get("priority", "Medium"),
                    "markers": t.markers,
                }
            )

        user_stories_list.append(
            {
                "us_id": us_id,
                "title": us_titles[us_id],
                "status": status,
                "status_note": status_note,
                "manual_tc_count": len(manual_tcs),
                "automated_test_count": len(us_tests),
                "missing_tcs": missing_tcs,
                "tests": test_items,
            }
        )

    # 5. Poměr pozitivních vs. negativních/hraničních testů
    type_counts: Counter[str] = Counter()
    for t in all_tests:
        meta = tc_meta.get(t.tc_id)
        if meta:
            type_counts[meta["type"]] += 1
        else:
            # Fallback heuristika z názvu testu
            nl = t.name.lower()
            if any(k in nl for k in ("invalid", "error", "fail", "reject", "block", "deny", "unauth", "wrong", "missing", "empty")):
                type_counts["Negativní"] += 1
            else:
                type_counts["Pozitivní"] += 1

    # 6. Kritické byznysové scénáře (High priorita v manuálních TC)
    critical_scenarios: list[dict[str, Any]] = []
    for tc_id, meta in sorted(tc_meta.items()):
        if "high" in meta["priority"].lower():
            matched_tests = tests_by_tc.get(tc_id, [])
            first_t = matched_tests[0] if matched_tests else None
            critical_scenarios.append(
                {
                    "tc_id": tc_id,
                    "us_id": meta["us_id"],
                    "title": meta["title"],
                    "type": meta["type"],
                    "covered": len(matched_tests) > 0,
                    "skipped": bool(first_t and "skip" in first_t.markers),
                    "file": first_t.file if first_t else meta["manual_file"],
                    "line": first_t.line if first_t else 1,
                    "test_name": first_t.name if first_t else "",
                }
            )

    total_us = len(user_stories_list)
    full_pct = round((status_counts["plně"] / total_us) * 100, 1) if total_us else 0.0

    return {
        "total_us": total_us,
        "status_counts": {
            "plně": status_counts["plně"],
            "částečně": status_counts["částečně"],
            "chybí test": status_counts["chybí test"],
            "mimo rozsah": status_counts["mimo rozsah"],
        },
        "full_coverage_pct": full_pct,
        "type_ratio": {
            "Pozitivní": type_counts["Pozitivní"],
            "Negativní": type_counts["Negativní"],
            "Hraniční": type_counts["Hraniční"],
        },
        "critical_total": len(critical_scenarios),
        "critical_covered": sum(1 for c in critical_scenarios if c["covered"] and not c["skipped"]),
        "critical_scenarios": critical_scenarios,
        "user_stories": user_stories_list,
    }


# ---------------------------------------------------------------------------
# Běh testů (poslední běh + flaky) a Chyby (report + produkce)
# ---------------------------------------------------------------------------


def _extract_file_line_from_traceback(traceback_text: str, default_file: str) -> tuple[str, int]:
    """Vytáhne z tracebacku přesný soubor a řádek v `tests/`."""
    if traceback_text:
        matches = re.findall(r"(tests[\\/][^\s:]+\.py):(\d+)", traceback_text)
        if matches:
            f, ln = matches[-1]
            return f.replace("\\", "/"), int(ln)
    return default_file.replace("\\", "/"), 1


def collect_run_info(all_tests: list[TestRecord]) -> dict[str, Any]:
    """Načte výsledky posledního běhu z `reports/test_run_data.json` a případnou historii flaky testů."""
    run_file = REPORTS_DIR / "test_run_data.json"
    test_line_map = {t.name: (t.file, t.line) for t in all_tests}

    if not run_file.exists():
        return {
            "available": False,
            "source_file": "reports/test_run_data.json",
            "timestamp": "",
            "total": 0,
            "passed": 0,
            "failed": 0,
            "skipped": 0,
            "pass_rate": 0.0,
            "environment": {},
            "failed_tests": [],
            "flaky_tests": [],
            "flaky_note": "Zatím neexistuje záznam z běhu testů.",
        }

    data = json.loads(run_file.read_text(encoding="utf-8"))
    total = int(data.get("total", 0))
    passed = int(data.get("passed", 0))
    failed = int(data.get("failed", 0))
    skipped = int(data.get("skipped", 0))
    pass_rate = round((passed / total) * 100, 1) if total else 0.0

    failed_list: list[dict[str, Any]] = []
    for ft in data.get("failed_tests", []):
        raw_name = ft.get("name", "")
        base_name = raw_name.split("[")[0]
        tb = ft.get("traceback", "") or ft.get("error_message", "")
        f_path, f_line = _extract_file_line_from_traceback(tb, ft.get("file", ""))
        if f_line == 1 and base_name in test_line_map:
            f_path, f_line = test_line_map[base_name]

        # Stručný 1řádkový výtah chyby
        err_line = ""
        for ln in (ft.get("error_message", "") or "").splitlines():
            s = ln.strip()
            if s.startswith("E ") or "AssertionError" in s or "TimeoutError" in s:
                err_line = s.lstrip("E ").strip()
                break
        if not err_line:
            err_line = (ft.get("error_message", "") or "").splitlines()[-1].strip() if ft.get("error_message") else ""

        failed_list.append(
            {
                "name": raw_name,
                "file": f_path,
                "line": f_line,
                "docstring": ft.get("docstring", ""),
                "error_summary": err_line[:220],
                "evidence": ft.get("evidence", ""),
            }
        )

    # Volitelná detekce flaky testů z historie běhů (`reports/run_history.json`)
    flaky_tests: list[dict[str, Any]] = []
    history_file = REPORTS_DIR / "run_history.json"
    if history_file.exists():
        try:
            hist = json.loads(history_file.read_text(encoding="utf-8"))
            if isinstance(hist, list):
                flaky_tests = hist
        except Exception:
            pass

    return {
        "available": True,
        "source_file": run_file.relative_to(PROJECT_ROOT).as_posix(),
        "timestamp": data.get("timestamp", ""),
        "total": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "pass_rate": pass_rate,
        "environment": data.get("environment", {}),
        "failed_tests": failed_list,
        "flaky_tests": flaky_tests,
        "flaky_note": (
            f"Detekováno {len(flaky_tests)} nestabilních (flaky) testů."
            if flaky_tests
            else "0 detekovaných náhodně padajících (flaky) testů. Pro průběžné sledování lze doplnit reports/run_history.json."
        ),
    }


def _infer_bug_severity(bug: dict[str, Any]) -> str:
    """Určí závažnost chyby z pole `severity` nebo heuristikou podle dopadu a oblasti."""
    if bug.get("severity"):
        return str(bug["severity"])
    text = f"{bug.get('test_file', '')} {bug.get('title', '')} {bug.get('actual_result', '')}".lower()
    if any(k in text for k in ("security", "rbac", "csrf", "logout", "privátní", "user enumeration", "500")):
        return "Kritická"
    if any(k in text for k in ("auth", "login", "register", "hesl", "rate_limit", "enroll", "kapacit")):
        return "Vysoká"
    if any(k in text for k in ("profile", "course", "loading", "404")):
        return "Střední"
    return "Nízká"


def collect_bugs(all_tests: list[TestRecord]) -> dict[str, Any]:
    """Načte chyby z `reports/bug_reports.json` a ruční evidenci produkčních chyb z `data/production_bugs.json`."""
    bug_file = REPORTS_DIR / "bug_reports.json"
    test_line_map = {t.name: (t.file, t.line) for t in all_tests}

    report_bugs: list[dict[str, Any]] = []
    severity_counts: Counter[str] = Counter()

    if bug_file.exists():
        try:
            raw_bugs = json.loads(bug_file.read_text(encoding="utf-8"))
        except Exception:
            raw_bugs = []
        for b in raw_bugs:
            base_name = str(b.get("test_name", "")).split("[")[0]
            f_path, f_line = _extract_file_line_from_traceback(b.get("stacktrace", ""), b.get("test_file", ""))
            if f_line == 1 and base_name in test_line_map:
                f_path, f_line = test_line_map[base_name]
            sev = _infer_bug_severity(b)
            severity_counts[sev] += 1
            report_bugs.append(
                {
                    "id": b.get("id", ""),
                    "title": b.get("title", ""),
                    "severity": sev,
                    "status": b.get("status", "FAILED"),
                    "file": f_path,
                    "line": f_line,
                    "actual_result": str(b.get("actual_result", ""))[:220],
                    "evidence": b.get("evidence", ""),
                }
            )

    # Ruční vstup: chyby uniklé do produkce
    prod_data: dict[str, Any] = {
        "source_file": PRODUCTION_BUGS_FILE.relative_to(PROJECT_ROOT).as_posix(),
        "last_updated": "Neuvedeno",
        "updated_by": "—",
        "note": "Doplňte chyby uniklé do produkce do souboru data/production_bugs.json.",
        "bugs": [],
    }
    if PRODUCTION_BUGS_FILE.exists():
        try:
            loaded = json.loads(PRODUCTION_BUGS_FILE.read_text(encoding="utf-8"))
            prod_data["last_updated"] = loaded.get("last_updated", "Neuvedeno")
            prod_data["updated_by"] = loaded.get("updated_by", "—")
            prod_data["note"] = loaded.get("note", prod_data["note"])
            prod_data["bugs"] = loaded.get("bugs", [])
        except Exception:
            pass

    return {
        "report_source": bug_file.relative_to(PROJECT_ROOT).as_posix() if bug_file.exists() else "",
        "report_total": len(report_bugs),
        "severity_counts": {
            "Kritická": severity_counts["Kritická"],
            "Vysoká": severity_counts["Vysoká"],
            "Střední": severity_counts["Střední"],
            "Nízká": severity_counts["Nízká"],
        },
        "report_bugs": report_bugs,
        "production": prod_data,
    }


# ---------------------------------------------------------------------------
# Projekt (tech stack, git stav, soubory, dokumentace)
# ---------------------------------------------------------------------------


def _run_git(args: list[str]) -> str:
    """Bezpečně spustí git příkaz v kořeni projektu."""
    try:
        res = subprocess.run(
            ["git", *args],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=5,
        )
        return res.stdout.strip() if res.returncode == 0 else ""
    except Exception:
        return ""


def collect_project_info(all_tests: list[TestRecord]) -> dict[str, Any]:
    """Shromáždí informace o tech stacku, testovacích souborech, gitu a dokumentaci."""
    # Tech stack z pyproject.toml
    pyproject_path = PROJECT_ROOT / "pyproject.toml"
    dependencies: list[str] = []
    python_req = ">=3.10"
    if pyproject_path.exists():
        text = pyproject_path.read_text(encoding="utf-8")
        m_py = re.search(r'requires-python\s*=\s*"([^"]+)"', text)
        if m_py:
            python_req = m_py.group(1)
        m_deps = re.search(r"dependencies\s*=\s*\[(.*?)\]", text, re.DOTALL)
        if m_deps:
            dependencies = re.findall(r'"([^"]+)"', m_deps.group(1))

    # Poslední commit
    commit_raw = _run_git(["log", "-1", "--format=%h|%ad|%an|%s", "--date=format:%Y-%m-%d %H:%M"])
    last_commit = {"hash": "—", "date": "—", "author": "—", "message": "Git repozitář nedostupný"}
    if commit_raw and "|" in commit_raw:
        parts = commit_raw.split("|", 3)
        if len(parts) == 4:
            last_commit = {
                "hash": parts[0],
                "date": parts[1],
                "author": parts[2],
                "message": parts[3],
            }

    branch = _run_git(["rev-parse", "--abbrev-ref", "HEAD"]) or "—"

    # Necommitnuté změny
    status_raw = _run_git(["status", "--short"])
    uncommitted: list[dict[str, str]] = []
    for line in status_raw.splitlines():
        if len(line) >= 4:
            uncommitted.append({"status": line[:2].strip() or "?", "file": line[3:].strip()})

    # Přehled testovacích souborů
    file_stats: dict[str, dict[str, Any]] = {}
    for t in all_tests:
        entry = file_stats.setdefault(
            t.file, {"file": t.file, "area": t.area, "tests": 0, "assertions": 0}
        )
        entry["tests"] += 1
        entry["assertions"] += len(t.assertions)

    # Dokumentace v repozitáři
    docs_files: list[dict[str, str]] = []
    for rel_candidate in ("AGENTS.md", "README.md", "TEST_OVERVIEW.md"):
        p = PROJECT_ROOT / rel_candidate
        if p.exists():
            docs_files.append({"file": rel_candidate, "group": "Kořen projektu"})
    for folder_name, label in (
        ("docs", "Přehledy a reporty (docs/)"),
        ("user stories", "Specifikace (user stories/)"),
        ("plans", "Plány (plans/)"),
    ):
        folder = PROJECT_ROOT / folder_name
        if folder.exists():
            for f in sorted(folder.iterdir()):
                if f.is_file() and f.suffix.lower() in (".md", ".html"):
                    docs_files.append({"file": f.relative_to(PROJECT_ROOT).as_posix(), "group": label})
    if MANUAL_TESTS_DIR.exists():
        mc = len(list(MANUAL_TESTS_DIR.glob("TC_*.md")))
        docs_files.append({"file": f"manual_tests/ ({mc} souborů TC_US-*.md)", "group": "Manuální Test Casy"})

    return {
        "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "requires_python": python_req,
        "dependencies": dependencies,
        "branch": branch,
        "last_commit": last_commit,
        "uncommitted_count": len(uncommitted),
        "uncommitted": uncommitted,
        "test_files": sorted(file_stats.values(), key=lambda x: (x["area"], x["file"])),
        "docs_files": docs_files,
    }


# ---------------------------------------------------------------------------
# Agentická vrstva (hooky, skilly, subagenti)
# ---------------------------------------------------------------------------


def _parse_frontmatter(md_text: str) -> dict[str, str]:
    """Jednoduše extrahuje `name` a `description` z YAML frontmatteru markdown souboru."""
    result: dict[str, str] = {}
    m = re.match(r"^---\s*\n(.*?)\n---", md_text, re.DOTALL)
    if not m:
        return result
    block = m.group(1)
    m_name = re.search(r"^name:\s*(.+)$", block, re.MULTILINE)
    if m_name:
        result["name"] = m_name.group(1).strip().strip("\"'")
    # Podpora jednořádkového i víceřádkového (>-) description
    m_desc = re.search(r"^description:\s*(?:>-?\s*\n((?:\s+.+\n?)+)|(.+))$", block, re.MULTILINE)
    if m_desc:
        raw = m_desc.group(1) if m_desc.group(1) else m_desc.group(2)
        result["description"] = " ".join(ln.strip() for ln in raw.splitlines()).strip().strip("\"'")
    return result


def collect_agentic_layer() -> dict[str, Any]:
    """Načte definice hooků, skillů a subagentů z `.agents/` a popíše, co který hlídá."""
    hooks: list[dict[str, Any]] = []
    hooks_file = AGENTS_DIR / "hooks.json"
    if hooks_file.exists():
        try:
            raw_hooks = json.loads(hooks_file.read_text(encoding="utf-8"))
            hooks_text = hooks_file.read_text(encoding="utf-8")
            for hook_name, events in raw_hooks.items():
                # Zjištění řádku v hooks.json
                ln = 1
                for idx, line in enumerate(hooks_text.splitlines(), 1):
                    if f'"{hook_name}"' in line:
                        ln = idx
                        break
                for event_name, handlers in events.items():
                    for h in handlers:
                        matcher = h.get("matcher", "*")
                        cmds = [c.get("command", "") for c in h.get("hooks", [])] if "hooks" in h else [h.get("command", "")]
                        cmd_str = " && ".join(c for c in cmds if c)
                        if "bug_reporting" in hook_name:
                            guards = "Hlídá Definition of Done (DoD) pro bug reporting před ukončením běhu agenta."
                        elif "test-assert-tracker" in hook_name:
                            guards = "Automaticky přegeneruje přehled testů a assertů po každém zápisu/úpravě souboru."
                        else:
                            guards = f"Spouští automatickou kontrolu při události {event_name}."
                        hooks.append(
                            {
                                "name": hook_name,
                                "event": event_name,
                                "matcher": matcher,
                                "command": cmd_str,
                                "guards": guards,
                                "file": hooks_file.relative_to(PROJECT_ROOT).as_posix(),
                                "line": ln,
                            }
                        )
        except Exception:
            pass

    skills: list[dict[str, Any]] = []
    skills_dir = AGENTS_DIR / "skills"
    if skills_dir.exists():
        for skill_md in sorted(skills_dir.glob("*/SKILL.md")):
            text = skill_md.read_text(encoding="utf-8")
            fm = _parse_frontmatter(text)
            scripts = [
                s.name
                for s in sorted((skill_md.parent / "scripts").glob("*.py"))
            ] if (skill_md.parent / "scripts").exists() else []
            skills.append(
                {
                    "name": fm.get("name", skill_md.parent.name),
                    "guards": fm.get("description", "Projektový skill"),
                    "scripts": scripts,
                    "file": skill_md.relative_to(PROJECT_ROOT).as_posix(),
                    "line": 1,
                }
            )

    subagents: list[dict[str, Any]] = []
    agents_subdir = AGENTS_DIR / "agents"
    if agents_subdir.exists():
        for agent_md in sorted(agents_subdir.glob("*.md")):
            text = agent_md.read_text(encoding="utf-8")
            fm = _parse_frontmatter(text)
            subagents.append(
                {
                    "name": fm.get("name", agent_md.stem),
                    "guards": fm.get("description", "Specializovaný sub-agent"),
                    "file": agent_md.relative_to(PROJECT_ROOT).as_posix(),
                    "line": 1,
                }
            )

    return {
        "hooks": hooks,
        "skills": skills,
        "subagents": subagents,
    }


def read_last_run_log() -> dict[str, str]:
    """Načte poslední neprázdný řádek z `run.log` pro zobrazení v hlavičce."""
    if not RUN_LOG_FILE.exists():
        return {"raw": "Soubor run.log zatím neexistuje.", "timestamp": "—", "message": "Bez záznamu"}
    lines = [ln.strip() for ln in RUN_LOG_FILE.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not lines:
        return {"raw": "Soubor run.log je prázdný.", "timestamp": "—", "message": "Bez záznamu"}
    last = lines[-1]
    m = re.match(r"^\[([^\]]+)\]\s*(.+)$", last)
    if m:
        return {"raw": last, "timestamp": m.group(1), "message": m.group(2)}
    return {"raw": last, "timestamp": "—", "message": last}


# ---------------------------------------------------------------------------
# Agregace všech sekcí
# ---------------------------------------------------------------------------


def collect_all_data() -> tuple[list[TestRecord], dict[str, Any]]:
    """Shromáždí kompletní data pro všechny sekce AT/AI přehledu."""
    test_files = sorted(TESTS_DIR.rglob("test_*.py"))
    all_tests: list[TestRecord] = []
    all_hard_waits: list[dict[str, Any]] = []
    all_locators_in_tests: list[dict[str, Any]] = []

    for tf in test_files:
        if "__pycache__" in tf.parts:
            continue
        recs, h_waits, locs = parse_test_file(tf)
        all_tests.extend(recs)
        all_hard_waits.extend(h_waits)
        all_locators_in_tests.extend(locs)

    # Analýza POM lokátorů a případných tvrdých čekání v pages/
    pom_analysis = analyze_page_objects()
    all_hard_waits.extend(pom_analysis["page_hard_waits"])
    all_hard_waits.sort(key=lambda x: (x["file"], x["line"]))
    all_locators_in_tests.sort(key=lambda x: (x["file"], x["line"]))

    # Základní agregace testů a assertů
    total_tests = len(all_tests)
    total_files = len(test_files)
    all_assertions = [a for t in all_tests for a in t.assertions]
    total_assertions = len(all_assertions)

    kind_counts = Counter(a.kind for a in all_assertions)
    matcher_counts = Counter(a.matcher for a in all_assertions)
    category_counts = Counter(a.category for a in all_assertions)
    area_test_counts = Counter(t.area for t in all_tests)
    area_assert_counts: Counter[str] = Counter()
    for t in all_tests:
        area_assert_counts[t.area] += len(t.assertions)

    tests_without_assertions_list = [
        {"file": t.file, "line": t.line, "test": t.name, "reason": "Test neobsahuje žádné ověření (0 assertů)"}
        for t in all_tests
        if len(t.assertions) == 0
    ]
    meaningless_asserts: list[dict[str, Any]] = []
    quality_assert_warnings: list[dict[str, Any]] = []
    for t in all_tests:
        for a in t.assertions:
            for w in a.warnings:
                item = {
                    "file": t.file,
                    "line": a.line,
                    "test": t.name,
                    "reason": w,
                    "code": a.code,
                }
                quality_assert_warnings.append(item)
                if "Prázdný" in w or "Triviální" in w or "sebou samou" in w:
                    meaningless_asserts.append(item)

    conditional_assertions = sum(1 for a in all_assertions if a.conditional)
    warning_assertions = sum(1 for a in all_assertions if a.warnings)
    total_warnings = sum(t.warning_count for t in all_tests)
    avg_assertions = round(total_assertions / total_tests, 2) if total_tests else 0.0

    # Obsahový hash pro detekci změn
    digest_payload = json.dumps(
        [asdict(t) for t in all_tests],
        sort_keys=True,
        ensure_ascii=False,
    ).encode("utf-8")
    content_hash = hashlib.sha256(digest_payload).hexdigest()[:10]

    # Další sekce přehledu
    coverage = collect_coverage(all_tests)
    run_info = collect_run_info(all_tests)
    bugs = collect_bugs(all_tests)
    project = collect_project_info(all_tests)
    agentic = collect_agentic_layer()
    last_run_log = read_last_run_log()

    quality = {
        "assertion_categories": [
            {"category": cat, "count": cnt} for cat, cnt in category_counts.most_common()
        ],
        "meaningless_asserts": meaningless_asserts,
        "tests_without_assertions": tests_without_assertions_list,
        "assert_warnings": quality_assert_warnings,
        "hard_waits": all_hard_waits,
        "locators_in_tests": all_locators_in_tests,
        "pom_locators": {
            "total": pom_analysis["total"],
            "resilient_total": pom_analysis["resilient_total"],
            "fragile_total": pom_analysis["fragile_total"],
            "resilient_pct": round((pom_analysis["resilient_total"] / pom_analysis["total"]) * 100, 1)
            if pom_analysis["total"]
            else 100.0,
            "resilient_breakdown": pom_analysis["resilient_breakdown"],
            "fragile_breakdown": pom_analysis["fragile_breakdown"],
            "fragile_findings": pom_analysis["fragile_findings"],
        },
        "total_quality_findings": (
            len(quality_assert_warnings)
            + len(tests_without_assertions_list)
            + len(all_hard_waits)
            + len(all_locators_in_tests)
            + pom_analysis["fragile_total"]
        ),
    }

    summary = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "content_hash": content_hash,
        "last_run_log": last_run_log,
        "total_files": total_files,
        "total_tests": total_tests,
        "total_assertions": total_assertions,
        "avg_assertions_per_test": avg_assertions,
        "expect_count": kind_counts.get("expect", 0),
        "assert_count": kind_counts.get("assert", 0),
        "pytest_raises_count": kind_counts.get("pytest.raises", 0),
        "tests_without_assertions": len(tests_without_assertions_list),
        "conditional_assertions": conditional_assertions,
        "warning_assertions": warning_assertions,
        "total_warnings": total_warnings,
        "areas": sorted(
            [
                {
                    "name": area,
                    "tests": area_test_counts[area],
                    "assertions": area_assert_counts[area],
                }
                for area in area_test_counts
            ],
            key=lambda x: (-x["assertions"], x["name"]),
        ),
        "top_matchers": [
            {"matcher": m, "count": c} for m, c in matcher_counts.most_common(12)
        ],
    }

    payload = {
        "summary": summary,
        "quality": quality,
        "coverage": coverage,
        "run_info": run_info,
        "bugs": bugs,
        "project": project,
        "agentic": agentic,
        "tests": [asdict(t) for t in all_tests],
    }
    return all_tests, payload


def collect_all_tests() -> tuple[list[TestRecord], dict[str, Any]]:
    """Zpětně kompatibilní rozhraní vracející (tests, summary)."""
    tests, payload = collect_all_data()
    return tests, payload["summary"]


# ---------------------------------------------------------------------------
# Generování přehledného, vícezáložkového HTML reportu
# ---------------------------------------------------------------------------


def render_html(payload: dict[str, Any]) -> str:
    """Vygeneruje samostatný interaktivní HTML AT/AI přehled s auto-refreshem po 10 s."""
    summary = payload["summary"]
    json_data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")

    generated_at = html.escape(summary["generated_at"])
    content_hash = html.escape(summary["content_hash"])
    last_log_raw = html.escape(summary["last_run_log"]["raw"])

    return f"""<!DOCTYPE html>
<html lang="cs">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>AT/AI Přehled projektu – Kvalita testů, pokrytí a stav</title>
  <style>
    :root {{
      --bg: #0f172a;
      --surface: #1e293b;
      --surface-2: #273549;
      --border: #334155;
      --text: #f1f5f9;
      --muted: #94a3b8;
      --accent: #38bdf8;
      --accent-2: #818cf8;
      --green: #34d399;
      --amber: #fbbf24;
      --red: #f87171;
      --code-bg: #0b1220;
      --radius: 12px;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
      padding: 20px 24px 48px;
    }}
    .container {{ max-width: 1460px; margin: 0 auto; }}

    /* Hlavička */
    header {{
      display: flex;
      flex-direction: column;
      gap: 12px;
      margin-bottom: 18px;
      padding: 18px 22px;
      background: linear-gradient(135deg, #1e293b 0%, #172554 100%);
      border: 1px solid var(--border);
      border-radius: var(--radius);
    }}
    .header-top {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 14px;
    }}
    header h1 {{ font-size: 1.5rem; font-weight: 700; letter-spacing: -0.02em; }}
    header .subtitle {{ color: var(--muted); font-size: 0.88rem; margin-top: 3px; }}
    .runlog-strip {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
      padding: 8px 12px;
      background: rgba(11, 18, 32, 0.72);
      border: 1px solid var(--border);
      border-radius: 8px;
      font-size: 0.82rem;
      color: var(--muted);
    }}
    .runlog-strip strong {{ color: var(--accent); }}
    .runlog-strip code {{
      color: var(--text);
      font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
      font-size: 0.8rem;
      word-break: break-word;
    }}

    .refresh-panel {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 10px;
      background: rgba(15, 23, 42, 0.65);
      border: 1px solid var(--border);
      padding: 8px 12px;
      border-radius: 10px;
      font-size: 0.83rem;
    }}
    .pulse-dot {{
      width: 9px; height: 9px; border-radius: 50%;
      background: var(--green); box-shadow: 0 0 8px var(--green);
      animation: pulse 2s infinite;
    }}
    .pulse-dot.paused {{ background: var(--amber); box-shadow: none; animation: none; }}
    @keyframes pulse {{
      0%, 100% {{ opacity: 1; transform: scale(1); }}
      50% {{ opacity: 0.45; transform: scale(0.85); }}
    }}
    .btn {{
      background: var(--surface-2); color: var(--text);
      border: 1px solid var(--border); padding: 6px 11px;
      border-radius: 8px; font-size: 0.8rem; cursor: pointer;
      transition: background 0.15s, border-color 0.15s;
    }}
    .btn:hover {{ background: #334155; border-color: var(--accent); }}
    .btn-primary {{ background: #0284c7; border-color: #0ea5e9; }}
    .btn-primary:hover {{ background: #0369a1; }}

    /* KPI pruh */
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(195px, 1fr));
      gap: 12px;
      margin-bottom: 18px;
    }}
    .kpi-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 14px 16px;
    }}
    .kpi-label {{
      color: var(--muted);
      font-size: 0.76rem;
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }}
    .kpi-value {{
      font-size: 1.7rem;
      font-weight: 700;
      margin-top: 4px;
      color: var(--accent);
    }}
    .kpi-sub {{ font-size: 0.79rem; color: var(--muted); margin-top: 3px; }}
    .kpi-value.ok {{ color: var(--green); }}
    .kpi-value.warn {{ color: var(--amber); }}
    .kpi-value.danger {{ color: var(--red); }}

    /* Navigační záložky */
    .tab-bar {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-bottom: 18px;
      padding: 10px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
    }}
    .tab-btn {{
      display: inline-flex;
      align-items: center;
      gap: 7px;
      background: transparent;
      color: var(--muted);
      border: 1px solid transparent;
      padding: 8px 13px;
      border-radius: 9px;
      font-size: 0.86rem;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.15s;
    }}
    .tab-btn:hover {{ background: var(--surface-2); color: var(--text); }}
    .tab-btn.active {{
      background: #0284c7;
      color: #fff;
      border-color: #38bdf8;
    }}
    .tab-tag {{
      font-size: 0.67rem;
      font-weight: 700;
      padding: 1px 6px;
      border-radius: 999px;
      text-transform: uppercase;
      letter-spacing: 0.03em;
    }}
    .tab-tag.core {{ background: rgba(56, 189, 248, 0.18); color: #7dd3fc; }}
    .tab-tag.ext {{ background: rgba(148, 163, 184, 0.16); color: var(--muted); }}
    .tab-btn.active .tab-tag {{ background: rgba(255, 255, 255, 0.2); color: #fff; }}

    .tab-panel {{ display: none; }}
    .tab-panel.active {{ display: block; }}

    .section-intro {{
      color: var(--muted);
      font-size: 0.88rem;
      margin-bottom: 16px;
      padding: 10px 14px;
      background: rgba(30, 41, 59, 0.7);
      border-left: 3px solid var(--accent);
      border-radius: 0 8px 8px 0;
    }}

    /* Panely a grafy */
    .grid-2 {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(400px, 1fr));
      gap: 16px;
      margin-bottom: 18px;
    }}
    .grid-3 {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(290px, 1fr));
      gap: 14px;
      margin-bottom: 18px;
    }}
    .panel {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 16px 18px;
      margin-bottom: 16px;
    }}
    .grid-2 .panel, .grid-3 .panel {{ margin-bottom: 0; }}
    .panel h2 {{
      font-size: 1rem;
      font-weight: 600;
      margin-bottom: 12px;
      color: var(--text);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }}
    .bar-row {{
      display: grid;
      grid-template-columns: 180px 1fr 80px;
      align-items: center;
      gap: 10px;
      margin-bottom: 8px;
      font-size: 0.84rem;
    }}
    .bar-label {{
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
      color: var(--text);
    }}
    .bar-track {{ background: var(--code-bg); border-radius: 6px; height: 11px; overflow: hidden; }}
    .bar-fill {{ height: 100%; border-radius: 6px; background: linear-gradient(90deg, var(--accent), var(--accent-2)); }}
    .bar-fill.green {{ background: var(--green); }}
    .bar-fill.amber {{ background: var(--amber); }}
    .bar-fill.red {{ background: var(--red); }}
    .bar-num {{ text-align: right; color: var(--muted); font-variant-numeric: tabular-nums; }}

    /* Badges & lokace soubor:řádek */
    .badge {{
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 0.74rem;
      font-weight: 600;
      white-space: nowrap;
    }}
    .badge-ok {{ background: rgba(52, 211, 153, 0.16); color: var(--green); border: 1px solid rgba(52, 211, 153, 0.35); }}
    .badge-warn {{ background: rgba(251, 191, 36, 0.16); color: var(--amber); border: 1px solid rgba(251, 191, 36, 0.35); }}
    .badge-err {{ background: rgba(248, 113, 113, 0.16); color: var(--red); border: 1px solid rgba(248, 113, 113, 0.35); }}
    .badge-info {{ background: rgba(56, 189, 248, 0.16); color: var(--accent); border: 1px solid rgba(56, 189, 248, 0.35); }}
    .badge-muted {{ background: rgba(148, 163, 184, 0.14); color: var(--muted); border: 1px solid rgba(148, 163, 184, 0.3); }}

    .loc-chip {{
      font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
      font-size: 0.77rem;
      color: #93c5fd;
      background: var(--code-bg);
      border: 1px solid var(--border);
      padding: 2px 7px;
      border-radius: 6px;
      white-space: nowrap;
    }}
    .code-inline {{
      font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
      font-size: 0.79rem;
      color: #e2e8f0;
      background: var(--code-bg);
      padding: 2px 6px;
      border-radius: 5px;
      word-break: break-all;
    }}

    /* Tabulky */
    .table-wrap {{ overflow-x: auto; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.84rem; }}
    th, td {{
      text-align: left;
      padding: 9px 10px;
      border-bottom: 1px solid var(--border);
      vertical-align: top;
    }}
    th {{
      color: var(--muted);
      font-size: 0.76rem;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      background: rgba(11, 18, 32, 0.5);
    }}
    tr:hover td {{ background: rgba(51, 65, 85, 0.25); }}

    /* Rozbalovací karty (US / testy) */
    details.card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      margin-bottom: 10px;
      overflow: hidden;
    }}
    details.card summary {{
      list-style: none;
      cursor: pointer;
      padding: 12px 15px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }}
    details.card summary::-webkit-details-marker {{ display: none; }}
    details.card summary:hover {{ background: rgba(51, 65, 85, 0.35); }}
    .card-body {{
      padding: 12px 15px 14px;
      border-top: 1px solid var(--border);
      background: rgba(11, 18, 32, 0.45);
    }}

    .controls {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      align-items: center;
      margin-bottom: 14px;
      padding: 12px 14px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
    }}
    .controls input, .controls select {{
      background: var(--code-bg);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 7px 11px;
      font-size: 0.85rem;
      outline: none;
    }}
    .controls input {{ flex: 1 1 240px; }}
    .result-count {{ margin-left: auto; color: var(--muted); font-size: 0.83rem; }}

    .empty-ok {{
      padding: 14px 16px;
      background: rgba(52, 211, 153, 0.08);
      border: 1px solid rgba(52, 211, 153, 0.3);
      border-radius: 8px;
      color: var(--green);
      font-size: 0.87rem;
    }}
    .muted {{ color: var(--muted); font-size: 0.84rem; }}
    .stack-bar {{
      display: flex;
      height: 14px;
      border-radius: 999px;
      overflow: hidden;
      background: var(--code-bg);
      margin: 10px 0;
    }}
    .legend {{
      display: flex;
      flex-wrap: wrap;
      gap: 14px;
      font-size: 0.82rem;
      color: var(--muted);
    }}
    .legend span {{ display: inline-flex; align-items: center; gap: 6px; }}
    .dot {{ width: 9px; height: 9px; border-radius: 50%; display: inline-block; }}

    footer {{
      margin-top: 28px;
      padding-top: 14px;
      border-top: 1px solid var(--border);
      color: var(--muted);
      font-size: 0.8rem;
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 10px;
    }}
  </style>
</head>
<body>
  <div class="container">
    <!-- HLAVIČKA (Vždy) -->
    <header>
      <div class="header-top">
        <div>
          <h1>AT/AI Přehled projektu</h1>
          <div class="subtitle">
            Aktualizováno: <strong id="hdr-generated-at">{generated_at}</strong>
            &nbsp;|&nbsp; Hash: <code id="hdr-content-hash">{content_hash}</code>
            &nbsp;|&nbsp; U každého nálezu je uveden přesný <code>soubor:řádek</code>
          </div>
        </div>
        <div class="refresh-panel">
          <span class="pulse-dot" id="refresh-dot"></span>
          <span id="refresh-status">Auto-refresh za <strong id="countdown">10</strong> s</span>
          <button class="btn" id="toggle-refresh-btn" type="button">Pozastavit</button>
          <button class="btn btn-primary" id="refresh-now-btn" type="button">Obnovit</button>
        </div>
      </div>
      <div class="runlog-strip">
        <strong>Poslední záznam z run.log:</strong>
        <code id="hdr-runlog">{last_log_raw}</code>
      </div>
    </header>

    <!-- RYCHLÝ SOUHRN (KPI) -->
    <section class="kpi-grid" id="kpi-grid"></section>

    <!-- ZÁLOŽKY -->
    <nav class="tab-bar" id="tab-bar">
      <button class="tab-btn active" data-tab="quality" type="button">Kvalita testů <span class="tab-tag core">JÁDRO</span></button>
      <button class="tab-btn" data-tab="coverage" type="button">Pokrytí <span class="tab-tag core">JÁDRO</span></button>
      <button class="tab-btn" data-tab="tests" type="button">Testy &amp; asserty <span class="tab-tag core">DETAIL</span></button>
      <button class="tab-btn" data-tab="run" type="button">Běh <span class="tab-tag ext">Rozšíření</span></button>
      <button class="tab-btn" data-tab="bugs" type="button">Chyby <span class="tab-tag ext">Rozšíření</span></button>
      <button class="tab-btn" data-tab="project" type="button">Projekt <span class="tab-tag ext">Rozšíření</span></button>
      <button class="tab-btn" data-tab="agentic" type="button">Agentická vrstva <span class="tab-tag ext">L9</span></button>
    </nav>

    <!-- 1. KVALITA TESTŮ -->
    <section class="tab-panel active" id="tab-quality"></section>

    <!-- 2. POKRYTÍ -->
    <section class="tab-panel" id="tab-coverage"></section>

    <!-- 3. DETAILNÍ SEZNAM TESTŮ A ASSERTŮ -->
    <section class="tab-panel" id="tab-tests">
      <div class="section-intro">
        Kompletní evidence všech automatizovaných testů a jejich assertů s filtrováním a přesnými čísly řádků.
      </div>
      <div class="controls">
        <input type="search" id="search-input" placeholder="Hledat test, TC ID, soubor nebo text assertu..." />
        <select id="area-filter"><option value="">Všechny oblasti</option></select>
        <select id="kind-filter">
          <option value="">Všechny typy assertů</option>
          <option value="expect">expect(...)</option>
          <option value="assert">assert ...</option>
          <option value="pytest.raises">pytest.raises(...)</option>
        </select>
        <select id="quality-filter">
          <option value="">Kvalita: vše</option>
          <option value="warnings">Pouze s upozorněním</option>
          <option value="clean">Pouze čisté</option>
        </select>
        <button class="btn" id="expand-all-btn" type="button">Rozbalit vše</button>
        <button class="btn" id="collapse-all-btn" type="button">Sbalit vše</button>
        <span class="result-count" id="result-count"></span>
      </div>
      <div id="tests-list"></div>
    </section>

    <!-- 4. BĚH -->
    <section class="tab-panel" id="tab-run"></section>

    <!-- 5. CHYBY -->
    <section class="tab-panel" id="tab-bugs"></section>

    <!-- 6. PROJEKT -->
    <section class="tab-panel" id="tab-project"></section>

    <!-- 7. AGENTICKÁ VRSTVA -->
    <section class="tab-panel" id="tab-agentic"></section>

    <footer>
      <span>Generováno skriptem <code>.agents/scripts/generate_tests_assertions_overview.py</code></span>
      <span>💡 Každý nález obsahuje přesný <code>soubor:řádek</code> pro okamžité ověření.</span>
    </footer>
  </div>

  <script id="report-data" type="application/json">{json_data}</script>
  <script>
    (function() {{
      let DATA = JSON.parse(document.getElementById("report-data").textContent);
      let S = DATA.summary;
      let Q = DATA.quality;
      let C = DATA.coverage;
      let R = DATA.run_info;
      let B = DATA.bugs;
      let P = DATA.project;
      let A = DATA.agentic;

      const STATE_KEY = "at_ai_overview_ui_v3";
      let uiState = {{ tab: "quality", paused: false, search: "", area: "", kind: "", quality: "", usStatus: "", openDetails: [], scrollY: 0 }};
      try {{
        const saved = sessionStorage.getItem(STATE_KEY);
        if (saved) uiState = Object.assign(uiState, JSON.parse(saved));
        if (!Array.isArray(uiState.openDetails)) uiState.openDetails = [];
      }} catch (e) {{}}
      function saveState() {{
        try {{ sessionStorage.setItem(STATE_KEY, JSON.stringify(uiState)); }} catch (e) {{}}
      }}
      function isDetailOpen(id) {{
        return uiState.openDetails.includes(id);
      }}
      function setDetailOpen(id, isOpen) {{
        const idx = uiState.openDetails.indexOf(id);
        if (isOpen && idx === -1) uiState.openDetails.push(id);
        if (!isOpen && idx !== -1) uiState.openDetails.splice(idx, 1);
      }}
      document.addEventListener("toggle", (e) => {{
        const el = e.target;
        if (el && el.tagName === "DETAILS" && el.dataset.detailId) {{
          setDetailOpen(el.dataset.detailId, el.open);
          saveState();
        }}
      }}, true);

      function esc(str) {{
        return String(str ?? "")
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;")
          .replace(/"/g, "&quot;");
      }}

      function locChip(file, line) {{
        return `<span class="loc-chip">${{esc(file)}}:${{esc(line)}}</span>`;
      }}

      function renderBarRows(items, labelKey, countKey, colorClass = "") {{
        if (!items.length) return `<p class="muted">Žádná data.</p>`;
        const maxVal = Math.max(...items.map(i => i[countKey]), 1);
        return items.map(i => `
          <div class="bar-row">
            <span class="bar-label" title="${{esc(i[labelKey])}}">${{esc(i[labelKey])}}</span>
            <div class="bar-track"><div class="bar-fill ${{colorClass}}" style="width:${{Math.round((i[countKey] / maxVal) * 100)}}%"></div></div>
            <span class="bar-num">${{i[countKey]}}</span>
          </div>
        `).join("");
      }}

      // --- KPI PRUH ---
      function renderKpis() {{
        const qFindings = Q.total_quality_findings;
        const runSub = R.available
          ? `${{R.passed}} prošlo / ${{R.failed}} spadlo (${{R.pass_rate}} %)`
          : "Bez záznamu běhu";
        const prodBugsCount = (B.production && B.production.bugs) ? B.production.bugs.length : 0;

        document.getElementById("kpi-grid").innerHTML = `
        <div class="kpi-card">
          <div class="kpi-label">Testy / Asserty</div>
          <div class="kpi-value">${{S.total_tests}} <span style="font-size:1rem;color:var(--muted)">/ ${{S.total_assertions}}</span></div>
          <div class="kpi-sub">${{S.total_files}} souborů • průměr ${{S.avg_assertions_per_test}} assertu/test</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Odolnost lokátorů (POM)</div>
          <div class="kpi-value ${{Q.pom_locators.fragile_total === 0 ? "ok" : "warn"}}">${{Q.pom_locators.resilient_pct}} %</div>
          <div class="kpi-sub">${{Q.pom_locators.resilient_total}} odolných • ${{Q.pom_locators.fragile_total}} křehkých</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Nálezy kvality</div>
          <div class="kpi-value ${{qFindings === 0 ? "ok" : "warn"}}">${{qFindings}}</div>
          <div class="kpi-sub">Asserty: ${{Q.assert_warnings.length}} • Čekání: ${{Q.hard_waits.length}} • Mimo POM: ${{Q.locators_in_tests.length}}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Pokrytí User Stories</div>
          <div class="kpi-value ok">${{C.status_counts["plně"]}} / ${{C.total_us}}</div>
          <div class="kpi-sub">Plně ${{C.full_coverage_pct}} % • Částečně ${{C.status_counts["částečně"]}} • Mimo rozsah ${{C.status_counts["mimo rozsah"]}}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Poslední běh</div>
          <div class="kpi-value ${{R.failed === 0 && R.available ? "ok" : "warn"}}">${{R.available ? R.pass_rate + " %" : "—"}}</div>
          <div class="kpi-sub">${{esc(runSub)}}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Evidované chyby</div>
          <div class="kpi-value ${{B.report_total === 0 ? "ok" : "danger"}}">${{B.report_total}}</div>
          <div class="kpi-sub">Kritické: ${{B.severity_counts["Kritická"]}} • Uniklé do prod: ${{prodBugsCount}}</div>
        </div>
      `;
      }}

      // --- 1. KVALITA TESTŮ ---
      function renderQuality() {{
        const pom = Q.pom_locators;
        const allFindings = [
          ...Q.tests_without_assertions.map(x => ({{ group: "Test bez ověření", file: x.file, line: x.line, detail: x.reason, code: x.test }})),
          ...Q.meaningless_asserts.map(x => ({{ group: "Prázdný / sebe-porovnávající assert", file: x.file, line: x.line, detail: x.reason, code: x.code }})),
          ...Q.assert_warnings.filter(x => !Q.meaningless_asserts.includes(x)).map(x => ({{ group: "Kvalita assertu", file: x.file, line: x.line, detail: x.reason, code: x.code }})),
          ...Q.hard_waits.map(x => ({{ group: "Natvrdo zadané čekání", file: x.file, line: x.line, detail: x.kind, code: x.code }})),
          ...Q.locators_in_tests.map(x => ({{ group: "Lokátor přímo v testu (mimo POM)", file: x.file, line: x.line, detail: x.method, code: x.code }})),
          ...pom.fragile_findings.map(x => ({{ group: "Křehký lokátor v POM", file: x.file, line: x.line, detail: x.reason, code: x.code }})),
        ];

        const findingsHtml = allFindings.length === 0
          ? `<div class="empty-ok">✓ Žádné nálezy kvality — všechny asserty, čekání i lokátory splňují standard projektu.</div>`
          : `<div class="table-wrap"><table>
              <thead><tr><th>Kategorie nálezu</th><th>Soubor a řádek</th><th>Popis</th><th>Kód</th></tr></thead>
              <tbody>
                ${{allFindings.map(f => `
                  <tr>
                    <td><span class="badge ${{f.group.includes("Křehký") ? "badge-warn" : "badge-err"}}">${{esc(f.group)}}</span></td>
                    <td>${{locChip(f.file, f.line)}}</td>
                    <td>${{esc(f.detail)}}</td>
                    <td><span class="code-inline">${{esc(f.code)}}</span></td>
                  </tr>
                `).join("")}}
              </tbody>
            </table></div>`;

        document.getElementById("tab-quality").innerHTML = `
          <div class="section-intro">
            <strong>JÁDRO – Kvalita testů:</strong> Rozdělení assertů do kategorií, kontrola prázdných/chybějících ověření, tvrdého čekání, lokátorů mimo POM a poměr odolných vs. křehkých lokátorů.
          </div>
          <div class="grid-3">
            <div class="kpi-card">
              <div class="kpi-label">Asserty nic neověřující / testy bez assertu</div>
              <div class="kpi-value ${{(Q.meaningless_asserts.length + Q.tests_without_assertions.length) === 0 ? "ok" : "danger"}}">
                ${{Q.meaningless_asserts.length + Q.tests_without_assertions.length}}
              </div>
              <div class="kpi-sub">Prázdné/sebe-porovnání: ${{Q.meaningless_asserts.length}} • Testy bez ověření: ${{Q.tests_without_assertions.length}}</div>
            </div>
            <div class="kpi-card">
              <div class="kpi-label">Natvrdo zadané čekání</div>
              <div class="kpi-value ${{Q.hard_waits.length === 0 ? "ok" : "danger"}}">${{Q.hard_waits.length}}</div>
              <div class="kpi-sub">time.sleep() / wait_for_timeout() v tests/ a pages/</div>
            </div>
            <div class="kpi-card">
              <div class="kpi-label">Lokátory přímo v testech mimo POM</div>
              <div class="kpi-value ${{Q.locators_in_tests.length === 0 ? "ok" : "danger"}}">${{Q.locators_in_tests.length}}</div>
              <div class="kpi-sub">page.locator() / page.get_by_* v tests/</div>
            </div>
          </div>

          <div class="grid-2">
            <div class="panel">
              <h2>Asserty podle kategorií <span class="badge badge-info">${{S.total_assertions}} celkem</span></h2>
              ${{renderBarRows(Q.assertion_categories, "category", "count")}}
              <p class="muted" style="margin-top:10px">
                Typy volání: <strong>${{S.expect_count}}</strong> expect • <strong>${{S.assert_count}}</strong> assert • <strong>${{S.pytest_raises_count}}</strong> pytest.raises
              </p>
            </div>
            <div class="panel">
              <h2>Typy lokátorů v Page Objectech (pages/) <span class="badge badge-ok">${{pom.resilient_total}} odolných / ${{pom.fragile_total}} křehkých</span></h2>
              <div class="stack-bar">
                <div style="width:${{pom.resilient_pct}}%;background:var(--green)"></div>
                <div style="width:${{100 - pom.resilient_pct}}%;background:var(--amber)"></div>
              </div>
              <div style="margin-top:12px">
                ${{renderBarRows(pom.resilient_breakdown, "type", "count", "green")}}
                ${{pom.fragile_breakdown.length ? '<div style="margin-top:10px;border-top:1px solid var(--border);padding-top:10px">' + renderBarRows(pom.fragile_breakdown, "type", "count", "amber") + '</div>' : ''}}
              </div>
            </div>
          </div>

          <div class="panel">
            <h2>Všechny nálezy kvality (soubor:řádek) <span class="badge ${{allFindings.length ? "badge-warn" : "badge-ok"}}">${{allFindings.length}} nálezů</span></h2>
            ${{findingsHtml}}
          </div>
        `;
      }}

      // --- 2. POKRYTÍ ---
      function renderCoverage() {{
        const pos = C.type_ratio["Pozitivní"] || 0;
        const neg = C.type_ratio["Negativní"] || 0;
        const edge = C.type_ratio["Hraniční"] || 0;
        const totTypes = Math.max(pos + neg + edge, 1);

        const statusBadge = (st) => {{
          if (st === "plně") return `<span class="badge badge-ok">Plně</span>`;
          if (st === "částečně") return `<span class="badge badge-warn">Částečně</span>`;
          if (st === "chybí test") return `<span class="badge badge-err">Chybí test</span>`;
          return `<span class="badge badge-muted">Mimo rozsah</span>`;
        }};

        const filteredUS = C.user_stories.filter(u => !uiState.usStatus || u.status === uiState.usStatus);

        document.getElementById("tab-coverage").innerHTML = `
          <div class="section-intro">
            <strong>JÁDRO – Pokrytí:</strong> Stav všech User Stories (plně / částečně / chybí test / mimo rozsah), poměr pozitivních a negativních testů, kritické byznysové scénáře a konkrétní testy u každé US.
          </div>

          <div class="grid-2">
            <div class="panel">
              <h2>Stavy User Stories (${{C.total_us}} celkem)</h2>
              <div class="kpi-grid" style="grid-template-columns:repeat(4,1fr);margin-bottom:0">
                <div class="kpi-card"><div class="kpi-label">Plně</div><div class="kpi-value ok">${{C.status_counts["plně"]}}</div></div>
                <div class="kpi-card"><div class="kpi-label">Částečně</div><div class="kpi-value warn">${{C.status_counts["částečně"]}}</div></div>
                <div class="kpi-card"><div class="kpi-label">Chybí test</div><div class="kpi-value danger">${{C.status_counts["chybí test"]}}</div></div>
                <div class="kpi-card"><div class="kpi-label">Mimo rozsah</div><div class="kpi-value" style="color:var(--muted)">${{C.status_counts["mimo rozsah"]}}</div></div>
              </div>
            </div>
            <div class="panel">
              <h2>Poměr pozitivních, negativních a hraničních testů</h2>
              <div class="stack-bar">
                <div style="width:${{Math.round(pos/totTypes*100)}}%;background:var(--green)"></div>
                <div style="width:${{Math.round(neg/totTypes*100)}}%;background:var(--red)"></div>
                <div style="width:${{Math.round(edge/totTypes*100)}}%;background:var(--amber)"></div>
              </div>
              <div class="legend">
                <span><i class="dot" style="background:var(--green)"></i>Pozitivní: <strong>${{pos}}</strong> (${{Math.round(pos/totTypes*100)}} %)</span>
                <span><i class="dot" style="background:var(--red)"></i>Negativní: <strong>${{neg}}</strong> (${{Math.round(neg/totTypes*100)}} %)</span>
                <span><i class="dot" style="background:var(--amber)"></i>Hraniční: <strong>${{edge}}</strong> (${{Math.round(edge/totTypes*100)}} %)</span>
              </div>
              <p class="muted" style="margin-top:10px">
                Kritické byznysové scénáře (priorita High): <strong>${{C.critical_covered}} / ${{C.critical_total}}</strong> aktivně pokryto.
              </p>
            </div>
          </div>

          <details class="card" data-detail-id="critical-scenarios" ${{isDetailOpen("critical-scenarios") ? "open" : ""}}>
            <summary>
              <strong>Kritické byznysové scénáře (priorita High)</strong>
              <span class="badge badge-info">${{C.critical_covered}} / ${{C.critical_total}} aktivně pokryto</span>
            </summary>
            <div class="card-body table-wrap">
              <table>
                <thead><tr><th>TC ID</th><th>US</th><th>Scénář</th><th>Typ</th><th>Stav</th><th>Soubor a řádek</th></tr></thead>
                <tbody>
                  ${{C.critical_scenarios.map(cs => `
                    <tr>
                      <td><strong>${{esc(cs.tc_id)}}</strong></td>
                      <td>${{esc(cs.us_id)}}</td>
                      <td>${{esc(cs.title)}}</td>
                      <td>${{esc(cs.type)}}</td>
                      <td>${{cs.covered ? (cs.skipped ? '<span class="badge badge-warn">Skip</span>' : '<span class="badge badge-ok">Pokryto</span>') : '<span class="badge badge-err">Chybí</span>'}}</td>
                      <td>${{locChip(cs.file, cs.line)}}</td>
                    </tr>
                  `).join("")}}
                </tbody>
              </table>
            </div>
          </details>

          <div class="controls" style="margin-top:14px">
            <strong style="font-size:0.88rem">User Stories a konkrétní testy:</strong>
            <select id="us-status-filter">
              <option value="">Všechny stavy (${{C.total_us}})</option>
              <option value="plně" ${{uiState.usStatus === "plně" ? "selected" : ""}}>Plně (${{C.status_counts["plně"]}})</option>
              <option value="částečně" ${{uiState.usStatus === "částečně" ? "selected" : ""}}>Částečně (${{C.status_counts["částečně"]}})</option>
              <option value="chybí test" ${{uiState.usStatus === "chybí test" ? "selected" : ""}}>Chybí test (${{C.status_counts["chybí test"]}})</option>
              <option value="mimo rozsah" ${{uiState.usStatus === "mimo rozsah" ? "selected" : ""}}>Mimo rozsah (${{C.status_counts["mimo rozsah"]}})</option>
            </select>
            <span class="result-count">Zobrazeno ${{filteredUS.length}} z ${{C.total_us}} User Stories</span>
          </div>

          ${{filteredUS.map(u => `
            <details class="card" data-detail-id="us-${{esc(u.us_id)}}" ${{isDetailOpen("us-" + u.us_id) ? "open" : ""}}>
              <summary>
                <div>
                  <strong>${{esc(u.us_id)}}</strong> — ${{esc(u.title)}}
                  <span class="muted" style="margin-left:8px">(${{esc(u.status_note)}})</span>
                </div>
                <div style="display:flex;gap:8px;align-items:center">
                  <span class="badge badge-info">${{u.automated_test_count}} testů</span>
                  ${{statusBadge(u.status)}}
                </div>
              </summary>
              <div class="card-body">
                ${{u.tests.length === 0
                  ? `<p class="muted">${{esc(u.status_note)}}</p>`
                  : `<div class="table-wrap"><table>
                      <thead><tr><th>TC ID</th><th>Automatizovaný test</th><th>Typ</th><th>Asserty</th><th>Soubor a řádek</th></tr></thead>
                      <tbody>
                        ${{u.tests.map(t => `
                          <tr>
                            <td><strong>${{esc(t.tc_id || "—")}}</strong></td>
                            <td><code>${{esc(t.name)}}</code> ${{t.markers.includes("skip") ? '<span class="badge badge-warn">skip</span>' : ''}} ${{t.markers.includes("xfail") ? '<span class="badge badge-warn">xfail</span>' : ''}}</td>
                            <td>${{esc(t.type)}}</td>
                            <td>${{t.assertions}}</td>
                            <td>${{locChip(t.file, t.line)}}</td>
                          </tr>
                        `).join("")}}
                      </tbody>
                    </table></div>`
                }}
              </div>
            </details>
          `).join("")}}
        `;

        const usFilter = document.getElementById("us-status-filter");
        if (usFilter) {{
          usFilter.addEventListener("change", () => {{
            uiState.usStatus = usFilter.value;
            saveState();
            renderCoverage();
          }});
        }}
      }}

      // --- 3. DETAILNÍ SEZNAM TESTŮ & ASSERTŮ ---
      const areaSelect = document.getElementById("area-filter");
      S.areas.forEach(a => {{
        const opt = document.createElement("option");
        opt.value = a.name;
        opt.textContent = `${{a.name}} (${{a.tests}} testů / ${{a.assertions}} assertů)`;
        areaSelect.appendChild(opt);
      }});

      const searchInput = document.getElementById("search-input");
      const kindSelect = document.getElementById("kind-filter");
      const qualSelect = document.getElementById("quality-filter");
      searchInput.value = uiState.search;
      areaSelect.value = uiState.area;
      kindSelect.value = uiState.kind;
      qualSelect.value = uiState.quality;

      function renderTestsList() {{
        const q = searchInput.value.trim().toLowerCase();
        const area = areaSelect.value;
        const kind = kindSelect.value;
        const qual = qualSelect.value;

        const filtered = DATA.tests.filter(t => {{
          if (area && t.area !== area) return false;
          const hasWarn = t.assertions.length === 0 || t.assertions.some(a => a.warnings.length > 0);
          if (qual === "warnings" && !hasWarn) return false;
          if (qual === "clean" && hasWarn) return false;
          if (kind && !t.assertions.some(a => a.kind === kind)) return false;
          if (q) {{
            const hay = [t.name, t.file, t.tc_id, t.us_id, t.docstring, ...t.assertions.map(a => a.code)].join(" ").toLowerCase();
            if (!hay.includes(q)) return false;
          }}
          return true;
        }});

        document.getElementById("result-count").textContent = `Zobrazeno ${{filtered.length}} z ${{DATA.tests.length}} testů`;
        document.getElementById("tests-list").innerHTML = filtered.map(t => `
          <details class="card test-card" data-detail-id="test-${{esc(t.id)}}" ${{isDetailOpen("test-" + t.id) ? "open" : ""}}>
            <summary>
              <div>
                <strong>${{esc(t.name)}}</strong>
                <div class="muted">${{esc(t.docstring)}}</div>
              </div>
              <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">
                ${{t.tc_id ? `<span class="badge badge-info">${{esc(t.tc_id)}}</span>` : ""}}
                ${{locChip(t.file, t.line)}}
                <span class="badge badge-ok">${{t.assertions.length}} assertů</span>
              </div>
            </summary>
            <div class="card-body table-wrap">
              ${{t.assertions.length === 0
                ? `<div class="badge badge-err">Test neobsahuje žádné ověření!</div>`
                : `<table>
                    <thead><tr><th>Řádek</th><th>Kategorie</th><th>Typ</th><th>Kód assertu</th></tr></thead>
                    <tbody>
                      ${{t.assertions.filter(a => !kind || a.kind === kind).map(a => `
                        <tr>
                          <td>${{locChip(t.file, a.line)}}</td>
                          <td><span class="badge badge-muted">${{esc(a.category)}}</span></td>
                          <td><code>${{esc(a.matcher)}}</code></td>
                          <td>
                            <span class="code-inline">${{esc(a.code)}}</span>
                            ${{a.warnings.map(w => `<div class="badge badge-err" style="margin-top:4px">${{esc(w)}}</div>`).join("")}}
                          </td>
                        </tr>
                      `).join("")}}
                    </tbody>
                  </table>`
              }}
            </div>
          </details>
        `).join("");
      }}

      [searchInput, areaSelect, kindSelect, qualSelect].forEach(el => {{
        el.addEventListener("input", () => {{
          uiState.search = searchInput.value;
          uiState.area = areaSelect.value;
          uiState.kind = kindSelect.value;
          uiState.quality = qualSelect.value;
          saveState();
          renderTestsList();
        }});
      }});
      document.getElementById("expand-all-btn").addEventListener("click", () => {{
        document.querySelectorAll(".test-card").forEach(d => {{
          d.open = true;
          if (d.dataset.detailId) setDetailOpen(d.dataset.detailId, true);
        }});
        saveState();
      }});
      document.getElementById("collapse-all-btn").addEventListener("click", () => {{
        document.querySelectorAll(".test-card").forEach(d => {{
          d.open = false;
          if (d.dataset.detailId) setDetailOpen(d.dataset.detailId, false);
        }});
        saveState();
      }});

      // --- 4. BĚH ---
      function renderRun() {{
        const env = R.environment || {{}};
        document.getElementById("tab-run").innerHTML = `
          <div class="section-intro">
            <strong>Rozšíření – Běh testů:</strong> Výsledek posledního zaznamenaného běhu (<code>${{esc(R.source_file)}}</code>) a stav náhodně padajících (flaky) testů.
          </div>
          <div class="grid-2">
            <div class="panel">
              <h2>Poslední běh (${{esc(R.timestamp || "—")}})</h2>
              <div class="kpi-grid" style="grid-template-columns:repeat(4,1fr);margin-bottom:10px">
                <div class="kpi-card"><div class="kpi-label">Celkem</div><div class="kpi-value">${{R.total}}</div></div>
                <div class="kpi-card"><div class="kpi-label">Prošlo</div><div class="kpi-value ok">${{R.passed}}</div></div>
                <div class="kpi-card"><div class="kpi-label">Spadlo</div><div class="kpi-value ${{R.failed ? "danger" : "ok"}}">${{R.failed}}</div></div>
                <div class="kpi-card"><div class="kpi-label">Přeskočeno</div><div class="kpi-value warn">${{R.skipped}}</div></div>
              </div>
              <p class="muted">
                Prostředí: <strong>${{esc(env.os || "—")}}</strong> • Python <strong>${{esc(env.python_version || "—")}}</strong> • Prohlížeč <strong>${{esc(env.browser || "—")}}</strong> • URL <code>${{esc(env.base_url || "—")}}</code>
              </p>
            </div>
            <div class="panel">
              <h2>Náhodně padající testy (Flaky)</h2>
              <div class="empty-ok">${{esc(R.flaky_note)}}</div>
            </div>
          </div>

          <div class="panel">
            <h2>Padající testy z posledního běhu <span class="badge ${{R.failed_tests.length ? "badge-err" : "badge-ok"}}">${{R.failed_tests.length}}</span></h2>
            ${{R.failed_tests.length === 0
              ? `<div class="empty-ok">✓ V posledním běhu nespadl žádný test.</div>`
              : `<div class="table-wrap"><table>
                  <thead><tr><th>Test</th><th>Soubor a řádek</th><th>Shrnutí chyby</th></tr></thead>
                  <tbody>
                    ${{R.failed_tests.map(ft => `
                      <tr>
                        <td><strong>${{esc(ft.name)}}</strong><div class="muted">${{esc(ft.docstring)}}</div></td>
                        <td>${{locChip(ft.file, ft.line)}}</td>
                        <td><span class="code-inline">${{esc(ft.error_summary)}}</span></td>
                      </tr>
                    `).join("")}}
                  </tbody>
                </table></div>`
            }}
          </div>
        `;
      }}

      // --- 5. CHYBY ---
      function renderBugs() {{
        const prod = B.production || {{ bugs: [] }};
        const sevBadge = (s) => {{
          if (s === "Kritická") return `<span class="badge badge-err">Kritická</span>`;
          if (s === "Vysoká") return `<span class="badge badge-warn">Vysoká</span>`;
          if (s === "Střední") return `<span class="badge badge-info">Střední</span>`;
          return `<span class="badge badge-muted">Nízká</span>`;
        }};

        document.getElementById("tab-bugs").innerHTML = `
          <div class="section-intro">
            <strong>Rozšíření – Chyby:</strong> Chyby z automatického reportu (<code>${{esc(B.report_source || "reports/bug_reports.json")}}</code>) podle závažnosti a ručně udržovaná evidence chyb uniklých do produkce.
          </div>

          <div class="grid-2">
            <div class="panel">
              <h2>Závažnost chyb z reportu (${{B.report_total}} celkem)</h2>
              <div class="kpi-grid" style="grid-template-columns:repeat(4,1fr);margin-bottom:0">
                <div class="kpi-card"><div class="kpi-label">Kritická</div><div class="kpi-value danger">${{B.severity_counts["Kritická"]}}</div></div>
                <div class="kpi-card"><div class="kpi-label">Vysoká</div><div class="kpi-value warn">${{B.severity_counts["Vysoká"]}}</div></div>
                <div class="kpi-card"><div class="kpi-label">Střední</div><div class="kpi-value">${{B.severity_counts["Střední"]}}</div></div>
                <div class="kpi-card"><div class="kpi-label">Nízká</div><div class="kpi-value" style="color:var(--muted)">${{B.severity_counts["Nízká"]}}</div></div>
              </div>
            </div>
            <div class="panel">
              <h2>Chyby uniklé do produkce (ruční vstup) <span class="badge badge-info">Aktualizováno: ${{esc(prod.last_updated)}}</span></h2>
              <p class="muted" style="margin-bottom:10px">
                Zdroj: <code>${{esc(prod.source_file)}}</code> • Upravil: <strong>${{esc(prod.updated_by)}}</strong>
              </p>
              ${{(prod.bugs || []).length === 0
                ? `<div class="empty-ok">✓ 0 evidovaných chyb uniklých do produkce. (${{esc(prod.note)}})</div>`
                : `<div class="table-wrap"><table>
                    <thead><tr><th>ID</th><th>Název</th><th>Závažnost</th><th>Datum</th></tr></thead>
                    <tbody>
                      ${{prod.bugs.map(pb => `<tr><td>${{esc(pb.id)}}</td><td>${{esc(pb.title)}}</td><td>${{sevBadge(pb.severity || "Střední")}}</td><td>${{esc(pb.date || "")}}</td></tr>`).join("")}}
                    </tbody>
                  </table></div>`
              }}
            </div>
          </div>

          <div class="panel">
            <h2>Seznam chyb z reportu (soubor:řádek)</h2>
            ${{B.report_bugs.length === 0
              ? `<div class="empty-ok">✓ Žádné otevřené chyby v reportu.</div>`
              : `<div class="table-wrap"><table>
                  <thead><tr><th>ID</th><th>Závažnost</th><th>Název</th><th>Soubor a řádek</th><th>Skutečný výsledek</th></tr></thead>
                  <tbody>
                    ${{B.report_bugs.map(b => `
                      <tr>
                        <td><strong>${{esc(b.id)}}</strong></td>
                        <td>${{sevBadge(b.severity)}}</td>
                        <td>${{esc(b.title)}}</td>
                        <td>${{locChip(b.file, b.line)}}</td>
                        <td class="muted">${{esc(b.actual_result)}}</td>
                      </tr>
                    `).join("")}}
                  </tbody>
                </table></div>`
            }}
          </div>
        `;
      }}

      // --- 6. PROJEKT ---
      function renderProject() {{
        const c = P.last_commit;
        document.getElementById("tab-project").innerHTML = `
          <div class="section-intro">
            <strong>Rozšíření – Projekt:</strong> Tech stack, git stav (poslední commit a necommitnuté změny), přehled testovacích souborů a dokumentace v repozitáři.
          </div>

          <div class="grid-2">
            <div class="panel">
              <h2>Tech stack</h2>
              <p style="margin-bottom:8px">Python <strong>${{esc(P.python_version)}}</strong> <span class="muted">(požadováno ${{esc(P.requires_python)}})</span></p>
              <div style="display:flex;flex-wrap:wrap;gap:6px">
                ${{P.dependencies.map(d => `<span class="badge badge-info">${{esc(d)}}</span>`).join("")}}
              </div>
            </div>
            <div class="panel">
              <h2>Git stav <span class="badge badge-muted">větev: ${{esc(P.branch)}}</span></h2>
              <p style="margin-bottom:8px">
                Poslední commit: <code>${{esc(c.hash)}}</code> (${{esc(c.date)}}, ${{esc(c.author)}})<br/>
                <strong>${{esc(c.message)}}</strong>
              </p>
              <p class="muted">Necommitnuté změny: <strong>${{P.uncommitted_count}}</strong> souborů</p>
              ${{P.uncommitted.length ? `<div style="margin-top:8px;max-height:140px;overflow:auto">${{P.uncommitted.map(u => `<div style="font-size:0.8rem"><span class="badge badge-warn">${{esc(u.status)}}</span> <code>${{esc(u.file)}}</code></div>`).join("")}}</div>` : `<div class="empty-ok" style="margin-top:8px">✓ Pracovní kopie je čistá.</div>`}}
            </div>
          </div>

          <div class="grid-2">
            <div class="panel">
              <h2>Testovací soubory (${{P.test_files.length}})</h2>
              <div class="table-wrap"><table>
                <thead><tr><th>Soubor</th><th>Oblast</th><th>Testy</th><th>Asserty</th></tr></thead>
                <tbody>
                  ${{P.test_files.map(tf => `
                    <tr>
                      <td><code>${{esc(tf.file)}}</code></td>
                      <td><span class="badge badge-muted">${{esc(tf.area)}}</span></td>
                      <td>${{tf.tests}}</td>
                      <td>${{tf.assertions}}</td>
                    </tr>
                  `).join("")}}
                </tbody>
              </table></div>
            </div>
            <div class="panel">
              <h2>Dokumentace v repozitáři (${{P.docs_files.length}})</h2>
              <div class="table-wrap"><table>
                <thead><tr><th>Skupina</th><th>Soubor</th></tr></thead>
                <tbody>
                  ${{P.docs_files.map(df => `
                    <tr>
                      <td><span class="badge badge-muted">${{esc(df.group)}}</span></td>
                      <td><code>${{esc(df.file)}}</code></td>
                    </tr>
                  `).join("")}}
                </tbody>
              </table></div>
            </div>
          </div>
        `;
      }}

      // --- 7. AGENTICKÁ VRSTVA ---
      function renderAgentic() {{
        document.getElementById("tab-agentic").innerHTML = `
          <div class="section-intro">
            <strong>Rozšíření (k obhajobě L9) – Agentická vrstva:</strong> Přehled všech hooků, skillů a subagentů v adresáři <code>.agents/</code> a jasný popis, co který komponent hlídá.
          </div>

          <div class="panel">
            <h2>Hooky (${{A.hooks.length}})</h2>
            <div class="table-wrap"><table>
              <thead><tr><th>Název</th><th>Událost / Matcher</th><th>Co hlídá</th><th>Definice</th></tr></thead>
              <tbody>
                ${{A.hooks.map(h => `
                  <tr>
                    <td><strong>${{esc(h.name)}}</strong></td>
                    <td><span class="badge badge-info">${{esc(h.event)}}</span> <code style="font-size:0.78rem">${{esc(h.matcher)}}</code></td>
                    <td>${{esc(h.guards)}}</td>
                    <td>${{locChip(h.file, h.line)}}</td>
                  </tr>
                `).join("")}}
              </tbody>
            </table></div>
          </div>

          <div class="panel">
            <h2>Subagenti (${{A.subagents.length}})</h2>
            <div class="table-wrap"><table>
              <thead><tr><th>Subagent</th><th>Co hlídá / účel</th><th>Definice</th></tr></thead>
              <tbody>
                ${{A.subagents.map(sa => `
                  <tr>
                    <td><strong>${{esc(sa.name)}}</strong></td>
                    <td>${{esc(sa.guards)}}</td>
                    <td>${{locChip(sa.file, sa.line)}}</td>
                  </tr>
                `).join("")}}
              </tbody>
            </table></div>
          </div>

          <div class="panel">
            <h2>Skilly (${{A.skills.length}})</h2>
            <div class="table-wrap"><table>
              <thead><tr><th>Skill</th><th>Co hlídá / kdy se aktivuje</th><th>Skripty</th><th>Definice</th></tr></thead>
              <tbody>
                ${{A.skills.map(sk => `
                  <tr>
                    <td><strong>${{esc(sk.name)}}</strong></td>
                    <td>${{esc(sk.guards)}}</td>
                    <td>${{sk.scripts.map(s => `<span class="badge badge-muted">${{esc(s)}}</span>`).join(" ") || "—"}}</td>
                    <td>${{locChip(sk.file, sk.line)}}</td>
                  </tr>
                `).join("")}}
              </tbody>
            </table></div>
          </div>
        `;
      }}

      // --- PŘEPÍNÁNÍ ZÁLOŽEK ---
      function activateTab(tabId) {{
        uiState.tab = tabId;
        saveState();
        document.querySelectorAll(".tab-btn").forEach(b => {{
          b.classList.toggle("active", b.dataset.tab === tabId);
        }});
        document.querySelectorAll(".tab-panel").forEach(p => {{
          p.classList.toggle("active", p.id === `tab-${{tabId}}`);
        }});
      }}
      document.querySelectorAll(".tab-btn").forEach(btn => {{
        btn.addEventListener("click", () => activateTab(btn.dataset.tab));
      }});

      function renderAll() {{
        document.getElementById("hdr-generated-at").textContent = S.generated_at;
        document.getElementById("hdr-content-hash").textContent = S.content_hash;
        document.getElementById("hdr-runlog").textContent = (S.last_run_log && S.last_run_log.raw) ? S.last_run_log.raw : "";
        renderKpis();
        renderQuality();
        renderCoverage();
        renderTestsList();
        renderRun();
        renderBugs();
        renderProject();
        renderAgentic();
        activateTab(uiState.tab || "quality");
      }}

      // První render + obnovení pozice scrollu po případném reloadu
      renderAll();
      if (uiState.scrollY > 0) {{
        requestAnimationFrame(() => window.scrollTo(0, uiState.scrollY));
      }}

      window.addEventListener("beforeunload", () => {{
        uiState.scrollY = window.scrollY;
        saveState();
      }});

      // --- CHYTRÝ AUTO-REFRESH 10 s (zachovává otevřené detaily i scroll) ---
      let secondsLeft = 10;
      const statusEl = document.getElementById("refresh-status");
      const dotEl = document.getElementById("refresh-dot");
      const toggleBtn = document.getElementById("toggle-refresh-btn");
      const refreshNowBtn = document.getElementById("refresh-now-btn");

      function updateRefreshUI() {{
        if (uiState.paused) {{
          dotEl.classList.add("paused");
          statusEl.innerHTML = "Auto-refresh <strong>pozastaven</strong>";
          toggleBtn.textContent = "Spustit";
        }} else {{
          dotEl.classList.remove("paused");
          statusEl.innerHTML = `Auto-refresh za <strong id="countdown">${{secondsLeft}}</strong> s`;
          toggleBtn.textContent = "Pozastavit";
        }}
      }}

      async function smartRefresh() {{
        uiState.scrollY = window.scrollY;
        saveState();
        // Při servírování přes HTTP načteme JSON na pozadí bez jakéhokoliv bliknutí a překreslíme jen při změně
        if (window.location.protocol === "http:" || window.location.protocol === "https:") {{
          try {{
            const resp = await fetch(`tests_assertions_data.json?t=${{Date.now()}}`, {{ cache: "no-store" }});
            if (resp.ok) {{
              const fresh = await resp.json();
              const changed = fresh.summary.generated_at !== S.generated_at || fresh.summary.content_hash !== S.content_hash;
              if (changed) {{
                const prevY = window.scrollY;
                DATA = fresh;
                S = DATA.summary; Q = DATA.quality; C = DATA.coverage;
                R = DATA.run_info; B = DATA.bugs; P = DATA.project; A = DATA.agentic;
                renderAll();
                window.scrollTo(0, prevY);
              }}
              secondsLeft = 10;
              updateRefreshUI();
              return;
            }}
          }} catch (e) {{}}
        }}
        // Fallback pro lokální file:// — reload se zachováním otevřených <details>, záložky, filtrů i scrollu
        window.location.reload();
      }}

      toggleBtn.addEventListener("click", () => {{
        uiState.paused = !uiState.paused;
        if (!uiState.paused) secondsLeft = 10;
        saveState();
        updateRefreshUI();
      }});
      refreshNowBtn.addEventListener("click", () => smartRefresh());
      updateRefreshUI();

      setInterval(() => {{
        if (uiState.paused) return;
        secondsLeft -= 1;
        if (secondsLeft <= 0) {{
          smartRefresh();
          return;
        }}
        const cd = document.getElementById("countdown");
        if (cd) cd.textContent = String(secondsLeft);
      }}, 1000);
    }})();
  </script>
</body>
</html>
"""


def generate_overview(quiet: bool = False) -> dict[str, Any]:
    """Vygeneruje HTML přehled a JSON data a vrátí souhrnné metriky."""
    _, payload = collect_all_data()
    summary = payload["summary"]

    OUTPUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    html_content = render_html(payload)
    OUTPUT_HTML.write_text(html_content, encoding="utf-8")

    OUTPUT_JSON.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    if not quiet:
        q = payload["quality"]
        c = payload["coverage"]
        print(
            f"[test-assert-tracker] Aktualizováno: {summary['total_tests']} testů, "
            f"{summary['total_assertions']} assertů ({summary['expect_count']} expect, "
            f"{summary['assert_count']} assert, {summary['pytest_raises_count']} raises), "
            f"nálezy kvality: {q['total_quality_findings']}, "
            f"US plně pokryto: {c['status_counts']['plně']}/{c['total_us']} | hash={summary['content_hash']}"
        )
        print(f"  HTML: {OUTPUT_HTML}")
        print(f"  JSON: {OUTPUT_JSON}")

    return summary


def watch_loop(interval: float = 2.0) -> None:
    """Sleduje změny v `tests/` a při každé změně automaticky aktualizuje HTML přehled."""
    print(f"[test-assert-tracker] Watch režim aktivní (interval {interval}s). Ukonči Ctrl+C.")
    last_hash = ""
    try:
        while True:
            _, summary = collect_all_tests()
            if summary["content_hash"] != last_hash:
                generate_overview(quiet=False)
                last_hash = summary["content_hash"]
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\n[test-assert-tracker] Watch režim ukončen.")


def append_run_log(
    summary: dict[str, Any],
    note: str | None = None,
    started_at: datetime | None = None,
) -> Path:
    """Připíše stručný a srozumitelný záznam o běhu sub-agenta do `run.log`."""
    timestamp = (started_at or datetime.now()).strftime("%Y-%m-%d %H:%M:%S")
    action = re.sub(r"\s+", " ", (note or "").strip()) or "Přegenerován AT/AI přehled projektu"
    line = (
        f"[{timestamp}] test-assert-tracker | {action} "
        f"({summary['total_tests']} testů, {summary['total_assertions']} assertů, "
        f"{summary['total_warnings']} upozornění)\n"
    )
    with open(RUN_LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line)
    return RUN_LOG_FILE


def main() -> int:
    started_at = datetime.now()
    parser = argparse.ArgumentParser(
        description="Generuje interaktivní AT/AI HTML přehled (kvalita, pokrytí, běh, chyby, projekt, agentická vrstva)."
    )
    parser.add_argument("--quiet", action="store_true", help="Nevypisovat stavové zprávy na stdout.")
    parser.add_argument("--watch", action="store_true", help="Průběžně sledovat změny v tests/ a aktualizovat přehled.")
    parser.add_argument("--interval", type=float, default=2.0, help="Interval kontroly ve watch režimu (v sekundách).")
    parser.add_argument(
        "--log-run",
        nargs="?",
        const="",
        default=None,
        metavar="POPIS",
        help="Zapíše čas spuštění a stručný popis běhu do souboru run.log.",
    )
    args = parser.parse_args()

    if args.watch:
        watch_loop(interval=args.interval)
        return 0

    summary = generate_overview(quiet=args.quiet)
    if args.log_run is not None:
        log_path = append_run_log(summary, note=args.log_run, started_at=started_at)
        # Po zapsání nového záznamu do run.log znovu aktualizujeme hlavičku v HTML/JSON,
        # aby v ní byl okamžitě vidět nejnovější řádek z run.log.
        generate_overview(quiet=True)
        if not args.quiet:
            print(f"  LOG:  {log_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
