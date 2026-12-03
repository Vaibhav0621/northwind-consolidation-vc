# Reflection

Vaibhav Chauhan | NWG-D0BC

Prepared with AI assistance. These observations are grounded in the submitted implementation and its recorded validation.

## With three months instead of twelve hours

I would first build a durable historical consolidation ledger: ownership changes, opening equity, historical rates, goodwill movements and signed reviewer decisions. The prototype now records balanced acquisition and consolidation batches, but its supplied opening-equity anchor does not independently reconstruct the original UK purchase. A CFO needs that underlying history as well as a closing roll-forward.

I would add authenticated review, evidence attachments, effective dates and immutable runs. An LLM could propose mappings and investigation questions while a deterministic posting service enforces accounting rules. Proposals, human decisions and executed changes need separate records. Evaluation should measure incorrectly accepted proposals and unresolved monetary exposure, not simply how often a model answers.

## Where this prototype breaks at scale

The code assumes three known formats and one acquisition. Repeated account scans/source-reference lists become wasteful with thousands of accounts. An indexed posting store and incremental dependencies should replace the in-memory lists. Multi-level ownership, disposals and new ERP schemas require explicit models rather than more keywords.

The review boundary is incomplete: a name and a valid source reference do not authenticate an approver or prove a decision. Publication is atomic per file, not across a run. Production needs durable workflow state, transactional release, concurrency controls and separate permissions for evidence, proposals and approved postings.

## What this problem may underestimate

The hard part is authority over contradictory evidence. A TB can balance while receivable/payable controls disagree. A journal can balance and still be a duplicate, an unsupported reversal or a charge already represented in the monthly source. A plausible explanation does not establish which record is authoritative.

The product needs to preserve uncertainty without making every result useless: calculate supported figures, isolate unknowns, identify evidence that would resolve them and keep reviewers in control. Missing SGD FX prevents final bank/profit totals, while algebra and changed-input tests show other figures remain determinable. That is more useful than either guessing or treating every output as equally unknown.
