"""Independent, exact-rational recomputation for this bundle's default decisions.

Does not import northwind, its arithmetic type, mappings, rate resolver, or ledgers.
This is deliberately a second calculation path, not another assertion of TB balance.
"""

import argparse
import csv
from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction as F
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def number(value):
    with localcontext() as context:
        context.prec = 60
        return float((Decimal(value.numerator) / Decimal(value.denominator)).quantize(Decimal(".01"), rounding=ROUND_HALF_UP))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data")
    parser.add_argument("--output", type=Path, default=ROOT / "output")
    parser.add_argument("--report", type=Path, default=ROOT / "verification" / "independent_results.json")
    args = parser.parse_args()

    def rows(name):
        with (args.input / name).open(newline="", encoding="utf-8-sig") as stream:
            return list(csv.DictReader(stream))

    rates = {(r["base_currency"], r["quote_currency"], r["rate_type"]): F(r["rate"]) for r in rows("fx_rates.csv")}
    usd_close = rates["GBP", "USD", "closing"]
    usd_avg = rates["GBP", "USD", "average"]
    inr_close = usd_close * rates["USD", "INR", "closing"]
    inr_spot = rates["GBP", "USD", "spot"] * rates["USD", "INR", "spot"]
    inr_h2 = rates["GBP", "USD", "h2_average"] * rates["USD", "INR", "h2_average"]
    us = {r["account_code"]: F(r["debit"]) - F(r["credit"]) for r in rows("tb_us.csv")}
    uk = rows("tb_uk.csv")
    ind = {r["ledger_code"]: F(r["amount"]) * (1 if r["dr_cr"] == "Dr" else -1) for r in rows("tb_in.csv")}
    monthly = rows("in_pl_monthly.csv")
    batch = json.loads((args.input / "adjustments.json").read_text(encoding="utf-8"))["entries"]
    # This explicit adjudication is intentionally independent of the engine's classifier.
    posted = {"JE-001", "JE-002", "JE-003", "JE-004", "JE-005", "JE-007", "JE-008", "JE-010", "JE-011",
              "JE-012", "JE-013", "JE-014", "JE-015", "JE-018"}
    us_pl_codes = {"4100", "4200", "5100", "6100", "6200", "6400", "6500", "7100", "8100"}
    uk_pl_codes = {"4000", "5000", "7000", "7100", "8000", "8210", "7500", "9500"}
    in_pl_codes = {"IN-REV", "IN-COGS", "IN-EMP", "IN-RENT", "IN-DEP", "IN-OTH", "IN-FIN", "IN-TXE"}
    us_asset_codes = {"1100", "1200", "1250", "1300", "1400", "1500", "1510", "1600", "1610"}
    uk_asset_codes = {"1200", "1210", "1100", "1001", "1103", "0030", "0031"}
    in_asset_codes = {"IN-BNK-01", "IN-AR", "IN-INV", "IN-PPE", "IN-ACD", "IN-PRE"}
    us_liability_codes = {"2100", "2200", "2300", "2400", "2500"}
    uk_liability_codes = {"2100", "2150", "2109", "2310", "2202"}
    in_liability_codes = {"IN-AP", "IN-ACR", "IN-TAX", "IN-TL"}
    adjustments = {"US": {}, "UK": {}, "IN": {}}
    for entry in batch:
        if entry["id"] not in posted:
            continue
        for line in entry["lines"]:
            target = adjustments[entry["entity"]]
            target[line["account"]] = target.get(line["account"], F(0)) + F(line["debit"]) - F(line["credit"])

    def adjustment(entity, codes):
        return sum((v for c, v in adjustments[entity].items() if c in codes), F(0))

    us_profit = -sum(v for c, v in us.items() if c in us_pl_codes) - adjustment("US", us_pl_codes)
    uk_profit = -sum(F(r["balance"]) for r in uk if r["nominal_code"] in uk_pl_codes) - adjustment("UK", uk_pl_codes)
    in_profit = -sum(F(r["amount"]) * (1 if r["dr_cr"] == "Dr" else -1) for r in monthly if r["month"] >= "2024-07") - adjustment("IN", in_pl_codes)
    pre_profit = -sum(F(r["amount"]) * (1 if r["dr_cr"] == "Dr" else -1) for r in monthly if r["month"] < "2024-07")
    invoices = rows("intercompany.csv")
    us_invoices = {r["doc_ref"]: r for r in invoices if r["reporting_entity"] == "US"}
    uk_invoices = {r["doc_ref"]: r for r in invoices if r["reporting_entity"] == "UK"}
    total_us = sum(F(r["doc_amount"]) for r in us_invoices.values())
    total_uk_usd = sum(F(r["doc_amount"]) for r in uk_invoices.values())
    total_uk_gbp = sum(F(r["booked_amount"]) for r in uk_invoices.values())
    in_transit = sum(F(r["doc_amount"]) for key, r in us_invoices.items() if key not in uk_invoices) / usd_close
    payable_fx = total_uk_usd / usd_close - total_uk_gbp
    ic_fx_signed_loss = total_uk_gbp + in_transit - total_us / usd_avg
    # Full P&L elimination is zero-sum after its FX third leg.
    group_profit_constant = us_profit / usd_avg + uk_profit - in_transit - payable_fx + in_profit / inr_h2
    # Source acquisition facts checked independently of the engine's note parser.
    note = (args.input / "acquisition_note.md").read_text()
    assert "690,000,000" in note and "678,000,000" in note and "80%" in note
    acquisition_na, consideration, minority = F(678000000), F(690000000), F(1, 5)
    goodwill = (consideration - (1 - minority) * acquisition_na) / inr_close
    india_net_assets = sum(v for c, v in ind.items() if c in in_asset_codes | in_liability_codes) + adjustment("IN", in_asset_codes | in_liability_codes)
    nci_close = minority * india_net_assets / inr_close
    nci_profit = minority * in_profit / inr_h2
    nci_acquisition = minority * acquisition_na / inr_spot
    nci_fx = nci_close - nci_acquisition - nci_profit
    assets_constant = ((sum(v for c, v in us.items() if c in us_asset_codes) + adjustment("US", us_asset_codes)
                        - us["1250"] - us["1600"] - us["1610"]) / usd_close
                       + sum(F(r["balance"]) for r in uk if r["nominal_code"] in uk_asset_codes) + adjustment("UK", uk_asset_codes)
                       + (sum(v for c, v in ind.items() if c in in_asset_codes) + adjustment("IN", in_asset_codes)) / inr_close + goodwill)
    liabilities = ((-sum(v for c, v in us.items() if c in us_liability_codes) - adjustment("US", us_liability_codes)) / usd_close
                   - sum(F(r["balance"]) for r in uk if r["nominal_code"] in uk_liability_codes and r["nominal_code"] != "2150")
                   - adjustment("UK", uk_liability_codes)
                   + (-sum(v for c, v in ind.items() if c in in_liability_codes) - adjustment("IN", in_liability_codes)) / inr_close)
    opening = sum(F(r["amount_gbp"]) for r in rows("prior_year_group.csv"))
    total_fx = assets_constant - liabilities - opening - group_profit_constant - nci_acquisition
    revenue = (-us["4100"] / usd_avg - sum(F(r["balance"]) for r in uk if r["nominal_code"] == "4000")
               + sum(F(r["amount"]) for r in monthly if r["ledger_code"] == "IN-REV" and r["month"] >= "2024-07") / inr_h2)
    controls = json.loads((args.output / "control_figures_vc.json").read_text())
    pl = json.loads((args.output / "profit_and_loss.json").read_text())
    bs = json.loads((args.output / "balance_sheet.json").read_text())
    computed = {"group_revenue": revenue, "profit_nci": nci_profit, "nci_closing": nci_close,
                "goodwill_closing": goodwill, "translation_reserve_movement": total_fx - nci_fx,
                "intercompany_difference": total_us / usd_close - total_uk_gbp}
    checks = [{"name": key, "independent_gbp": number(value), "engine_gbp": controls[key], "pass": number(value) == controls[key]}
              for key, value in computed.items()]
    for key, value, actual in [
        ("profit_constant_only", group_profit_constant, pl["group_profit"]["constant_component_gbp"]),
        ("assets_constant_only", assets_constant, bs["total_assets"]["constant_component_gbp"]),
        ("equity_constant_only", assets_constant - liabilities, bs["total_equity"]["constant_component_gbp"]),
        ("total_liabilities", liabilities, bs["total_liabilities"]["amount_gbp"]),
        ("ic_missing_invoice", in_transit, controls["_details"]["intercompany_difference"]["missing_invoice_gbp"]),
        ("ic_payable_fx_loss", payable_fx, controls["_details"]["intercompany_difference"]["payable_fx_loss_gbp"]),
        ("ic_elimination_fx_signed_loss", ic_fx_signed_loss, controls["_details"]["intercompany_difference"]["elimination_fx_loss_gbp"]),
    ]:
        checks.append({"name": key, "independent_gbp": number(value), "engine_gbp": actual, "pass": number(value) == actual})
    checks.append({"name": "India pre-acquisition profit", "independent_inr": number(pre_profit), "pass": pre_profit == F(18000000)})
    checks.append({"name": "India adjusted post-acquisition profit", "independent_inr": number(in_profit), "pass": in_profit == F(35050000)})
    checks.append({"name": "unavailable final figures stay null", "pass": all(controls[k] is None for k in ["group_profit", "profit_owners", "total_assets", "total_equity", "sgd_bank_gbp"])})
    checks.append({"name": "journal counts", "pass": controls["journals"] == {"posted": 14, "rejected": 2, "held_for_review": 4}})
    with (args.output / "eliminations.csv").open(newline="", encoding="utf-8") as stream:
        eliminations = list(csv.DictReader(stream))
    for entry_id in sorted({row["entry_id"] for row in eliminations}):
        lines = [row for row in eliminations if row["entry_id"] == entry_id]
        difference = sum((F(row["unrounded_balance_gbp"]) for row in lines), F(0))
        checks.append({"name": f"exported batch {entry_id}", "unrounded_difference_gbp": str(difference),
                       "tolerance_gbp": "1e-35", "pass": abs(difference) <= F("1e-35")})
    report = {"method": "Exact Fraction recomputation, explicit independent account sets and adjudicated journal IDs; no northwind imports",
              "scope": "Original NWG-D0BC inputs and default review decisions. Constants of unresolved expressions are not final valuations.",
              "checks": checks, "all_passed": all(c["pass"] for c in checks)}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    for check in checks:
        print(f"{'PASS' if check['pass'] else 'FAIL'}: {check['name']}")
    if not report["all_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
