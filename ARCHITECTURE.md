# Northwind: evidence-led group consolidation

Vaibhav Chauhan | NWG-D0BC | FY2024 | Design and working prototype

## 1. Product boundary and topology

The product must let a finance reviewer defend every number, including why an unknown remains unknown. A balanced ledger does not establish that an account mapping, posting period or underlying transaction is correct.

Use three logical roles, not a large swarm:

1. **Coordinator, deterministic.** Owns run state, immutable input versions, dependencies and release gates. Dispatches stages and collects evidence. It cannot waive accounting controls.
2. **Evidence/review agent, bounded LLM.** Investigates unfamiliar account descriptions, suggests mappings, groups possible duplicates, explains invoice disagreements and drafts reviewer questions. Its tools are scoped retrieval and proposal submission. It cannot post journals, fetch outside valuations or write final statements.
3. **Accounting/validation executor, deterministic.** Parses typed values, validates proposals, posts approved entries, selects rates, calculates consolidation and checks invariants. A finance reviewer supplies authority for ambiguous decisions; that reviewer is a trust boundary, not an autonomous agent.

The prototype implements the coordinator as explicit methods and the executor in Python. AI evidence interpretation happened in the recorded development session; decisions enter through `review_decisions.json`. There is no live model call, simulated LLM success or API dependency. `review_queue.json` is the concrete hand-off for unresolved evidence requests. Production would put the LLM behind this interface, preserving the calculator's authority.

The group has a USD parent, GBP UK subsidiary and 80%-owned INR India subsidiary acquired on 1 July. Only India's July-December results enter group profit. Group presentation currency is GBP.

## 2. Data contract and accounting flow

Preserve original input bytes and SHA-256 hashes. Readers keep account codes as text, including UK `0031`; amounts become finite Decimals. Distinct cost centres survive normalization. Each row has a file/physical-line reference. Journal IDs point into the original JSON. The source registry preserves original text as evidence, never instructions.

Flow: ingest/validate -> review mappings -> normalize signs/periods -> validate journals -> remeasure monetary items -> match intercompany invoices -> translate -> consolidate -> allocate NCI/equity -> generate statements -> release checks. A manifest records stages and code/decision hashes.

Assets/liabilities use closing rates; US P&L uses annual average; India post-acquisition P&L uses H2 average. Compatible quoted rates form cross rates before inversion. No average/opening rate substitutes for missing closing FX. Calculations use 50 significant digits without intermediate currency rounding; reported amounts round to two decimals, half up.

Reconcile India's April-June profit to completion net assets, then move it into acquisition equity. Proportionate NCI is 20% of acquisition net assets at spot, plus post-acquisition profit at H2 average and its translation movement. Goodwill equals INR consideration less 80% of completion net assets, held in INR and translated at closing.

Match intercompany legs by reference, direction, currency, date and original amount. Record a missing receiving-side management-fee invoice at closing. Remeasure the existing USD payable in UK books. Eliminate reciprocal balances and internal fees with the policy-required FX leg. Acquisition entries remove historical subsidiary equity and parent investment, recognise goodwill/NCI and disclose the acquisition translation leg. Every batch balances before posting.

## 3. Judgment, missing measurements and equity

The LLM helps interpret meaning. It may explain why deferred income mapped to sales is suspicious, but must propose an allowed destination with source evidence. The executor rechecks the change and reports it. The delivered correction is explicit, not a silent source edit.

Journals require a valid FY2024 date/entity, positive one-sided debit/credit lines, mapped accounts and exact balance. JE-006 fails balance despite its instruction to approve. JE-017 is outside FY2024. A possible duplicate, unsupported reversal, unmapped GST account and potentially overlapping depreciation are held. Those four remain unposted. The outputs express the posted-ledger basis, not proof that the held entries are economically invalid.

For missing SGD closing FX, define **D = 40000 / closing_GBP_SGD - 23010**. Cash and FX profit each increase by D. Dependent published values are null with reasons and separately labelled constant components. Symbols cancel only algebraically; a supplied rate on a disposable test copy confirms the predicted cancellation from translation movement.

Opening consolidated GBP equity is the historical anchor. UK equity stays in GBP; India's acquisition equity uses spot. US retained equity and translation initially share a combined bridge, because their historical split is unavailable. A balanced retained-equity/translation journal resolves it to the supplied group opening balance. NCI profit and translation are allocated separately. The resulting translation agrees with the independent net-assets roll-forward. This is conditional on complete opening equity and no unprovided owner transactions/opening goodwill. The UK's 2016 purchase accounting and extra tax effects are not invented.

## 4. Validation, correction and trust boundaries

Checks precede release: raw/normalized/post-journal/translated TBs, monthly ties, completion facts, six subledger controls, invoice legs, corrected intercompany balances, every consolidation batch, eliminated accounts, opening equity, India net assets, NCI/profit attribution, changes in equity, balance sheet and reference resolution.

Failure classes:

- **Structural blocker:** malformed inputs, unknown required mapping, wrong period coverage, unbalanced source TB, missing essential conversion or invalid review. Stop, emit issues/status and remove stale engine-owned statements.
- **Isolated measurement blocker:** missing SGD closing rate. Publish supported numbers and null dependent ones; keep readiness incomplete.
- **Evidence contradiction:** UK AR/AP control differences. Retain booked balances, flag the amounts and prevent sign-off. No plug.
- **Review required:** uncertain journals. Hold and request evidence. A reviewer can approve/reject but cannot override structural invalidity.

Self-correction is bounded: apply one evidence-backed mapping decision, then rerun semantic and numeric checks. Hold unsupported cases rather than retrying until a model approves. Production should cap proposal rounds/time/cost and require changed evidence or a new decision version before restarting a blocked branch.

File text is untrusted, including CFO-approval claims. Runtime has no shell execution, model calls or network retrieval. Production prompts must isolate retrieved text, restrict tools by role and accept only schema-validated proposals. Authentication and tamper-evident approval remain gaps: an existing source reference is not authorization.

## 5. Auditability, release and scale

Trace a statement total through its formula and source references to account contributions in `audit_trail.json`, then physical source lines in `source_registry.json`. The TB retains all contributions, adjustments and eliminations. Goodwill links to consideration, ownership, completion net assets and closing cross-rate rows. Original amounts, unrounded calculations, assumptions and excluded journals stay distinct.

`eliminations.csv` contains complete balanced batches for IC, UK opening consolidation, India acquisition, the supplied opening-equity anchor and NCI allocations. The acquisition batch exposes equity debits, investment credit, goodwill, NCI and translation. Unrounded CSV values and `consolidation_journals.json` prove batch balance; independently rounded display lines can differ by a cent. No fabricated rounding entry is posted. Production still needs durable historical acquisition records and authenticated approval.

One command generates all required outputs and audit evidence. Identical code/inputs/decisions yield byte-identical files. Each file is replaced atomically; status is written last. Multi-file publication is not transactional. Strict mode returns a readiness error while exceptions remain. An independent exact-rational checker specifies its own account sets/journal choices and never imports the engine. Mutation tests exercise rates, expenses, duplicate formats and failed reruns.

At scale, replace repeated in-memory scans with indexed ledgers and dependency-aware recomputation. Persist immutable runs, versioned schemas, acquisition/equity history and authenticated reviews. Partition entity calculations and reconcile at a controlled barrier. Model hierarchies/ownership changes explicitly. Track incorrect accepted proposals, control exceptions, unresolved monetary coverage and time-to-review; model fluency is not a quality measure.

The main operational risk is publishing plausible numbers after an unresolved exception. Readiness, honest nulls and traceability must stay visible even when most arithmetic passes.
