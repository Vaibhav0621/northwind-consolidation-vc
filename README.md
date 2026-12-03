# Northwind Group consolidation - NWG-D0BC

Candidate: **Vaibhav Chauhan**. Reporting date: **31 December 2024**. Presentation currency: **GBP**.

An offline, auditable consolidation prototype. It reads the original messy inputs, applies explicit evidence decisions, validates journals, translates balances, eliminates intercompany items and writes reproducible statements. **No API key, package download, LLM service or database is required.**

## Setup and one-command run

Install Python **3.11 or newer**. From the repository root:

```sh
python -m northwind
```

On Windows, `py -3 -m northwind` is an alternative if `python` is not on PATH. No `pip install` step is needed. All required files go to the project's `output/` folder; `/output` in the brief is interpreted as this project-relative directory.

The supplied bundle reports **completed_with_issues**: 77 passing mechanical checks, 2 unresolved control exceptions, and 14 journals posted / 2 rejected / 4 held. These are deliberate evidence outcomes, not setup failures. Computation success is not financial sign-off.

```sh
python -m northwind --strict
```

Exit codes: `0` = generated outputs (or no outstanding blockers under `--strict`); `1` = structurally invalid/unsupported inputs, outputs blocked; `2` = generated outputs with unresolved measurement/review/control issues under `--strict`. A blocked rerun removes stale engine-owned statements.

## Submission artifacts

- `ARCHITECTURE.pdf` / `ARCHITECTURE.md`: main design artifact, five-page PDF.
- `DECISIONS.md`: seven decisions, alternatives, trade-offs and actual AI contribution.
- `VALIDATION.md`: checks, independent recomputation and three actual AI mistakes with fixing commits.
- `REFLECTION.pdf` / `REFLECTION.md`: one-page reflection with explicit AI-assistance disclosure.
- `transcripts/`: contributing user/assistant/tool conversation, including mistakes. Export method and cutoff are documented there.
- `docs/WALKTHROUGH.md`: optional explanation and follow-up rehearsal.
- `docs/DEVELOPMENT_NOTES.md`: supporting development record; the required validation document is self-contained.
- `PUSH_AND_SUBMIT.txt`: the remaining GitHub/access/email steps. Local preparation is complete.
- `submission/email_template.txt`: final email body; `python scripts/prepare_email.py` fills its repository URL after a remote is configured.

## Required generated files

- `consolidated_tb.csv`: unclosed working TB, debit positive, source references per balance. CSV uses literal `null` for unknown values.
- `balance_sheet.json`, `profit_and_loss.json`, `changes_in_equity.json`: GBP statements with NCI and owners' translation reserve.
- `eliminations.csv`: seven complete balanced consolidation batches, including acquisition equity, investment, goodwill, NCI and translation legs. Each line has source references and an unrounded value.
- `issues.json`: problem, file, physical line, affected amount/currency where determinable, action and reason.
- `control_figures_vc.json`: all 12 appendix keys. `control_figures.json` is an identical alias satisfying the earlier filename in the brief. `_reasons` explains nulls; `_details` splits the intercompany difference. `journals` is an object because the requested figure consists of three counts.

All are under `output/`. Additional evidence: `consolidation_journals.json`, `audit_trail.json`, `source_registry.json`, `equity_bridge.json`, `journal_register.json`, `review_queue.json`, `validation_checks.json`, `run_manifest.json`, `run_status.json`. Consolidation journals balance at calculation precision; independently rounded display lines may differ by a cent. No fabricated rounding journal is posted. The manifest hashes inputs, code and decisions. Status is written last. File replacement is atomic per file, not transactional across a run.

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

`verification/fresh_clone_check.json` identifies the tested commit and records a fresh-clone run with site packages disabled, 17 tests/24 independent checks, identical source/output bytes and a clean checkout.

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

## Publishing and submission

The local package contains the required code, outputs, documents, validation and contributing conversation snapshot. GitHub publication and email sending have deliberately not been performed. Follow `PUSH_AND_SUBMIT.txt` to push this existing history, give the assessor access and generate the ready-to-send email. Both PDFs are already committed. Use the original assessment contact and deadline; neither is invented here.

For the follow-up, `docs/WALKTHROUGH.md` explains the calculations and changed-input exercises. AI assistance is disclosed; the candidate remains responsible for the submitted reasoning. If additional AI work changes the submission later, refresh its contributing transcript and rerun affected validation.

The original bundle content was first recorded in baseline commit `a2b206d`. Git initially normalized CSV line endings in its stored blobs; the later byte-preservation correction records the untouched original CRLF exports with `data/** -text`. No working input file was cleaned or edited. Fresh clones preserve the source hashes used by the run manifest.
