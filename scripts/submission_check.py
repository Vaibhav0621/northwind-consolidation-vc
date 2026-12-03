"""Check the local assessment handoff. No network, pushing, or email sending."""

from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parent.parent


def main():
    checks = []

    def check(name, condition, details=None):
        checks.append({"name": name, "pass": bool(condition), "details": details})

    def read(name):
        return json.loads((ROOT / name).read_text(encoding="utf-8"))

    required = ["README.md", "ARCHITECTURE.md", "ARCHITECTURE.pdf", "DECISIONS.md", "VALIDATION.md",
                "REFLECTION.md", "REFLECTION.pdf", "transcripts/codex_session.jsonl", "transcripts/manifest.json",
                "output/consolidated_tb.csv", "output/balance_sheet.json", "output/profit_and_loss.json",
                "output/changes_in_equity.json", "output/eliminations.csv", "output/issues.json",
                "output/control_figures_vc.json", "output/consolidation_journals.json", "PUSH_AND_SUBMIT.txt",
                "submission/email_template.txt"]
    for name in required:
        check(f"Required artifact: {name}", (ROOT / name).is_file() and (ROOT / name).stat().st_size > 0)
    if not all(c["pass"] for c in checks):
        raise SystemExit("Required artifacts are missing; no readiness report produced")
    for name, limit in [("ARCHITECTURE.pdf", 6), ("REFLECTION.pdf", 1)]:
        # Scope: these are known ReportLab-generated PDFs; visual QA uses PyMuPDF separately.
        count = len(re.findall(rb"/Type\s*/Page\b", (ROOT / name).read_bytes()))
        check(f"Page limit: {name}", 1 <= count <= limit, {"pages": count, "limit": limit})
    decisions = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    check("Five to seven documented decisions", 5 <= len(re.findall(r"^## \d+\.", decisions, re.M)) <= 7)
    for commit in ["dbf9acb", "396ec80", "69bcc6e"]:
        result = subprocess.run(["git", "cat-file", "-e", commit + "^{commit}"], cwd=ROOT, capture_output=True)
        check(f"Real correction commit preserved: {commit}", result.returncode == 0)
    controls = read("output/control_figures_vc.json")
    expected = {"group_revenue", "group_profit", "profit_owners", "profit_nci", "nci_closing", "goodwill_closing",
                "translation_reserve_movement", "total_assets", "total_equity", "intercompany_difference", "sgd_bank_gbp", "journals"}
    check("All twelve appendix keys", {k for k in controls if not k.startswith("_")} == expected)
    check("Control filename aliases identical", (ROOT / "output/control_figures.json").read_bytes() == (ROOT / "output/control_figures_vc.json").read_bytes())
    check("Unknown figures include reasons", all(k in controls["_reasons"] for k in expected if controls[k] is None))
    status = read("output/run_status.json")
    check("Unresolved source evidence remains disclosed", status["status"] == "completed_with_issues" and not status["final_signoff_ready"] and
          status["control_exceptions"] == 2 and status["unresolved_measurements"] == 1 and status["held_journals"] == 4)
    batches = read("output/consolidation_journals.json")
    check("Seven complete balanced consolidation batches", len(batches) == 7 and all(j["balanced"] and abs(Fraction(j["unrounded_difference_gbp"])) <= Fraction("1e-35") for j in batches))
    baseline = read("verification/source_baseline.json")
    check("Original source bytes preserved", all(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest for name, digest in baseline["inputs_sha256"].items()))
    manifest = read("output/run_manifest.json")
    check("Calculation inputs match original bundle", manifest["inputs_sha256"] == baseline["inputs_sha256"])
    fresh = read("verification/fresh_clone_check.json")
    check("Clean fresh-clone verification passed", fresh["all_passed"])
    verified = fresh.get("calculation_code_sha256", {})
    calculation_paths = sorted((ROOT / "northwind").glob("*.py")) + [ROOT / "tests/test_consolidation.py", ROOT / "scripts/independent_check.py"]
    current = {str(p.relative_to(ROOT)).replace("\\", "/"): hashlib.sha256(p.read_bytes()).hexdigest() for p in calculation_paths}
    check("Fresh clone tested this exact calculation/test code", current == verified)
    check("Independent calculation report passed", read("verification/independent_results.json")["all_passed"])
    transcript = read("transcripts/manifest.json")
    transcript_bytes = (ROOT / "transcripts/codex_session.jsonl").read_bytes()
    check("Conversation snapshot hash matches manifest", hashlib.sha256(transcript_bytes).hexdigest() == transcript["export_sha256"])
    records = [json.loads(line) for line in transcript_bytes.decode("utf-8").splitlines()]
    check("Conversation snapshot record count matches", len(records) == transcript["exported_record_count"])
    check("Email includes candidate and bundle", "Vaibhav Chauhan" in (ROOT / "submission/email_template.txt").read_text() and "NWG-D0BC" in (ROOT / "submission/email_template.txt").read_text())
    report = {"bundle_id": "NWG-D0BC", "candidate": "Vaibhav Chauhan",
              "submission_package_ready": all(c["pass"] for c in checks), "financial_signoff_ready": False,
              "remaining_external_actions": ["Push existing Git history to GitHub", "Grant assessor access if private", "Generate email with real repository URL and send to original assessment contact"],
              "conversation_cutoff_utc": transcript["conversation_cutoff_utc"], "checks": checks}
    (ROOT / "verification/submission_readiness.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    for item in checks:
        print(f"{'PASS' if item['pass'] else 'FAIL'}: {item['name']}")
    if not report["submission_package_ready"]:
        raise SystemExit(1)
    print("LOCAL SUBMISSION PACKAGE READY. Publishing and sending remain user actions.")


if __name__ == "__main__":
    main()
