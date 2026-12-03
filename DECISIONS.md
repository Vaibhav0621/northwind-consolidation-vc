# Seven decisions

Vaibhav Chauhan | NWG-D0BC

These are the implemented prototype decisions, developed with AI assistance and supported by the recorded evidence. They do not represent approval by a real finance team.

## 1. Deterministic runtime, bounded AI review

**Options:** ask an LLM to consolidate; build a large agent runtime; use deterministic stages with an evidence-proposal boundary.

**Choice:** standard-library Python, no live model dependency. The full-product design has a coordinator, evidence agent and deterministic executor.

**Trade-off:** reproducible offline runs and narrow authority, but new ERP vocabulary needs explicit mapping/review work.

**AI suggestion and response:** the assistant proposed interpretation through AI and arithmetic through code. Accepted. Runtime does not pretend to call an LLM.

## 2. Immutable inputs and explicit mapping decisions

**Options:** hand-clean CSVs; trust every mapping; preserve originals and use a versioned override layer.

**Choice:** preserve input bytes, hashes and physical row references. Correct UK 2310 from revenue to liability 2300 using the ledger description/group COA. Keep both UK wages rows because cost centres differ.

**Trade-off:** more provenance metadata, but corrections are reversible and visible. The deferred-income semantic guard is not a comprehensive mapping ontology.

**AI suggestion and response:** the assistant identified the contradictory mapping and proposed a source-backed override. Accepted against the supplied descriptions; no external amounts were introduced.

## 3. Isolate missing measurements

**Options:** substitute average/opening SGD FX; omit the bank; null everything; propagate an unresolved adjustment.

**Choice:** D = 40000 / missing closing rate - 23010. Dependent final figures are null. Constant components are not final valuations. Revenue, NCI and goodwill remain known; D cancels from translation. Use 50-digit Decimal arithmetic and round final displays half up to two decimals.

**Trade-off:** linear symbolic bookkeeping adds complexity; other missing essential conversions block instead of supporting arbitrary nonlinear expressions.

**AI suggestion and response:** accepted the assistant's dependency model only after a changed-rate test confirmed the predicted profit/cash changes and invariant translation movement.

## 4. Reject invalid journals; hold uncertain ones

**Options:** post all balanced entries; reject everything suspicious; distinguish invalidity from missing evidence.

**Choice:** 14 posted, 2 rejected, 4 held. Reject JE-006 (unbalanced) and JE-017 (2025 date). Hold JE-009 (reversal exceeds available accrual; original missing), JE-016 (unmapped GST), JE-019 (same accounting fingerprint as JE-014), JE-020 (December depreciation already represented; increment unsupported). Keep the first valid duplicate and hold the later occurrence.

**Trade-off:** an economically valid journal may remain held. That is preferable to claiming uncertainty proves invalidity. Reviews need identity/reason/references, but this prototype authenticates neither the person nor the truth of the prose reason. Structural checks cannot be overridden.

**AI suggestion and response:** accepted these classifications as a disclosed prototype policy. A real failing mutation test exposed numeric-format-dependent duplicate detection; fix 396ec80 compares Decimal values.

## 5. Reconcile invoices before eliminating

**Options:** eliminate the smaller balance; put every difference into FX; distinguish missing invoices, payable FX and P&L translation.

**Choice:** GBP 20,066.42 original balance mismatch = GBP 8,108.54 missing invoice + GBP 11,957.88 payable remeasurement. The separate P&L elimination FX gain is GBP 1,966.21, expressed as negative signed expense. It is not another cause of the balance mismatch.

**Trade-off:** requires invoice identifiers/original currencies. Unsupported transaction directions/classifications block for review.

**AI suggestion and response:** the assistant initially gave the P&L residual the wrong sign. The balance check rejected it; dbf9acb fixes it. Exact-rational recomputation independently verifies the corrected split.

## 6. Historical group-equity anchor

**Options:** use closing/opening rates for all equity; invent unavailable historical rates or UK goodwill; roll forward supplied opening consolidated equity.

**Choice:** opening GBP group equity anchors the historical basis. India uses July-December profit and completion-date net assets. INR goodwill is retranslated at closing; NCI is proportionate. Complete balanced batches remove UK/India equity and investments and recognise goodwill/NCI. The acquisition translation leg is explicit. US retained equity and translation first share a combined bridge, then a balanced reclassification resolves them to supplied opening group equity. Owners' translation agrees to the independent net-assets roll-forward. The working TB debits 3200 for NCI profit allocation; statement retained earnings adds total group profit to that working balance.

**Trade-off:** conditional on complete opening consolidated equity and no unprovided owner transactions. No additional dividends, share movements, tax effects beyond supplied tax entries, impairment or UK goodwill assets are invented. The UK's 2016 purchase accounting is not independently reconstructed. Every current consolidation batch balances, but the original historical acquisition ledger remains unavailable. Unrounded amounts distinguish arithmetic balance from a possible one-cent display-rounding difference.

**AI suggestion and response:** the assistant considered historical-rate substitutes and rejected them as unsupported. Accepted the supplied group opening anchor and explicit completeness convention. A balanced residual alone does not establish that source data are correct.

## 7. Separate output generation from readiness

**Options:** trust a balanced TB; replace controls with subledger totals; retain booked evidence and flag contradictions.

**Choice:** retain both UK ledger balances and flag their GBP 45,000 control disagreements. Separate structural block (exit 1), strict unresolved readiness (exit 2), and computation success (exit 0). Preserve honest nulls and remove stale generated outputs after fatal reruns. Produce both control filename conventions with identical contents; `vc` follows the candidate's confirmed name.

**Trade-off:** the original bundle generates a useful but provisional result. Atomic per-file writes need transactional run publication in production.

**AI suggestion and response:** accepted the assistant's reproducibility/readiness separation, but a real test found strict status was hard-coded. Fix 69bcc6e derives it from actual outstanding issues. Independent arithmetic checks do not authenticate accounting assumptions.
