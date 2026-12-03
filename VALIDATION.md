# Validation and actual AI corrections

Vaibhav Chauhan | NWG-D0BC

## Reproduce

```sh
python -m northwind
python -m unittest -v
python scripts/independent_check.py
```

The original bundle generates provisional outputs, with 77 passing mechanical checks and 2 control exceptions. The test suite has 17 tests. The independent checker has 24 checks, including seven exported consolidation batches. These counts describe the delivered version, not a claim that unresolved inputs are correct.

## What is checked in code

- All three raw, normalized, post-journal and post-functional-correction TBs balance. Invalid/non-finite numbers and bad debit/credit lines are rejected. Codes remain strings.
- Every India monthly account covers April-December exactly once, ties to the YTD TB and supports acquisition-period splitting. April-June profit agrees to completion accounts; acquisition capital/reserves agree to the ledger.
- Group accounts/mapping destinations are unique and valid; the deferred-income semantic contradiction must be resolved through an evidence decision.
- Six subledger totals are checked against **pre-journal** books. UK AR and AP differ by GBP 45,000 each. This is an exception, not a passing reconciliation or supported adjustment.
- Journals validate entity/date/accounts/one-sided positive lines/balance. JE-006's injection cannot suppress checks/issues. A duplicate is detected by numeric value, not decimal formatting. Uncertain journals remain held.
- Rates require positive finite values, unique pairs/types, correct date and quote convention. Cross-rate paths cannot mix rate types. A missing closing SGD rate produces dependent nulls; missing required India H2 FX blocks.
- IC invoice legs agree; invoice totals tie to the ledgers and UK original-currency payable. Missing invoice and FX corrections precede elimination. All seven consolidation batches balance, including UK opening equity, India acquisition, the historical group anchor and NCI allocations. Eliminated balances/income/expense are zero.
- India closing net assets, NCI, group TB, profit attribution, balance-sheet equation and changes-in-equity reconcile. Source references resolve to input text. Equations retain unresolved symbols, so missing data cannot disappear as zero.

## Independently recomputed figures

`scripts/independent_check.py` rereads original sources using exact `Fraction` arithmetic, separate account sets and explicitly adjudicated journal IDs. It imports no engine, rate resolver or symbolic amount class. Results are in `verification/independent_results.json`.

- Revenue: GBP **28,301,607.81** from US external revenue, UK sales and India July-December revenue; excludes internal fees.
- India April-June profit: INR **18,000,000**. July-December profit before journals: INR **42,000,000**; after posted expense journals: INR **35,050,000**. The INR 1.1m freight reclassification does not change profit.
- NCI profit: **20% x INR 35,050,000 / (1.2840 x 83.95) = GBP 65,032.78**.
- Closing NCI: **20% x INR 713,050,000 / (1.2530 x 85.62) = GBP 1,329,302.08**.
- Goodwill: **(INR 690,000,000 - 80% x INR 678,000,000) / (1.2530 x 85.62) = GBP 1,375,815.07**.
- Original IC balance mismatch: **USD 640,000 / 1.2530 - GBP 490,707.72 = GBP 20,066.42**. Causes: missing USD 10,160 / 1.2530 = GBP 8,108.54; booked USD 629,840 / 1.2530 less GBP 490,707.72 = GBP 11,957.88.
- Elimination FX gain: **USD 640,000 / 1.2780 - (GBP 490,707.72 + USD 10,160 / 1.2530) = GBP 1,966.21**. Positive gain means a negative signed expense in account 7300.
- Owners' translation movement: GBP **43,786.11**. NCI FX movement: GBP **-21,688.98**; total group FX movement: GBP **22,097.13**, under the disclosed opening-equity completeness convention.

The checker also compares the constant components of profit/assets/equity and total liabilities. Constants of unresolved expressions are **not final valuations**. Final group profit, owners' profit, total assets/equity and SGD bank remain null; no outside rate is used.

## Changed-input evidence

All tests modify temporary copies and verify original sources remain unchanged:

- Add SGD closing FX of 1.75 **only to a test copy**: bank becomes 40000 / 1.75, profit/assets change by the same delta, and owners' translation movement remains unchanged. This is a test scenario, not a submission input.
- Increase US staff expense and accrued liability by USD 100: predict profit falls by 100 / 1.2780 and liabilities rise by 100 / 1.2530 before running.
- Reformat duplicate amounts as `4.8e4` and `48000`: JE-019 must still be held.
- Break the US TB by USD 1 after a successful run: generation blocks and old statement files disappear.
- Remove mandatory India H2 FX: generation blocks. Try to approve JE-006: structural invalidity remains non-overridable.
- Supply all missing evidence on a test copy, reconcile controls and explicitly reject held journals: strict mode becomes successful. Original unresolved data remain strict exit 2.
- Run unchanged inputs twice: compare all generated bytes, input bytes and both control filename aliases.
- Repeat output generation in separate Python processes with three different hash seeds: every generated byte must agree, including audit-check order.
- Change India ownership consistently from 80% to 70% on a test copy: NCI rises from 20% to 30%, goodwill changes by 10% of completion net assets at closing, and group revenue/profit remain fully consolidated.
- Independently sum every exported elimination batch with Fraction arithmetic using its unrounded CSV column. Presentation rounding is disclosed separately; no invented one-cent posting is used to conceal a difference.

Source-control check: initial Git auto-normalization stored LF versions of the supplied CRLF CSVs. The original working inputs were never changed. `data/** -text` restores byte preservation in repository blobs/checkouts; the correction is recorded transparently in the work log. Fresh-clone verification checks source hashes and generated outputs, not just text equality.

Final fresh-clone evidence in `verification/fresh_clone_check.json` identifies the tested calculation commit. It records consolidation, all 17 tests and all 24 independent checks with Python site packages disabled (`-S`), identical source/output bytes and a clean checkout. A subsequent commit may add only verification evidence and the final transcript snapshot; it does not alter that tested calculation code.

## Three real AI implementation mistakes

These are actual failures observed during development; none was deliberately inserted to satisfy the assessment. Full failing tool outputs are in the transcript.

1. **Wrong IC FX sign.** In d28e1aa the assistant used income minus expense as a debit residual. Removing credit income creates a debit, so the balancing FX leg is expense minus income. The first run stopped at the IC journal balance gate. **Fixed by dbf9acb**; each IC batch now balances, the FX residual is a gain and independent recomputation agrees.
2. **Numeric-format-sensitive duplicate detection.** Fingerprints converted parsed Decimals back to strings. A real mutation test changed JE-019 to numerically equal `4.8e4`/`48000`; it was incorrectly posted. **Fixed by 396ec80** by comparing Decimal values directly; the regression test now holds it.
3. **Hard-coded readiness failure.** Strict mode always returned 2, even after a disposable input copy resolved every outstanding blocker. The test returned 2 when 0 was expected. **Fixed by 69bcc6e**: readiness derives from unresolved measurement/review/control state; both resolved and unresolved scenarios are covered.

Earlier PDF import/version-path mistakes are recorded in `docs/DEVELOPMENT_NOTES.md`, but are not substituted for the three substantive implementation mistakes above.

Fresh-clone checking later exposed another real reproducibility defect: invoice checks iterated a set without sorting, so `validation_checks.json` order varied between processes even though all financial outputs agreed. Sorting the invoice keys and adding a cross-process regression corrected it. The failed fresh-clone result and failing regression remain in the transcript.

## Limits of the evidence

Balanced equations and an independent arithmetic path cannot establish that the opening group equity is complete, a held journal is economically wrong, or a real reviewer approved the decision file. Historical UK acquisition accounting is not supplied/reconstructed. The supplied historical group retained-equity anchor is resolved through an explicit balanced reclassification, not an invented historical rate. AR/AP contradictions remain open. The conclusions are conditional on the disclosed posted-ledger/opening-equity basis; the package is ready for assessment submission, not financial sign-off.
