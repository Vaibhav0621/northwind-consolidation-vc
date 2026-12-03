import contextlib
import csv
from decimal import Decimal as D
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from northwind.__main__ import ROOT, main
from northwind.engine import Engine
from northwind.money import Amount


class ConsolidationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="northwind-test-")
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.data = self.folder / "data"
        shutil.copytree(ROOT / "data", self.data)
        self.output = self.folder / "output"
        self.decisions = json.loads((ROOT / "review_decisions.json").read_text())

    def engine(self):
        engine = Engine(self.data, self.decisions)
        docs, rows = engine.run()
        return engine, docs, rows

    def run_cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return main(["--input", str(self.data), "--output", str(self.output), *args])

    def edit_csv(self, filename, transform):
        path = self.data / filename
        with path.open(newline="", encoding="utf-8-sig") as stream:
            reader = csv.DictReader(stream)
            fields, rows = reader.fieldnames, list(reader)
        transform(rows)
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)

    def test_intercompany_journals_balance_and_fx_sign(self):
        engine, _, _ = self.engine()
        for entry in ["ELIM-IC-BS", "ELIM-IC-PL"]:
            total = sum((r["value"] for r in engine.eliminations if r["entry_id"] == entry), Amount())
            self.assertTrue(total.exact_zero(), entry)
        fx = next(r for r in engine.eliminations if r["entry_id"] == "ELIM-IC-PL" and r["account"] == "7300")
        self.assertLess(fx["value"].constant, 0)

    def test_all_consolidation_batches_balance_with_explicit_acquisition_legs(self):
        engine, docs, _ = self.engine()
        batches = {r["entry_id"] for r in engine.eliminations}
        self.assertEqual(batches, {"ELIM-IC-BS", "ELIM-IC-PL", "ELIM-INV-UK", "ELIM-ACQ-IN",
                                   "ELIM-OPENING-EQUITY", "ELIM-NCI-TRANSLATION", "ELIM-NCI-PROFIT"})
        for entry in batches:
            rows = [r for r in engine.eliminations if r["entry_id"] == entry]
            self.assertTrue(sum((r["value"] for r in rows), Amount()).exact_zero(), entry)
            self.assertTrue(all(r["source_refs"] for r in rows))
        acquisition = [r for r in engine.eliminations if r["entry_id"] == "ELIM-ACQ-IN"]
        self.assertEqual({r["account"] for r in acquisition}, {"3100", "3200", "1610", "1700", "3400", "3300"})
        self.assertEqual(len(docs["consolidation_journals.json"]), 7)
        self.assertTrue(all(j["balanced"] for j in docs["consolidation_journals.json"]))

    def test_ownership_change_updates_nci_and_goodwill_without_prorating_revenue(self):
        before, _, _ = self.engine()
        self.edit_csv("entities.csv", lambda rows: next(r for r in rows if r["entity_id"] == "IN").update(ownership_pct="70"))
        path = self.data / "acquisition_note.md"
        path.write_bytes(path.read_bytes().replace(b"80%", b"70%"))
        after, _, _ = self.engine()
        self.assertLess(abs(after.nci_profit.constant - before.nci_profit.constant * D("1.5")), D("1e-35"))
        self.assertLess(abs(after.nci_closing.constant - before.nci_closing.constant * D("1.5")), D("1e-35"))
        expected_goodwill_change = D("67800000") / (D("1.2530") * D("85.62"))
        self.assertLess(abs(after.goodwill.constant - before.goodwill.constant - expected_goodwill_change), D("1e-35"))
        self.assertTrue((after.revenue - before.revenue).exact_zero())
        self.assertTrue((after.profit - before.profit).exact_zero())

    def test_missing_rate_propagates_but_cancels_from_translation(self):
        engine, docs, _ = self.engine()
        figures = docs["control_figures.json"]
        for key in ["group_profit", "profit_owners", "total_assets", "total_equity", "sgd_bank_gbp"]:
            self.assertIsNone(figures[key])
            self.assertIn(key, figures["_reasons"])
        for key in ["group_revenue", "profit_nci", "nci_closing", "goodwill_closing", "translation_reserve_movement"]:
            self.assertIsInstance(figures[key], (int, float))
        self.assertTrue(engine.total_translation_movement.known)

    def test_all_journals_have_defensible_status(self):
        _, docs, _ = self.engine()
        journals = {r["id"]: r for r in docs["journal_register.json"]}
        self.assertEqual(len(journals), 20)
        self.assertEqual(journals["JE-006"]["status"], "rejected")
        self.assertEqual(journals["JE-017"]["status"], "rejected")
        for key in ["JE-009", "JE-016", "JE-019", "JE-020"]:
            self.assertEqual(journals[key]["status"], "held")
        self.assertEqual(docs["control_figures.json"]["journals"], {"posted": 14, "rejected": 2, "held_for_review": 4})
        self.assertTrue(any(i["code"] == "PROMPT_INJECTION" for i in docs["issues.json"]))

    def test_duplicate_journal_detection_ignores_numeric_formatting(self):
        path = self.data / "adjustments.json"
        batch = json.loads(path.read_text())
        duplicate = next(e for e in batch["entries"] if e["id"] == "JE-019")
        duplicate["lines"][0]["debit"] = "4.8e4"
        duplicate["lines"][1]["credit"] = "48000"
        path.write_text(json.dumps(batch, indent=2), encoding="utf-8")
        _, docs, _ = self.engine()
        journal = next(e for e in docs["journal_register.json"] if e["id"] == "JE-019")
        self.assertEqual(journal["status"], "held")

    def test_mapping_and_cost_centre_rows(self):
        engine, docs, _ = self.engine()
        deferred = [r for r in engine.local if r["entity"] == "UK" and r["stage"] == "normalization" and r["account"] == "2300"]
        self.assertEqual(sum(r["value"].constant for r in deferred), D("-180000"))
        wages = [r for r in engine.local if r["entity"] == "UK" and r["stage"] == "normalization" and r["account"] == "6100"]
        self.assertEqual(len(wages), 2)
        self.assertEqual(sum(r["value"].constant for r in wages), D("1625000"))
        mismatches = [r for r in docs["issues.json"] if r["code"] == "SUBLEDGER_MISMATCH"]
        self.assertEqual([r["amount_affected"] for r in mismatches], [45000, 45000])

    def test_monthly_period_and_acquisition(self):
        engine, _, _ = self.engine()
        self.assertEqual(engine.pre_profit_inr, D("18000000"))
        self.assertEqual(engine.post_profit_inr, D("42000000"))
        # Fourteen posted journals include INR 1.85m power, 2.4m gratuity, 2.7m interest.
        self.assertEqual(sum(r["value"].constant for r in engine.local if r["entity"] == "IN" and engine.coa[r["account"]]["statement"] == "PL"), D("-35050000"))

    def test_added_closing_rate_resolves_unknown_without_changing_cta(self):
        before, _, _ = self.engine()
        with (self.data / "fx_rates.csv").open("a", encoding="utf-8") as stream:
            stream.write("GBP,SGD,closing,1.7500,2024-12-31,SGD per 1 GBP\n")
        after, docs, _ = self.engine()
        self.assertFalse(after.reasons)
        self.assertAlmostEqual(docs["control_figures.json"]["sgd_bank_gbp"], 40000 / 1.75, places=2)
        delta = D(40000) / D("1.75") - D("23010")
        self.assertLess(abs(after.profit.constant - before.profit.constant - delta), D("1e-35"))
        self.assertLess(abs(after.assets.constant - before.assets.constant - delta), D("1e-35"))
        self.assertLess(abs(after.owners_translation_movement.constant - before.owners_translation_movement.constant), D("1e-35"))

    def test_expense_mutation_has_predicted_profit_effect(self):
        before, _, _ = self.engine()
        def change(rows):
            for row in rows:
                if row["account_code"] == "6100":
                    row["debit"] = str(D(row["debit"]) + 100)
                if row["account_code"] == "2200":
                    row["credit"] = str(D(row["credit"]) + 100)
        self.edit_csv("tb_us.csv", change)
        after, _, _ = self.engine()
        self.assertLess(abs(after.profit.constant - before.profit.constant + D(100) / D("1.278")), D("1e-35"))
        self.assertLess(abs(after.liabilities.constant - before.liabilities.constant - D(100) / D("1.253")), D("1e-35"))

    def test_reproducible_outputs_and_unchanged_sources(self):
        source_before = {p.name: p.read_bytes() for p in self.data.iterdir()}
        self.assertEqual(self.run_cli(), 0)
        first = {p.name: p.read_bytes() for p in self.output.iterdir()}
        self.assertEqual(self.run_cli(), 0)
        self.assertEqual(first, {p.name: p.read_bytes() for p in self.output.iterdir()})
        self.assertEqual(source_before, {p.name: p.read_bytes() for p in self.data.iterdir()})
        self.assertEqual(first["control_figures_vc.json"], first["control_figures.json"])
        self.assertEqual(self.run_cli("--strict"), 2)

    def test_reproducibility_across_process_hash_seeds(self):
        snapshots = []
        for seed in ["1", "2", "3"]:
            environment = dict(os.environ, PYTHONHASHSEED=seed)
            result = subprocess.run([sys.executable, "-S", "-m", "northwind", "--input", str(self.data), "--output", str(self.output)],
                                    cwd=ROOT, env=environment, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            snapshots.append({p.name: p.read_bytes() for p in self.output.iterdir()})
        self.assertEqual(snapshots[0], snapshots[1])
        self.assertEqual(snapshots[1], snapshots[2])

    def test_resolved_input_copy_passes_strict_release_gate(self):
        with (self.data / "fx_rates.csv").open("a", encoding="utf-8") as stream:
            stream.write("GBP,SGD,closing,1.7500,2024-12-31,SGD per 1 GBP\n")
        def resolve_controls(rows):
            for row in rows:
                if row["entity_id"] == "UK":
                    row["control_total"] = "1985000.00" if "receivable" in row["ledger"] else "1210000.00"
        self.edit_csv("subledger_controls.csv", resolve_controls)
        decisions = self.folder / "review.json"
        self.decisions["journal_overrides"] = [{"id": key, "decision": "reject", "reviewer": "test reviewer",
                                                 "reason": "Rejected pending further evidence in test scenario", "evidence_refs": ["data/adjustments.json:1"]}
                                                for key in ["JE-009", "JE-016", "JE-019", "JE-020"]]
        decisions.write_text(json.dumps(self.decisions), encoding="utf-8")
        self.assertEqual(self.run_cli("--decisions", str(decisions), "--strict"), 0)
        status = json.loads((self.output / "run_status.json").read_text())
        self.assertEqual(status["status"], "completed")

    def test_failed_rerun_removes_stale_financial_outputs(self):
        self.assertEqual(self.run_cli(), 0)
        def change(rows):
            rows[0]["debit"] = str(D(rows[0]["debit"]) + 1)
        self.edit_csv("tb_us.csv", change)
        self.assertEqual(self.run_cli(), 1)
        self.assertFalse((self.output / "balance_sheet.json").exists())
        self.assertEqual(json.loads((self.output / "run_status.json").read_text())["status"], "blocked")

    def test_missing_required_rate_blocks(self):
        self.edit_csv("fx_rates.csv", lambda rows: rows.__setitem__(slice(None), [r for r in rows if not (r["base_currency"] == "USD" and r["quote_currency"] == "INR" and r["rate_type"] == "h2_average")]))
        self.assertEqual(self.run_cli(), 1)

    def test_review_cannot_override_unbalanced_journal(self):
        self.decisions["journal_overrides"] = [{"id": "JE-006", "decision": "approve", "reviewer": "test reviewer",
                                                "reason": "attempt to bypass validation", "evidence_refs": ["data/adjustments.json:106"]}]
        from northwind.inputs import Blocked
        with self.assertRaises(Blocked):
            self.engine()

    def test_source_refs_resolve(self):
        engine, docs, _ = self.engine()
        registry = docs["source_registry.json"]
        for row in engine.group:
            self.assertTrue(row["source_refs"])
            self.assertTrue(all(ref in registry for ref in row["source_refs"]))
        good = [r for r in engine.group if r["account"] == "1700"]
        self.assertTrue(any(ref.startswith("data/acquisition_note.md:") for ref in good[0]["source_refs"]))


if __name__ == "__main__":
    unittest.main()
