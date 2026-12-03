"""One-command runner; no third-party libraries or network access required."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import sys

from .engine import Engine
from .inputs import Blocked
from .money import Amount, reported

ROOT = Path(__file__).resolve().parent.parent
BASE_FILES = {
    "consolidated_tb.csv", "balance_sheet.json", "profit_and_loss.json", "changes_in_equity.json",
    "eliminations.csv", "issues.json", "control_figures.json", "journal_register.json",
    "review_queue.json", "source_registry.json", "equity_bridge.json", "validation_checks.json",
    "audit_trail.json", "run_manifest.json", "run_status.json",
    "consolidation_journals.json",
}


def json_bytes(value):
    return (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def atomic_write(path, data):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_bytes(data)
    temporary.replace(path)


def serialize_posting(row, reasons):
    return {key: value for key, value in row.items() if key != "value"} | {
        **row["value"].payload(reasons), "unrounded_constant_gbp": str(row["value"].constant),
    }


def write_csv(path, rows, fields):
    import io
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n", extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    atomic_write(path, stream.getvalue().encode("utf-8"))


def csv_amount(amount, reasons):
    data = amount.payload(reasons)
    return {"balance_gbp": f"{data['amount_gbp']:.2f}" if amount.known else "null",
            "unrounded_balance_gbp": str(amount.constant) if amount.known else "null",
            "debit_gbp": f"{max(0, data['amount_gbp']):.2f}" if amount.known else "null",
            "credit_gbp": f"{max(0, -data['amount_gbp']):.2f}" if amount.known else "null",
            "constant_component_gbp": f"{reported(amount.constant):.2f}",
            "unresolved_adjustments": json.dumps({k: str(v) for k, v in sorted(amount.terms.items())}, sort_keys=True),
            "reason": data.get("reason", "")}


def owned_files(output):
    # Delete only engine-owned files, never arbitrary output-directory contents.
    files = set(BASE_FILES)
    for path in output.glob("control_figures_*.json"):
        if re.fullmatch(r"control_figures_[a-z]{1,12}\.json", path.name):
            files.add(path.name)
    return files


def main(argv=None):
    parser = argparse.ArgumentParser(description="Northwind FY2024 consolidation; original data is read-only")
    parser.add_argument("--input", type=Path, default=ROOT / "data")
    parser.add_argument("--output", type=Path, default=ROOT / "output")
    parser.add_argument("--decisions", type=Path, default=ROOT / "review_decisions.json")
    parser.add_argument("--initials", default="vc")
    parser.add_argument("--strict", action="store_true", help="Return 2 when unresolved measurement or review issues remain")
    parser.add_argument("--trace", metavar="GROUP_ACCOUNT", help="Print all contributing source rows after running")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[a-zA-Z]{1,12}", args.initials):
        parser.error("--initials must contain 1-12 letters")
    source, output = args.input.resolve(), args.output.resolve()
    if output == source or output in source.parents or source in output.parents:
        parser.error("Input and output directories must be disjoint")
    if output == ROOT or output == Path(output.anchor):
        parser.error("Use a dedicated output directory")
    output.mkdir(parents=True, exist_ok=True)
    decisions = {}
    engine = Engine(source, decisions)
    try:
        raw_decisions = args.decisions.read_bytes()
        decisions = json.loads(raw_decisions)
        if decisions.get("schema_version") != 1:
            raise Blocked("Unsupported decision schema version")
        engine.decisions = decisions
        documents, tb_rows = engine.run()
        documents[f"control_figures_{args.initials.lower()}.json"] = documents["control_figures.json"]
        documents["audit_trail.json"] = {
            "convention": "Debit positive. Unclosed working TB; NCI profit appropriation debits 3200. Statement retained earnings adds total current profit.",
            "unknown_adjustments": engine.reasons,
            "postings": [serialize_posting(row, engine.reasons) for row in engine.group],
            "functional_postings": [{**{key: value for key, value in row.items() if key != "value"},
                                     "currency": engine.entities[row["entity"]]["functional_currency"],
                                     "unrounded_constant_local": str(row["value"].constant),
                                     "unresolved_adjustments": {k: str(v) for k, v in row["value"].terms.items()}}
                                    for row in engine.local],
        }
        code_hashes = {str(p.relative_to(ROOT)).replace("\\", "/"): hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in sorted((ROOT / "northwind").glob("*.py"))}
        manifest = {"bundle_id": "NWG-D0BC", "inputs_sha256": engine.sources.manifest,
                    "code_sha256": code_hashes, "decision_sha256": hashlib.sha256(raw_decisions).hexdigest(),
                    "stages": engine.stages, "initials": args.initials.lower(), "python_requirement": ">=3.11",
                    "arithmetic": "Decimal, 50 significant digits; no intermediate currency rounding",
                    "elimination_format": "Complete balanced journal batches, including subsidiary-equity, investment, goodwill, NCI, acquisition translation and supplied opening-equity anchor. See consolidation_journals.json for unrounded balance checks."}
        manifest["run_id"] = hashlib.sha256(json_bytes(manifest)).hexdigest()
        documents["run_manifest.json"] = manifest
        unresolved = engine.has_blockers()
        documents["run_status.json"] = {
            "status": "completed_with_issues" if unresolved else "completed", "final_signoff_ready": not unresolved,
            "run_id": manifest["run_id"], "checks_passed": sum(c["status"] == "pass" for c in engine.checks),
            "control_exceptions": sum(c["status"] == "exception" for c in engine.checks),
            "unresolved_measurements": len(engine.reasons),
            "held_journals": sum(j["status"] == "held" for j in engine.journals),
            "issue_count": len(engine.issues), "reason": "Review issues.json and review_queue.json before human sign-off. Mechanical readiness is not an accounting approval.",
        }
        for name, value in documents.items():
            if name != "run_status.json":
                atomic_write(output / name, json_bytes(value))
        fields = ["account_code", "account_name", "statement", "balance_gbp", "unrounded_balance_gbp", "debit_gbp", "credit_gbp",
                  "constant_component_gbp", "unresolved_adjustments", "reason", "source_rows"]
        write_csv(output / "consolidated_tb.csv", [{**r, **csv_amount(r["value"], engine.reasons),
                   "source_rows": json.dumps(r["source_refs"])} for r in tb_rows], fields)
        fields = ["entry_id", "entity", "account", "balance_gbp", "unrounded_balance_gbp", "debit_gbp", "credit_gbp",
                  "constant_component_gbp", "unresolved_adjustments", "reason", "explanation", "source_rows"]
        write_csv(output / "eliminations.csv", [{**r, **csv_amount(r["value"], engine.reasons), "explanation": r["reason"],
                   "source_rows": json.dumps(r["source_refs"])} for r in engine.eliminations], fields)
        # Status is the release marker and is replaced last. Per-file replacements are atomic.
        atomic_write(output / "run_status.json", json_bytes(documents["run_status.json"]))
        print(f"{documents['run_status.json']['status']}. Output: {output}")
        print(f"Checks passed: {documents['run_status.json']['checks_passed']}; journals: {documents['control_figures.json']['journals']}")
        if engine.reasons:
            print("Missing closing rate: affected results are null. See issues.json and review_queue.json.")
        if args.trace:
            if args.trace not in engine.coa:
                parser.error("Unknown group account for --trace")
            trace = [serialize_posting(r, engine.reasons) for r in engine.group if r["account"] == args.trace]
            print(json.dumps(trace, indent=2))
            refs = sorted({ref for r in trace for ref in r["source_refs"]})
            print(json.dumps({ref: engine.sources.registry[ref] for ref in refs}, indent=2))
        return 2 if args.strict and unresolved else 0
    except (Blocked, ValueError, KeyError, TypeError, OSError) as exc:
        # Prevent an old successful output being mistaken for this blocked run.
        for name in owned_files(output) - {"issues.json", "run_status.json"}:
            path = output / name
            if path.is_file():
                path.unlink()
        engine.issue("RUN_BLOCKED", [], "blocked", str(exc))
        atomic_write(output / "issues.json", json_bytes(engine.issues))
        atomic_write(output / "run_status.json", json_bytes({"status": "blocked", "reason": str(exc), "final_signoff_ready": False}))
        print(f"Blocked: {exc}. See {output / 'issues.json'}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
