from __future__ import annotations
import argparse
import json
from pathlib import Path
from xml.etree import ElementTree

def main() -> int:
    parser = argparse.ArgumentParser(description="Summarize ATLAS Playwright JUnit results.")
    parser.add_argument("--results-dir", type=Path, default=Path("test-results"))
    args = parser.parse_args()
    results = []
    for path in sorted(args.results_dir.glob("*-junit.xml")):
        try:
            root = ElementTree.parse(path).getroot()
            suites = [root] if root.tag == "testsuite" else list(root.findall(".//testsuite"))
            totals = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
            for suite in suites:
                for key in totals:
                    totals[key] += int(suite.attrib.get(key, 0))
            results.append({"report": path.name, **totals, "status": "failed" if totals["failures"] or totals["errors"] else "passed"})
        except (ElementTree.ParseError, OSError, ValueError) as exc:
            results.append({"report": path.name, "status": "unreadable", "error": str(exc)})
    payload = {"reports": results, "status": "unknown" if not results else ("failed" if any(r["status"] != "passed" for r in results) else "passed")}
    args.results_dir.mkdir(parents=True, exist_ok=True)
    (args.results_dir / "aeq-summary.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    lines = ["# ATLAS AEQ QA summary", "", f"**Overall status:** {payload['status']}", ""]
    if not results:
        lines.append("No JUnit XML reports were produced. Check dependency installation and application startup logs.")
    else:
        lines += ["| Target report | Status | Tests | Failures | Errors | Skipped |", "|---|---:|---:|---:|---:|---:|"]
        for item in results:
            lines.append(f"| {item['report']} | {item['status']} | {item.get('tests', '-')} | {item.get('failures', '-')} | {item.get('errors', '-')} | {item.get('skipped', '-')} |")
    (args.results_dir / "aeq-summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
