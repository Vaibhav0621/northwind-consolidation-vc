# Explain the assessment in simple terms

## Your 60-second introduction

"I built an offline Python consolidation pipeline for the three Northwind companies. It preserves original rows, validates adjustments, translates currencies and eliminates internal transactions. AI helped interpret problems and write code, but ordinary code performs the arithmetic. Some inputs are incomplete, so the program produces supported figures and honest nulls with reasons. Every figure has source references."

## Run it

```sh
python -m northwind
python -m unittest -v
python scripts/independent_check.py
python -m northwind --trace 1700
```

1. Open `output/run_status.json`: generated with issues is expected for this dataset.
2. Open `output/control_figures_vc.json`: the 12 requested figures/counts.
3. Open `output/issues.json`: corrections, rejected/held journals, missing FX and control disagreements.
4. Trace account 1700: show acquisition facts, the formula and closing rate rows.

## Accounting words you must understand

- **Trial balance:** list of debit/credit account balances. Equal totals do not prove the underlying entries are right.
- **Consolidation:** treat the parent and subsidiaries as one group. Remove money owed within the group and internal income/expenses.
- **Functional currency:** each company's accounting currency. **Presentation currency:** GBP for the combined report.
- **NCI:** the 20% of India owned by outsiders. Recognise their share separately from the parent's owners.
- **Goodwill:** acquisition cost above the parent's share of completion net assets. Here it is INR 147.6m, subsequently translated at closing.
- **Translation reserve:** exchange movement in equity, separate from FX gains/losses in profit.
- **Held journal:** not posted until evidence resolves the question; it is not necessarily a bad economic transaction.

## Show where the code does the work

- `northwind/inputs.py`: typed source reading, physical row IDs, rates and acquisition facts.
- `northwind/money.py`: Decimal amounts and unresolved adjustments.
- `northwind/engine.py`: named pipeline stages, journal decisions, reconciliations and statements.
- `northwind/__main__.py`: one-command run, output writing, manifest and release status.
- `review_decisions.json`: explicit mapping correction and optional reviewed journal decisions.
- `scripts/independent_check.py`: separate exact-rational calculation path.

## Prepare for changed inputs

Predict before running:

- Add GBP/SGD closing rate to a **copy**: the bank and FX profit become known. Revenue, NCI and goodwill stay the same. Translation is unchanged because bank/profit changes cancel.
- Add USD 100 staff expense and USD 100 accrual: profit falls by 100 / annual average; liabilities rise by 100 / closing. Use different rates for profit and closing balances.
- Change a single debit without its credit: the source TB fails and old statements are removed.
- Approve an unbalanced journal: the program must refuse, even if the memo claims CFO approval.

## Be honest about limitations

The program is fixed to these formats and FY2024. It has no live LLM calls or authenticated finance-approval service. Missing historical UK acquisition detail is not invented; supplied opening group equity anchors the roll-forward. Every consolidation batch balances before display rounding, including acquisition and opening-equity entries. The four held journals and two control disagreements need evidence before financial sign-off; this does not prevent an assessment submission with clearly disclosed limitations.

Read the three mistakes in the root `VALIDATION.md`, then inspect each fixing commit with `git show`. Be able to explain why the original version was wrong. AI assistance is disclosed in the reflection and session record.
