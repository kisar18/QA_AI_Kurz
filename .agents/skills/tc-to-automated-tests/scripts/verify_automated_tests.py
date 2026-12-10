"""Skript "Definice hotovo" (Definition of Done) pro automatizované testy.

Ověřuje splnění všech požadavků před schválením a začleněním:
1. 100% mapování schválených Test Casů (všechna TC ID ze souboru .md mají test).
2. Statická čistota a pravidla projektu (Zero-Inline-Locators v testech, zákaz time.sleep a wait_for_timeout, zákaz slabých assertů).
3. Test stability a odolnosti proti flakiness (opakované spuštění v pytestu 3x po sobě).
   Pokud test poctivě a konzistentně padá ve všech bězích na zdokumentované chybě aplikace
   (evidované v reports/bug_reports.json, docs/bug_overview.html nebo předané přes --known-bug),
   skript dokončení práce neblokuje a vrací Exit code 0 s přehledem těchto chyb.

Použití:
    python verify_automated_tests.py --tc-file manual_tests/TC_US-02.md --test-file tests/auth/test_register.py [--runs 3]

Návratový kód:
    0 = HOTOVO (všechna kritéria splněna; případné pády jsou jen na zdokumentovaných chybách aplikace)
    1 = NENÍ HOTOVO (nalezeny chyby nebo nezdokumentovaný/nestabilní pád v některém z běhů)
"""

import argparse
import ast
import json
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


# Regex pro detekci TC identifikátorů (např. [TC-US02-01] nebo TC-US02-01)
TC_ID_PATTERN = re.compile(r"\b(TC-[A-Za-z0-9_-]+)\b")

# Výchozí zdroje zdokumentovaných chyb aplikace z bug-reporting skillu
DEFAULT_BUG_REPORTS_JSON = Path("reports/bug_reports.json")
DEFAULT_BUG_OVERVIEW_HTML = Path("docs/bug_overview.html")

# Detekce zástupných placeholderů v bug reportech
PLACEHOLDER_PATTERN = re.compile(
    r"^\s*(todo|tbd|doplnit|vyplnit|n/a|placeholder|none|unknown)\s*$",
    re.IGNORECASE,
)

# Zakázané vzory v testovacích souborech (tests/)
TEST_FORBIDDEN_PATTERNS = [
    (re.compile(r"\.locator\("), "Inline locator v testu (.locator) – lokátory patří výhradně do Page Objectů"),
    (re.compile(r"\.get_by_\w+\("), "Inline locator v testu (.get_by_*) – lokátory patří výhradně do Page Objectů"),
    (re.compile(r"xpath\s*="), "Použití XPath selektoru v testu"),
    (re.compile(r"time\.sleep\("), "Pevné čekání time.sleep() – použij web-first expect() s auto-retry"),
    (re.compile(r"wait_for_timeout\("), "Pevné čekání wait_for_timeout() – použij web-first expect() s auto-retry"),
    (re.compile(r"assert\s+.*\.is_visible\(\)"), "Slabý assert locator.is_visible() – použij expect(locator).to_be_visible()"),
]

# Zakázané vzory v Page Objectech (pages/)
PAGE_FORBIDDEN_PATTERNS = [
    (re.compile(r"xpath\s*=|locator\(\s*[\"']\s*//"), "XPath selektor"),
    (re.compile(r"nth-child|nth\s*="), ":nth-child / nth= selektor"),
    (re.compile(r"locator\(\s*[\"'][^\"']*(?<![\w\]])\.[A-Za-z_-]"), "CSS třída v selektoru"),
    (re.compile(r"time\.sleep\("), "Pevné čekání time.sleep()"),
    (re.compile(r"wait_for_timeout\("), "Pevné čekání wait_for_timeout()"),
]


def extract_tc_ids(tc_file: Path) -> list[str]:
    """Extrahuje unikátní ID test casů ze souboru specifikace TC."""
    if not tc_file.exists():
        raise FileNotFoundError(f"Soubor s test casy nebyl nalezen: {tc_file}")

    content = tc_file.read_text(encoding="utf-8")
    matches = TC_ID_PATTERN.findall(content)

    # Zachováme unikátní pořadí výskytu
    unique_ids: list[str] = []
    for item in matches:
        if item not in unique_ids:
            unique_ids.append(item)

    return unique_ids


def check_tc_coverage(tc_ids: list[str], test_file: Path) -> tuple[list[str], list[str]]:
    """Zkontroluje přítomnost jednotlivých TC ID v testovacím souboru."""
    if not test_file.exists():
        raise FileNotFoundError(f"Testovací soubor nebyl nalezen: {test_file}")

    content = test_file.read_text(encoding="utf-8")
    covered: list[str] = []
    missing: list[str] = []

    for tc_id in tc_ids:
        if tc_id in content:
            covered.append(tc_id)
        else:
            missing.append(tc_id)

    return covered, missing


class ConditionalAssertionVisitor(ast.NodeVisitor):
    """AST návštěvník detekující podmíněné aserce uvnitř if/else."""

    def __init__(self):
        self.findings: list[tuple[int, str]] = []
        self.if_depth = 0

    def visit_If(self, node: ast.If):
        self.if_depth += 1
        for item in node.body:
            self.visit(item)
        for item in node.orelse:
            self.visit(item)
        self.if_depth -= 1

    def visit_Assert(self, node: ast.Assert):
        if self.if_depth > 0:
            self.findings.append((node.lineno, "Podmíněný assert uvnitř bloku if/else – asserty musí běžet bezpodmínečně"))
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call):
        if self.if_depth > 0 and self._is_expect(node):
            self.findings.append((node.lineno, "Podmíněný expect(...) uvnitř bloku if/else – asserty musí běžet bezpodmínečně"))
        self.generic_visit(node)

    def _is_expect(self, node: ast.Call) -> bool:
        curr = node
        while isinstance(curr, ast.Call):
            if isinstance(curr.func, ast.Name) and curr.func.id == "expect":
                return True
            if isinstance(curr.func, ast.Attribute):
                curr = curr.func.value
            else:
                break
        return False


def audit_test_file(test_file: Path) -> list[tuple[int, str]]:
    """Provede statický audit testovacího souboru na zakázané vzory a podmíněné aserce."""
    findings: list[tuple[int, str]] = []
    content = test_file.read_text(encoding="utf-8")
    lines = content.splitlines()

    for line_num, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped.startswith("#"):
            continue

        for pattern, description in TEST_FORBIDDEN_PATTERNS:
            if pattern.search(line):
                findings.append((line_num, description))

    # AST kontrola na podmíněné aserce uvnitř if bloků
    try:
        tree = ast.parse(content, filename=str(test_file))
        ast_visitor = ConditionalAssertionVisitor()
        ast_visitor.visit(tree)
        findings.extend(ast_visitor.findings)
    except Exception as e:
        findings.append((0, f"Chyba při AST parsování testovacího souboru: {e}"))

    return sorted(findings, key=lambda x: x[0])


def check_tc_uniqueness_across_project(test_file: Path, tc_ids: list[str], tests_dir: Path) -> list[str]:
    """Zkontroluje, zda test casy v test_file nejsou již implementovány v jiném testovacím souboru (prevence duplicit)."""
    collisions: list[str] = []
    if not tests_dir.exists():
        return collisions
    for other_file in tests_dir.rglob("test_*.py"):
        if other_file.resolve() == test_file.resolve():
            continue
        try:
            other_content = other_file.read_text(encoding="utf-8")
        except Exception:
            continue
        for tc_id in tc_ids:
            if re.search(rf"\b{re.escape(tc_id)}\b", other_content):
                collisions.append(f"Duplicita TC: '{tc_id}' je již implementován v souboru {other_file.as_posix()}")
    return collisions


def audit_page_files(pages_dir: Path) -> list[tuple[Path, int, str]]:
    """Provede audit Page Objectů v zadané složce."""
    findings: list[tuple[Path, int, str]] = []
    if not pages_dir.exists():
        return findings

    for page_path in pages_dir.rglob("*.py"):
        lines = page_path.read_text(encoding="utf-8").splitlines()
        for line_num, line in enumerate(lines, start=1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue

            for pattern, description in PAGE_FORBIDDEN_PATTERNS:
                if pattern.search(line):
                    findings.append((page_path, line_num, description))

    return findings


def normalize_test_name(name: str) -> str:
    """Odstraní z názvu testu případnou parametrizaci (např. [chromium])."""
    return re.sub(r"\[.*\]$", "", name).strip()


def _has_meaningful_text(value: object) -> bool:
    """Ověří, že pole bug reportu obsahuje skutečný text a nikoli prázdnou hodnotu či placeholder."""
    if isinstance(value, list):
        valid_items = [str(item).strip() for item in value if str(item).strip() and not PLACEHOLDER_PATTERN.match(str(item).strip())]
        return len(valid_items) > 0
    if isinstance(value, str):
        text = value.strip()
        return len(text) >= 5 and not PLACEHOLDER_PATTERN.match(text)
    return False


def _is_valid_bug_report(bug: dict) -> bool:
    """Ověří, že záznam chyby obsahuje povinnou dokumentaci defektu aplikace."""
    return (
        bool(str(bug.get("test_name", "")).strip())
        and _has_meaningful_text(bug.get("steps_to_reproduce"))
        and _has_meaningful_text(bug.get("expected_result"))
        and _has_meaningful_text(bug.get("actual_result"))
    )


def _matches_test_file(bug_file: str, test_file: Path) -> bool:
    """Porovná cestu souboru v bug reportu se spouštěným testovacím souborem."""
    if not bug_file:
        return True
    norm_bug = Path(bug_file).as_posix().lstrip("./").lower()
    norm_target = test_file.as_posix().lstrip("./").lower()
    return norm_bug == norm_target or norm_target.endswith(norm_bug) or norm_bug.endswith(norm_target)


def load_documented_bugs(
    bug_reports_path: Path | None,
    bug_overview_html: Path | None,
    test_file: Path,
) -> dict[str, dict]:
    """Načte validně zdokumentované chyby aplikace z bug_reports.json a docs/bug_overview.html."""
    raw_entries: list[tuple[dict, str]] = []

    if bug_reports_path and bug_reports_path.exists():
        try:
            data = json.loads(bug_reports_path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                for item in data:
                    if isinstance(item, dict):
                        raw_entries.append((item, bug_reports_path.as_posix()))
        except Exception:
            pass

    if bug_overview_html and bug_overview_html.exists():
        try:
            html_content = bug_overview_html.read_text(encoding="utf-8")
            match = re.search(
                r'<script[^>]+id=["\']bug-reports-metadata["\'][^>]*>\s*(\{.*?\})\s*</script>',
                html_content,
                re.DOTALL,
            )
            if match:
                meta = json.loads(match.group(1))
                for item in meta.get("bug_reports", []):
                    if isinstance(item, dict):
                        raw_entries.append((item, bug_overview_html.as_posix()))
        except Exception:
            pass

    documented: dict[str, dict] = {}
    for bug, source in raw_entries:
        if not _is_valid_bug_report(bug):
            continue
        if not _matches_test_file(str(bug.get("test_file", "")), test_file):
            continue

        full_name = str(bug["test_name"]).strip()
        base_name = normalize_test_name(full_name)
        info = {
            "id": str(bug.get("id", "BUG")).strip(),
            "title": str(bug.get("title", full_name)).strip(),
            "actual_result": str(bug.get("actual_result", "")).strip(),
            "source": source,
        }
        documented.setdefault(full_name, info)
        documented.setdefault(base_name, info)

    return documented


def extract_test_tc_map(test_file: Path) -> dict[str, list[str]]:
    """Namapuje názvy testovacích funkcí v souboru na TC ID uvedená v jejich docstringu."""
    mapping: dict[str, list[str]] = {}
    try:
        tree = ast.parse(test_file.read_text(encoding="utf-8"), filename=str(test_file))
    except Exception:
        return mapping

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            doc = ast.get_docstring(node) or ""
            tc_ids = TC_ID_PATTERN.findall(doc)
            if tc_ids:
                mapping[node.name] = tc_ids
    return mapping


def parse_junit_results(junit_path: Path) -> tuple[list[str], list[str], list[str]]:
    """Vyparsuje výsledky jednotlivých testů z JUnit XML (passed/xfailed, failed, errors)."""
    tree = ET.parse(junit_path)
    root = tree.getroot()

    passed: list[str] = []
    failed: list[str] = []
    errors: list[str] = []

    for testcase in root.iter("testcase"):
        name = (testcase.attrib.get("name") or "").strip()
        if not name:
            continue
        if testcase.find("error") is not None:
            errors.append(name)
        elif testcase.find("failure") is not None:
            failed.append(name)
        else:
            passed.append(name)

    return passed, failed, errors


def _match_documented_bug(
    failed_test: str,
    documented_bugs: dict[str, dict],
    known_bugs: set[str],
    test_tc_map: dict[str, list[str]],
) -> str | None:
    """Vrátí popis zdokumentované chyby aplikace, pokud jí padající test odpovídá; jinak None."""
    base_name = normalize_test_name(failed_test)

    if failed_test in documented_bugs:
        info = documented_bugs[failed_test]
        return f"{info['id']} ({info['source']})"
    if base_name in documented_bugs:
        info = documented_bugs[base_name]
        return f"{info['id']} ({info['source']})"

    if failed_test in known_bugs or base_name in known_bugs:
        return "explicitní --known-bug"

    for tc_id in test_tc_map.get(base_name, []):
        if tc_id in known_bugs:
            return f"explicitní --known-bug ({tc_id})"

    return None


def run_pytest_stability(
    test_file: Path,
    runs: int,
    documented_bugs: dict[str, dict] | None = None,
    known_bugs: set[str] | None = None,
    test_tc_map: dict[str, list[str]] | None = None,
    allow_documented_bugs: bool = True,
) -> tuple[bool, list[str], dict[str, str]]:
    """Spustí testy opakovaně v pytestu pro ověření stability (anti-flakiness).

    Testy, které poctivě a konzistentně padají ve všech bězích na zdokumentované chybě aplikace,
    neblokují dokončení práce. Jakýkoli nezdokumentovaný pád, chyba setupu/fixture nebo
    nekonzistentní chování mezi běhy (flakiness) způsobí selhání kontroly.
    """
    documented_bugs = documented_bugs or {}
    known_bugs = known_bugs or set()
    test_tc_map = test_tc_map or {}

    logs: list[str] = []
    matched_documented: dict[str, str] = {}
    run_failure_sets: list[frozenset[str]] = []

    with tempfile.TemporaryDirectory(prefix="dod_pytest_") as tmp_dir:
        for run_idx in range(1, runs + 1):
            junit_file = Path(tmp_dir) / f"run_{run_idx}.xml"
            cmd = [
                sys.executable,
                "-m",
                "pytest",
                str(test_file),
                "-v",
                f"--junitxml={junit_file}",
            ]
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )

            # Exit code jiný než 0 (vše OK / xfail) a 1 (selhání testu) znamená chybu kolekce, syntaxe nebo prostředí
            if result.returncode not in (0, 1) or not junit_file.exists():
                error_preview = (result.stdout or "") + "\n" + (result.stderr or "")
                preview_lines = [l for l in error_preview.splitlines() if l.strip()][-20:]
                logs.append(
                    f"Běh {run_idx}/{runs} SELHAL (chyba běhu pytestu, exit code {result.returncode}):\n"
                    + "\n".join(preview_lines)
                )
                return False, logs, matched_documented

            passed_tests, failed_tests, error_tests = parse_junit_results(junit_file)

            if error_tests:
                logs.append(
                    f"Běh {run_idx}/{runs} SELHAL na chybě setupu/fixture (ERROR): {', '.join(error_tests)}"
                )
                return False, logs, matched_documented

            if result.returncode == 0 and not failed_tests:
                run_failure_sets.append(frozenset())
                logs.append(f"Běh {run_idx}/{runs}: ÚSPĚCH (PASS, {len(passed_tests)} testů)")
                continue

            if not allow_documented_bugs:
                error_preview = (result.stdout or "") + "\n" + (result.stderr or "")
                preview_lines = [l for l in error_preview.splitlines() if l.strip()][-20:]
                logs.append(
                    f"Běh {run_idx}/{runs} SELHAL (strict režim, exit code {result.returncode}):\n"
                    + "\n".join(preview_lines)
                )
                return False, logs, matched_documented

            unexpected_failures: list[str] = []
            run_documented: dict[str, str] = {}
            for failed_test in failed_tests:
                bug_ref = _match_documented_bug(failed_test, documented_bugs, known_bugs, test_tc_map)
                if bug_ref:
                    run_documented[failed_test] = bug_ref
                else:
                    unexpected_failures.append(failed_test)

            if unexpected_failures:
                error_preview = (result.stdout or "") + "\n" + (result.stderr or "")
                preview_lines = [l for l in error_preview.splitlines() if l.strip()][-20:]
                logs.append(
                    f"Běh {run_idx}/{runs} SELHAL – nezdokumentované pády ({', '.join(unexpected_failures)}):\n"
                    + "\n".join(preview_lines)
                )
                return False, logs, matched_documented

            matched_documented.update(run_documented)
            run_failure_sets.append(frozenset(failed_tests))
            doc_summary = ", ".join(f"{name} [{ref}]" for name, ref in sorted(run_documented.items()))
            logs.append(
                f"Běh {run_idx}/{runs}: STABILNÍ ({len(passed_tests)} PASS, {len(run_documented)} zdokumentovaných chyb aplikace: {doc_summary})"
            )

    # Kontrola determinismu napříč všemi běhy (anti-flakiness i pro padající testy)
    if len(set(run_failure_sets)) > 1:
        logs.append(
            "NESTABILITA (FLAKINESS): Množina padajících testů se mezi jednotlivými běhy lišila – test není deterministický."
        )
        return False, logs, matched_documented

    return True, logs, matched_documented


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Skript 'Definice hotovo' pro automatizované testy (kontrola pokrytí, pravidel a stability)."
    )
    parser.add_argument("--tc-file", required=True, type=Path, help="Cesta k souboru se schválenými Test Casy (.md)")
    parser.add_argument("--test-file", required=True, type=Path, help="Cesta k implementovanému testovacímu souboru (.py)")
    parser.add_argument("--runs", type=int, default=3, help="Počet opakovaných běhů v pytestu (default: 3)")
    parser.add_argument("--pages-dir", type=Path, default=Path("pages"), help="Složka s Page Objecty pro audit (default: pages)")
    parser.add_argument("--skip-runs", action="store_true", help="Přeskočit spouštění pytestu (pouze statická kontrola)")
    parser.add_argument(
        "--bug-reports",
        type=Path,
        default=DEFAULT_BUG_REPORTS_JSON,
        help="Cesta k JSON souboru se zdokumentovanými chybami aplikace (default: reports/bug_reports.json)",
    )
    parser.add_argument(
        "--bug-overview-html",
        type=Path,
        default=DEFAULT_BUG_OVERVIEW_HTML,
        help="Cesta k HTML přehledu chyb s vloženými metadaty (default: docs/bug_overview.html)",
    )
    parser.add_argument(
        "--known-bug",
        action="append",
        default=[],
        help="Název testu nebo TC ID, které poctivě padá na zdokumentované chybě aplikace (lze zadat vícekrát)",
    )
    parser.add_argument(
        "--strict-failures",
        action="store_true",
        help="Přísný režim: netolerovat ani pády na zdokumentovaných chybách aplikace (vyžaduje 100%% PASS)",
    )

    args = parser.parse_args()

    print("=" * 75)
    print(" SKRIPT DEFINICE HOTOVO (DoD) - AUTOMATIZOVANÉ TESTY")
    print("=" * 75)
    print(f"Zdrojové Test Casy:   {args.tc_file}")
    print(f"Testovací soubor:     {args.test_file}")
    print(f"Požadováno běhů:      {args.runs}x")
    print("-" * 75)

    errors: list[str] = []

    # 1. Extrakce a kontrola TC ID
    try:
        tc_ids = extract_tc_ids(args.tc_file)
        if not tc_ids:
            errors.append(f"V souboru {args.tc_file} nebyla nalezena žádná ID test casů (např. [TC-US02-01]).")
        else:
            print(f" [OK] Nalezeno {len(tc_ids)} schválených Test Casů: {', '.join(tc_ids)}")
    except Exception as e:
        errors.append(f"Chyba při čtení souboru TC: {e}")
        tc_ids = []

    # 2. Kontrola pokrytí v testovacím kódu
    if tc_ids:
        try:
            covered, missing = check_tc_coverage(tc_ids, args.test_file)
            print(f" [INFO] Pokrytí: {len(covered)}/{len(tc_ids)} ({len(covered)/len(tc_ids)*100:.1f} %)")
            if missing:
                errors.append(f"Chybí implementace pro následující Test Casy: {', '.join(missing)}")
            else:
                print(" [OK] 100% pokrytí: Každý schválený Test Case má svůj implementovaný test.")
        except Exception as e:
            errors.append(f"Chyba při kontrole testovacího souboru: {e}")

        # Kontrola unikátnosti TC napříč celým projektem (prevence vzniku duplicitních testů)
        try:
            tests_root = Path("tests")
            duplicates = check_tc_uniqueness_across_project(args.test_file, tc_ids, tests_root)
            if duplicates:
                for dup_err in duplicates:
                    errors.append(dup_err)
            else:
                print(" [OK] Unikátnost TC: Žádný z test casů není duplicitně implementován v jiném souboru.")
        except Exception as e:
            errors.append(f"Chyba při kontrole unikátnosti TC: {e}")

    # 3. Statický audit testovacího souboru
    try:
        test_findings = audit_test_file(args.test_file)
        if test_findings:
            for line_no, desc in test_findings:
                errors.append(f"Statická chyba v {args.test_file}:{line_no}: {desc}")
        else:
            print(" [OK] Statický audit testů: Zero inline locators, žádná pevná čekání ani slabé asserty.")
    except Exception as e:
        errors.append(f"Chyba při statickém auditu testu: {e}")

    # 4. Statický audit Page Objectů
    try:
        page_findings = audit_page_files(args.pages_dir)
        if page_findings:
            for page_path, line_no, desc in page_findings:
                errors.append(f"Statická chyba v POM {page_path}:{line_no}: {desc}")
        else:
            print(" [OK] Statický audit Page Objectů: Žádný XPath, :nth-child ani CSS třídy.")
    except Exception as e:
        errors.append(f"Chyba při auditu Page Objectů: {e}")

    # 5. Stabilita testů (anti-flakiness běhy)
    matched_documented_bugs: dict[str, str] = {}
    if not errors and not args.skip_runs:
        documented_bugs = load_documented_bugs(args.bug_reports, args.bug_overview_html, args.test_file)
        known_bugs = {item.strip() for item in args.known_bug if item.strip()}
        test_tc_map = extract_test_tc_map(args.test_file)

        print(f" [INFO] Spouštím stabilitní test ({args.runs}x opakovaný běh v pytestu)...")
        passed, run_logs, matched_documented_bugs = run_pytest_stability(
            args.test_file,
            args.runs,
            documented_bugs=documented_bugs,
            known_bugs=known_bugs,
            test_tc_map=test_tc_map,
            allow_documented_bugs=not args.strict_failures,
        )
        for log in run_logs:
            print(f"   {log}")
        if not passed:
            errors.append(
                f"Test selhal během stabilitního ověření ({args.runs}x po sobě). "
                "Pokud jde o chybu aplikace, nejprve ji zdokumentuj skillem bug-reporting (reports/bug_reports.json / docs/bug_overview.html) nebo předej --known-bug."
            )
    elif args.skip_runs:
        print(" [INFO] Spouštění pytestu přeskočeno (--skip-runs).")

    # Vyhodnocení celkového výsledku
    print("-" * 75)
    if errors:
        print(" VÝSLEDEK DEFINICE HOTOVO: [NENÍ HOTOVO] (Exit code 1)")
        print("-" * 75)
        print("Nalezené nedostatky:")
        for idx, err in enumerate(errors, start=1):
            print(f" {idx}. {err}")
        print("\nAgent musí chyby opravit a spustit kontrolu znovu.")
        print("Pokud je chyba způsobena blokací v aplikaci, ohlaste stav BLOKOVÁNO.")
        return 1

    if matched_documented_bugs:
        print(" VÝSLEDEK DEFINICE HOTOVO: [HOTOVO - ZDOKUMENTOVANÉ CHYBY APLIKACE] (Exit code 0)")
        print("-" * 75)
        print("Všechny požadavky Definice hotovo byly splněny. Následující testy poctivě a stabilně padají na zdokumentovaných chybách aplikace:")
        for test_name, bug_ref in sorted(matched_documented_bugs.items()):
            print(f" - {test_name}: {bug_ref}")
        print("Výstup je připraven k review a začlenění (merge).")
        return 0

    print(" VÝSLEDEK DEFINICE HOTOVO: [HOTOVO] (Exit code 0)")
    print("-" * 75)
    print("Všechny požadavky Definice hotovo byly úspěšně splněny.")
    print("Výstup je připraven k review a začlenění (merge).")
    return 0


if __name__ == "__main__":
    sys.exit(main())

