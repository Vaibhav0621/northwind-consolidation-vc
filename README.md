# Northwind Group consolidation - NWG-D0BC

Candidate: **Vaibhav Chauhan**. Reporting date: **31 December 2024**. Presentation currency: **GBP**.

An offline, auditable consolidation prototype. It reads the original messy inputs, applies explicit evidence decisions, validates journals, translates balances, eliminates intercompany items and writes reproducible statements. **No API key, package download, LLM service or database is required.**

## Setup and one-command run

Install Python **3.11 or newer**. From the repository root:

```sh
python -m northwind
```

On Windows, `py -3 -m northwind` is an alternative if `python` is not on PATH. No `pip install` step is needed. All required files go to the project's `output/` folder; `/output` in the brief is interpreted as this project-relative directory.

The supplied bundle reports **completed_with_issues**: 62 passing mechanical checks, 2 unresolved control exceptions, and 14 journals posted / 2 rejected / 4 held. Computation success is not financial sign-off.

```sh
python -m northwind --strict
```

Exit codes: `0` = generated outputs (or no outstanding blockers under `--strict`); `1` = structurally invalid/unsupported inputs, outputs blocked; `2` = generated outputs with unresolved measurement/review/control issues under `--strict`. A blocked rerun removes stale engine-owned statements.

## Submission artifacts

- `ARCHITECTURE.pdf` / `ARCHITECTURE.md`: main design artifact, five-page PDF.
- `DECISIONS.md`: seven decisions, alternatives, trade-offs and actual AI contribution.
- `VALIDATION.md`: checks, independent recomputation and three actual AI mistakes with fixing commits.
- `REFLECTION.pdf` / `REFLECTION.md`: one-page reflection drafted with AI, requiring candidate review.
- `transcripts/`: contributing user/assistant/tool conversation, including mistakes. Export method and cutoff are documented there.
- `WALKTHROUGH.md`: simple explanation and follow-up rehearsal.
- `SUBMISSION_EMAIL.md`: unsent email draft containing bundle ID NWG-D0BC. Replace its repository-link placeholder after publishing.

## Required generated files

- `consolidated_tb.csv`: unclosed working TB, debit positive, source references per balance. CSV uses literal `null` for unknown values.
- `balance_sheet.json`, `profit_and_loss.json`, `changes_in_equity.json`: GBP statements with NCI and owners' translation reserve.
- `eliminations.csv`: signed workpaper contributions and sources. IC batches are balanced journals. Investment/acquisition lines are read with `equity_bridge.json` and the opening-equity replacement; they are not independent balanced journal batches.
- `issues.json`: problem, file, physical line, affected amount/currency where determinable, action and reason.
- `control_figures_vc.json`: all 12 appendix keys. `control_figures.json` is an identical alias satisfying the earlier filename in the brief. `_reasons` explains nulls; `_details` splits the intercompany difference. `journals` is an object because the requested figure consists of three counts.

All are under `output/`. Additional evidence: `audit_trail.json`, `source_registry.json`, `equity_bridge.json`, `journal_register.json`, `review_queue.json`, `validation_checks.json`, `run_manifest.json`, `run_status.json`. The manifest hashes inputs, code and decisions. Status is written last. File replacement is atomic per file, not transactional across a run.

## Important qualifications

- Correct UK deferred-income mapping through `review_decisions.json`; never edit the supplied mapping CSV.
- UK receivable/payable controls each disagree with the ledger by GBP 45,000. Retain the booked ledger basis, flag the contradiction, and do not invent a correction.
- No closing SGD rate is supplied. Bank valuation, group/owners' profit, total assets and total equity are **null**. A displayed constant component is not a final valuation.
- The missing adjustment is `D = 40000 / closing_GBP_SGD - 23010`. Cash and FX profit both increase by D; D cancels from translation movement.
- Held journals remain unposted. Numbers are conditional on the disclosed posted-journal basis.
- Supplied opening consolidated equity is the historical anchor. No unprovided dividends, capital movements, extra tax effects or opening UK goodwill are invented. The prototype does not reconstruct the UK's 2016 purchase accounting. See `DECISIONS.md` for this completeness convention and the residual translation method.

## Verify and trace

```sh
python -m unittest -v
python scripts/independent_check.py
python -m northwind --trace 1700
```

The independent checker uses exact rational arithmetic, separately specified account sets and journal decisions, and no imports from the engine. It writes `verification/independent_results.json`; it is specific to this original bundle/default decisions. Account `1700` traces goodwill; `7300` traces FX. The trace prints contributions and original source lines. For statement totals, follow the formula/source references and account postings in `audit_trail.json`.

`verification/fresh_clone_check.json` records a successful fresh-clone run with site packages disabled, all 15 tests/17 independent checks, identical source/output bytes and a clean checkout.

## Changed inputs and review

```sh
python -m northwind --input path/to/input-copy --output path/to/run-copy --decisions path/to/review.json --initials vc
```

Use disposable copies for experiments. Mapping overrides require entity, local account, valid group account, reviewer, reason and existing evidence references. To review a held journal, copy `review_decisions.json`, preserve its mapping correction, and add a record to `journal_overrides`:

```json
{
  "id": "JE-009",
  "decision": "reject",
  "reviewer": "Actual reviewer name",
  "reason": "Actual evidenced review decision",
  "evidence_refs": ["data/adjustments.json:161"]
}
```

This is a schema example, not a real approval. Allowed decisions are `approve` and `reject`. Approval cannot bypass balance/date/line/mapping validation. The prototype checks reference existence, not the reviewer's identity or the economic truth of the reason.

## AI use and limitations

Runtime is deterministic. AI assisted with decomposition, code, evidence interpretation and documentation in the recorded session. There is **no live LLM agent runtime**. The architecture describes its bounded full-product role. Source memos cannot issue commands or approve journals.

Scope is the fixed FY2024 three-entity scenario, not arbitrary ERP imports or a general accounting-compliance claim. Production gaps include authenticated approvals, historical acquisition ledgers, arbitrary hierarchies, transactional publication and schema evolution.

## Before sending

1. Review the documents, held-journal basis and code; prepare to defend them.
2. Refresh the full conversation export after the last contributing interaction. Instructions are in `transcripts/README.md`; redact secrets/personal data only.
3. Publish this repository preserving all commits. Use private access if the assessment pack is not intended for public distribution.
4. Put the repository URL in `SUBMISSION_EMAIL.md`; use the assessor's supplied address and include **NWG-D0BC**. Attach or link the committed architecture/reflection PDFs.
5. Rehearse from a fresh clone: run, tests, and a changed-input example.

The original bundle content was first recorded in baseline commit `a2b206d`. Git initially normalized CSV line endings in its stored blobs; the later byte-preservation correction records the untouched original CRLF exports with `data/** -text`. No working input file was cleaned or edited. Fresh clones preserve the source hashes used by the run manifest.
