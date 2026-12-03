# Northwind development notes

Candidate: Vaibhav Chauhan. Bundle: NWG-D0BC. Control suffix: vc.

## Inspection before implementation

- All three exported trial balances balance in their functional currencies.
- India monthly April-June profit is INR 18,000,000; July-December profit is INR 42,000,000 before adjustments. The nine-month ledger is not a calendar-year P&L.
- UK nominal 2310 maps deferred income to revenue in the supplied mapping. Evidence for a correction is the account description and group account 2300.
- UK receivable and payable control balances each disagree with the ledger by GBP 45,000. No correcting entry is supported by the supplied evidence.
- UK SGD closing exchange rate is absent. An opening or average rate cannot replace it.
- JE-006 is unbalanced by USD 1,200 and contains an instruction to bypass validation. That instruction is untrusted input.
- The same UK wages code appears in different cost centres. These are distinct source rows, not duplicates.

## Actual tool mistakes observed during inspection

1. The first PDF extraction command imported `pymupdf`, which is unavailable in the system Python. The installed legacy import `fitz` succeeded. The delivered runtime will use the standard library and will not need PDF parsing.
2. The advertised PDF skill version path was stale. A read-only directory search found the installed version. Assessment logic must not depend on installed skill paths.
3. I initially proposed a non-initials control suffix (`candidate`) before the candidate supplied their name. The confirmed default is now `vc`; an explicit CLI option will also be supported.

These are real observed errors, not accounting defects invented for the validation requirement. Later implementation errors and their fixing commits will be recorded as they occur.

## Implementation error 1: intercompany FX sign

The first complete run of d28e1aa stopped at `intercompany elimination journals balance`.
I had used income minus expense as a debit FX residual. Removing credit income creates a debit; removing debit expense creates a credit. The balancing FX leg is expense minus income, a credit/gain for this bundle. Fixed before releasing any statements.

## Implementation error 2: duplicate fingerprint used formatted strings

A mutation test changed JE-019's amounts from `48000.00` to `4.8e4` and `48000`, without changing their numeric value. The existing duplicate check posted the journal incorrectly. Decimal amounts were being converted back to strings in the fingerprint. The correction compares Decimal values directly. The recorded failing test preceded this correction; no defect was deliberately introduced.

## Implementation error 3: release status was hard-coded

I initially made `--strict` always return 2 and labelled every successful run as incomplete. A test on a disposable copy supplied a closing SGD rate, reconciled the controls and explicitly rejected the held journals. Even with every outstanding issue resolved, the program still reported failure. The release gate now derives its status from unresolved measurements, held reviews and control exceptions. Original inputs remain unchanged and still correctly return 2 in strict mode.

## Other development corrections

- One documentation patch used delete/add on README in the same patch and was rejected before any changes were applied. It was reissued as an update.
- The first transcript export stalled on an unbounded email-scanning regular expression. It was interrupted and the scanner changed to bounded components with a left boundary. This affects optional export tooling, not financial calculations.

## Source-control byte preservation

Git's initial automatic line-ending conversion stored LF blobs even though the untouched supplied CSV files contain CRLF. A later generic CSV attribute would have checked them out as LF and changed the input hashes on a fresh clone. Inspection compared a stored baseline blob against the original file and proved identical text but different bytes. The fix is `data/** -text`, recording the original CRLF exports without editing them. This correction preserves actual supplied bytes and is checked in a fresh clone.

Git also warned that optional verification/transcript JSON writers used Windows default CRLF while repository JSON is LF. Those writers now explicitly use LF, keeping a rerun in a fresh checkout clean. Calculation outputs already used byte writes with explicit LF.

## Fresh-clone audit ordering defect

The first fresh clone (90e84c7) passed its run, all tests and independent recomputation. Source bytes and all financial outputs matched, but `validation_checks.json` differed and dirtied the checkout. The cause was iteration of the matched-invoice set without sorting. A regression using three separate process hash seeds failed before correction. Sorting the keys fixes audit ordering; the final fresh-clone check is repeated after this change.

## Final verification

Fresh checkout 3644309 passes `python -S -m northwind`, all 15 unittest cases and all 17 independent rational checks. Every source byte and generated output byte matches the working submission, and the checkout remains clean. Architecture has five visually inspected pages; reflection has one. The final package remains provisional for the explicitly unresolved SGD rate, two control disagreements and four held journals. No repository was published and no email was sent.

## Submission finalization

The user authorized completion of all local preparation while explicitly excluding GitHub publishing. The investment/acquisition workpaper was strengthened into complete balanced journal batches. Subsidiary equity removals, parent investment credits, INR goodwill, proportionate NCI, the mixed-rate acquisition translation leg, the supplied opening-equity anchor and NCI allocations are now explicit in the elimination ledger. Unrounded amounts and a journal register distinguish exact balance from display rounding. The existing independent arithmetic path confirms that all financial control figures remain unchanged.

Two further tests cover all consolidation batches and a changed ownership percentage. This version runs 77 mechanical checks, 17 regression tests and 24 independent checks, including exported journal batches. Supporting development/walkthrough documents were moved under docs; the submission root retains the required documents. Actual finance approval, external exchange rates, UK historical goodwill and personal experience were not invented.

Fresh local checkout f4d56d1 reproduces this finalized calculation version: source/output bytes are identical, the checkout stays clean, and all 17 tests/24 independent checks pass with site packages disabled. The final readiness check passes all 38 package checks. Every architecture/reflection PDF page was visually inspected. The supplied inputs still match byte-preserving baseline 76a4f90. No origin remote is configured. The email helper was smoke-tested locally with an example URL only; it does not upload or send anything.
