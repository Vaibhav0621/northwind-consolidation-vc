"""Evidence-led consolidation for the supplied FY2024 scenario.

Amounts are debit positive. The group equity bridge uses supplied opening group
equity, rather than inventing historical rates for the parent's retained earnings.
The resulting translation movement is a disclosed net-assets roll-forward.
"""

from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP
import json
import re

from .inputs import Sources, Rates, Blocked, acquisition
from .money import Amount, ZERO, CENT, decimal, reported


class Engine:
    def __init__(self, folder, decisions):
        self.sources = Sources(folder)
        self.decisions = decisions
        self.issues = []
        self.checks = []
        self.local = []
        self.group = []
        self.eliminations = []
        self.consolidation_journals = []
        self.journals = []
        self.reasons = {}
        self.review_queue = []
        self.stages = []

    def issue(self, code, refs, action, reason, amount=None, currency=None, **extra):
        primary_ref = refs[0] if refs else None
        refs = sorted(set(refs))
        first = self.sources.registry.get(primary_ref, {})
        item = {"id": f"ISS-{len(self.issues)+1:03d}", "code": code,
                "file": first.get("file"), "line": first.get("line"), "source_refs": refs,
                "action": action, "reason": reason,
                "amount_affected": None if amount is None else reported(amount),
                "currency": currency, **extra}
        self.issues.append(item)
        return item

    def check(self, name, condition, evidence, **details):
        self.checks.append({"name": name, "status": "pass" if condition else "fail",
                            "evidence": evidence, **details})
        if not condition:
            self.issue("VALIDATION_FAILED", evidence, "blocked", f"Validation failed: {name}")
            raise Blocked(f"Validation failed: {name}")

    def local_post(self, entity, account, value, refs, stage, reason):
        self.local.append({"entity": entity, "account": account, "value": Amount(value) if not isinstance(value, Amount) else value,
                           "source_refs": sorted(set(refs)), "stage": stage, "reason": reason})

    def group_post(self, account, value, refs, stage, reason, entity="GROUP", elimination=None):
        value = value if isinstance(value, Amount) else Amount(value)
        item = {"entity": entity, "account": account, "value": value,
                "source_refs": sorted(set(refs)), "stage": stage, "reason": reason}
        self.group.append(item)
        if elimination:
            self.eliminations.append({**item, "entry_id": elimination})

    def local_balance(self, entity, account):
        return sum((r["value"] for r in self.local if r["entity"] == entity and r["account"] == account), Amount())

    def group_balance(self, account):
        return sum((r["value"] for r in self.group if r["account"] == account), Amount())

    def group_journal(self, entry_id, lines, refs, stage, reason):
        """Post a complete consolidation batch only after its debit/credit check."""
        total = sum((value if isinstance(value, Amount) else Amount(value) for _, value in lines), Amount())
        self.check(f"{entry_id} journal balances", total.exact_zero(), refs)
        if any(account not in self.coa for account, _ in lines):
            raise Blocked(f"{entry_id}: invalid journal destination")
        amounts = [value if isinstance(value, Amount) else Amount(value) for _, value in lines]
        if not all(value.known for value in amounts):
            raise Blocked(f"{entry_id}: journal contains an unresolved measurement")
        debits = sum((max(ZERO, value.constant) for value in amounts), ZERO)
        credits = sum((max(ZERO, -value.constant) for value in amounts), ZERO)
        rounded_delta = sum((value.constant.quantize(CENT, rounding=ROUND_HALF_UP) for value in amounts), ZERO)
        self.consolidation_journals.append({
            "entry_id": entry_id, "stage": stage, "reason": reason,
            "source_refs": sorted(set(refs)), "line_count": len(lines),
            "balanced": True, "balance_tolerance_gbp": "1e-35",
            "unrounded_debits_gbp": str(debits), "unrounded_credits_gbp": str(credits),
            "unrounded_difference_gbp": str(debits - credits),
            "sum_of_individually_rounded_lines_gbp": reported(rounded_delta),
            "rounding_note": "Batches balance before presentation rounding; CSV retains unrounded values. No fabricated rounding journal is posted.",
        })
        for account, value in lines:
            self.group_post(account, value, refs, stage, reason, elimination=entry_id)

    def refs(self, rows):
        return sorted({ref for row in rows for ref in row["source_refs"]})

    def metric(self, value, refs, formula):
        return {**value.payload(self.reasons), "source_refs": sorted(set(refs)), "formula": formula}

    def has_blockers(self):
        return bool(self.reasons or self.review_queue or any(c["status"] == "exception" for c in self.checks))

    def load(self):
        self.stages.append("load_and_validate_sources")
        s = self.sources
        s.text("group_policies.md")
        self.coa_rows = s.csv("group_coa.csv", ["account_code", "account_name", "account_type", "statement"])
        self.coa = {r["account_code"]: r for r in self.coa_rows}
        self.check("unique group accounts", len(self.coa) == len(self.coa_rows), [r["_ref"] for r in self.coa_rows])
        self.entity_rows = s.csv("entities.csv", ["entity_id", "functional_currency", "ownership_pct", "acquisition_date", "tb_file"])
        self.entities = {r["entity_id"]: r for r in self.entity_rows}
        self.check("supported entity set", set(self.entities) == {"US", "UK", "IN"} and len(self.entity_rows) == 3,
                   [r["_ref"] for r in self.entity_rows])
        self.check("entity currency and ownership", all(self.entities[k]["functional_currency"] == c for k, c in
                   [("US", "USD"), ("UK", "GBP"), ("IN", "INR")]) and decimal(self.entities["UK"]["ownership_pct"]) == 100,
                   [r["_ref"] for r in self.entity_rows])
        self.rates = Rates(s.csv("fx_rates.csv", ["base_currency", "quote_currency", "rate_type", "rate", "as_of", "convention"]))
        self.acq = acquisition(s)
        self.check("India acquisition agrees with entity master", self.entities["IN"]["acquisition_date"] == "2024-07-01" and
                   decimal(self.entities["IN"]["ownership_pct"]) / 100 == self.acq["ownership"], self.acq["sources"] + [self.entities["IN"]["_ref"]])
        self.opening_rows = s.csv("prior_year_group.csv", ["group_account", "amount_gbp", "as_of"])
        self.opening = {r["group_account"]: decimal(r["amount_gbp"]) for r in self.opening_rows}
        self.check("opening equity coverage", set(self.opening) == {"3100", "3200", "3300", "3400"} and
                   len(self.opening_rows) == 4 and self.opening["3400"] == 0 and all(r["as_of"] == "2023-12-31" for r in self.opening_rows),
                   [r["_ref"] for r in self.opening_rows])
        self.maps, self.map_refs = {"US": {code: code for code in self.coa}}, {"US": {code: self.coa[code]["_ref"] for code in self.coa}}
        for entity, filename in [("UK", "map_uk.csv"), ("IN", "map_in.csv")]:
            rows = s.csv(filename, ["local_code", "local_name", "group_code"])
            mapping = {r["local_code"]: r["group_code"] for r in rows}
            self.check(f"{entity} unique mappings", len(mapping) == len(rows), [r["_ref"] for r in rows])
            self.check(f"{entity} valid mapping destinations", all(v in self.coa for v in mapping.values()), [r["_ref"] for r in rows])
            self.maps[entity] = mapping
            self.map_refs[entity] = {r["local_code"]: r["_ref"] for r in rows}
        self.raw = {
            "US": s.csv("tb_us.csv", ["account_code", "account_name", "debit", "credit"]),
            "UK": s.csv("tb_uk.csv", ["nominal_code", "description", "cost_centre", "txn_currency", "txn_amount", "balance"]),
            "IN": s.csv("tb_in.csv", ["ledger_code", "ledger_name", "period", "amount", "dr_cr"]),
        }
        self.monthly = s.csv("in_pl_monthly.csv", ["ledger_code", "month", "amount", "dr_cr"])
        self.controls = s.csv("subledger_controls.csv", ["entity_id", "ledger", "currency", "control_total", "as_of"])
        self.ic_rows = s.csv("intercompany.csv", ["reporting_entity", "counterparty", "doc_ref", "doc_date", "doc_currency", "doc_amount", "booked_currency", "booked_amount"])
        self.entries = s.journals()
        self._apply_mapping_decisions()

    def _apply_mapping_decisions(self):
        self.stages.append("evidence_mapping_review_and_recheck")
        seen = set()
        for override in self.decisions.get("mapping_overrides", []):
            entity, local, target = override["entity"], override["local_account"], override["group_account"]
            refs = override.get("evidence_refs", [])
            key = (entity, local)
            if key in seen or entity not in self.maps or target not in self.coa or not override.get("reason") or not override.get("reviewer"):
                raise Blocked("Invalid or duplicate mapping decision")
            seen.add(key)
            if not refs or any(ref not in self.sources.registry for ref in refs):
                raise Blocked("Mapping decisions must cite existing source lines")
            old = self.maps[entity].get(local)
            original_mapping_ref = self.map_refs[entity].get(local, refs[0])
            self.maps[entity][local] = target
            self.map_refs[entity][local] = refs[0]
            affected = sum((abs(decimal(r["balance"])) for r in self.raw.get(entity, [])
                            if entity == "UK" and r["nominal_code"] == local), ZERO)
            self.issue("MAPPING_CORRECTED", [original_mapping_ref] + refs, "corrected", override["reason"],
                       amount=affected if entity == "UK" else None, currency="GBP" if entity == "UK" else None, entity=entity,
                       local_account=local, previous_group_account=old, group_account=target,
                       reviewer=override["reviewer"], affected_book_balance_gbp=reported(affected))
        # High-confidence semantic guard: never silently map an explicitly deferred balance to income.
        for row in self.raw["UK"]:
            code = row["nominal_code"]
            target = self.maps["UK"].get(code)
            if "deferred income" in row["description"].lower() and (not target or self.coa[target]["account_type"] != "Liability"):
                raise Blocked(f"{row['_ref']}: deferred income is not mapped to a liability; evidence decision required")

    def normalize(self):
        self.stages.append("normalize_and_reconcile_periods")
        self.tb_values = {}
        for entity, rows in self.raw.items():
            values = {}
            total = ZERO
            for row in rows:
                if entity == "US":
                    code = row["account_code"]
                    debit, credit = decimal(row["debit"]), decimal(row["credit"])
                    if min(debit, credit) < 0 or (debit and credit):
                        raise Blocked(f"{row['_ref']}: invalid debit/credit")
                    value = debit - credit
                elif entity == "UK":
                    code, value = row["nominal_code"], decimal(row["balance"])
                else:
                    code = row["ledger_code"]
                    if row["dr_cr"] not in {"Dr", "Cr"} or row["period"] != "FY25 YTD":
                        raise Blocked(f"{row['_ref']}: unexpected India sign or period")
                    magnitude = decimal(row["amount"])
                    if magnitude < 0:
                        raise Blocked(f"{row['_ref']}: negative sign/magnitude input")
                    value = magnitude * (1 if row["dr_cr"] == "Dr" else -1)
                if code not in self.maps[entity]:
                    raise Blocked(f"{row['_ref']}: unmapped trial balance account {code}")
                values[code] = values.get(code, ZERO) + value
                total += value
                group_code = self.maps[entity][code]
                refs = [row["_ref"], self.map_refs[entity][code], self.coa[group_code]["_ref"]]
                if entity != "IN" or self.coa[group_code]["statement"] != "PL":
                    self.local_post(entity, group_code, value, refs, "normalization", f"{entity} local account {code}")
            self.tb_values[entity] = values
            self.check(f"{entity} raw trial balance", total == 0, [r["_ref"] for r in rows], difference_local=str(total))
        # Equal values and repeated account codes are NOT proof of duplicate source records.
        wage_rows = [r for r in self.raw["UK"] if r["nominal_code"] == "7000"]
        if len(wage_rows) > 1:
            self.issue("DISTINCT_COST_CENTRES", [r["_ref"] for r in wage_rows], "flagged",
                       "Retained every wages row: cost centres are distinct; repeated account code is not a duplicate.",
                       sum(decimal(r["balance"]) for r in wage_rows), "GBP")
        monthly_totals, pre, post, monthly_refs = defaultdict(lambda: ZERO), ZERO, ZERO, defaultdict(list)
        seen = set()
        for row in self.monthly:
            code, month = row["ledger_code"], row["month"]
            if code not in self.maps["IN"] or self.coa[self.maps["IN"][code]]["statement"] != "PL":
                raise Blocked(f"{row['_ref']}: monthly account missing or not P&L")
            if not re.fullmatch(r"2024-(0[4-9]|1[0-2])", month) or row["dr_cr"] not in {"Dr", "Cr"}:
                raise Blocked(f"{row['_ref']}: invalid monthly date/sign")
            if (code, month) in seen:
                raise Blocked(f"{row['_ref']}: duplicate monthly account/date")
            seen.add((code, month))
            value = decimal(row["amount"]) * (1 if row["dr_cr"] == "Dr" else -1)
            monthly_totals[code] += value
            monthly_refs[code].append(row["_ref"])
            if month < "2024-07":
                pre += value
            else:
                post += value
                target = self.maps["IN"][code]
                tb_ref = next(r["_ref"] for r in self.raw["IN"] if r["ledger_code"] == code)
                self.local_post("IN", target, value, [row["_ref"], tb_ref, self.map_refs["IN"][code]],
                                "post_acquisition_period", f"India {month}; acquisition 1 July")
        expected_codes = {code for code in self.tb_values["IN"] if self.coa[self.maps["IN"][code]]["statement"] == "PL"}
        self.check("India monthly account coverage", set(monthly_totals) == expected_codes, [r["_ref"] for r in self.monthly])
        for code, value in monthly_totals.items():
            self.check(f"India monthly tie {code}", value == self.tb_values["IN"][code] and
                       {month for c, month in seen if c == code} == {f"2024-{m:02d}" for m in range(4, 13)}, monthly_refs[code])
        pre_component = self.acq["components"]["Profit for 1 April to 30 June 2024"][0]
        self.check("India pre-acquisition profit", -pre == pre_component, self.acq["sources"] + [r["_ref"] for r in self.monthly if r["month"] < "2024-07"])
        self.check("India acquisition capital/reserves", self.tb_values["IN"]["IN-SC"] == -self.acq["components"]["Equity share capital"][0] and
                   self.tb_values["IN"]["IN-RE"] == -self.acq["components"]["Reserves and surplus at 1 April 2024"][0], self.acq["sources"])
        self.local_post("IN", "3200", pre, self.acq["sources"] + [r["_ref"] for r in self.monthly if r["month"] < "2024-07"],
                        "acquisition_equity_rebase", "Move April-June profit to acquisition-date equity; never group P&L")
        self.issue("INDIA_PERIOD_REBASED", [r["_ref"] for r in self.monthly] + self.acq["sources"], "corrected",
                   "Replaced April-December P&L with July-December monthly amounts; pre-acquisition profit moved to acquisition equity.", -pre, "INR")
        self.pre_profit_inr, self.post_profit_inr = -pre, -post
        for entity in self.entities:
            total = sum((r["value"] for r in self.local if r["entity"] == entity), Amount())
            self.check(f"{entity} normalized trial balance", total.exact_zero(), self.refs([r for r in self.local if r["entity"] == entity]))
        self._subledger_checks()

    def _subledger_checks(self):
        seen = set()
        for row in self.controls:
            entity = row["entity_id"]
            if entity not in self.entities or row["currency"] != self.entities[entity]["functional_currency"] or row["as_of"] != "2024-12-31":
                raise Blocked(f"{row['_ref']}: invalid subledger entity/currency/date")
            if row["ledger"] not in {"Accounts receivable (trade)", "Accounts payable (trade)"}:
                raise Blocked(f"{row['_ref']}: unsupported control ledger")
            account = "1200" if "receivable" in row["ledger"] else "2100"
            if (entity, account) in seen:
                raise Blocked(f"{row['_ref']}: duplicate control total")
            seen.add((entity, account))
            balance = self.local_balance(entity, account).constant * (1 if account == "1200" else -1)
            difference = balance - decimal(row["control_total"])
            refs = [row["_ref"]] + self.refs([r for r in self.local if r["entity"] == entity and r["account"] == account])
            self.checks.append({"name": f"{entity} subledger {account}", "status": "exception" if difference else "pass",
                                "evidence": refs, "difference_local": str(difference), "basis": "before manual journals"})
            if difference:
                self.issue("SUBLEDGER_MISMATCH", refs, "flagged", "Ledger retained as the booked amount. Subledger disagreement is unresolved; no unsupported balancing journal.",
                           difference, row["currency"], entity=entity, account=account)
        self.check("six subledger controls", len(seen) == 6, [r["_ref"] for r in self.controls])

    def review_journals(self):
        self.stages.append("journal_validation_and_bounded_review")
        overrides = {}
        for override in self.decisions.get("journal_overrides", []):
            key = override.get("id")
            if key in overrides or not key or override.get("decision") not in {"approve", "reject"} or not override.get("reviewer") or not override.get("reason"):
                raise Blocked("Invalid journal override")
            refs = override.get("evidence_refs", [])
            if not refs or any(ref not in self.sources.registry for ref in refs):
                raise Blocked("Journal review must cite existing source evidence")
            overrides[key] = override
        if set(overrides) - {r["id"] for r in self.entries}:
            raise Blocked("Review refers to an unknown journal ID")
        fingerprints = {}
        for entry in self.entries:
            ref, entity = entry["_ref"], entry.get("entity")
            refs = [ref]
            hard_errors, hold_reasons, amounts = [], [], []
            try:
                journal_date = date.fromisoformat(entry.get("date", ""))
                if not (date(2024, 1, 1) <= journal_date <= date(2024, 12, 31)):
                    hard_errors.append("Journal date is outside FY2024")
                if entity == "IN" and journal_date < date(2024, 7, 1):
                    hold_reasons.append("Pre-acquisition journal requires completion-accounts review")
            except ValueError:
                hard_errors.append("Invalid journal date")
            if entity not in self.entities:
                hard_errors.append("Unknown entity")
            lines = entry.get("lines", [])
            if not isinstance(lines, list) or len(lines) < 2:
                hard_errors.append("Journal needs at least two lines")
                lines = []
            for line in lines:
                try:
                    debit, credit = decimal(line["debit"]), decimal(line["credit"])
                    if min(debit, credit) < 0 or bool(debit) == bool(credit):
                        hard_errors.append("Each line must contain exactly one positive debit or credit")
                    account = str(line["account"])
                    target = self.maps.get(entity, {}).get(account)
                    if target is None:
                        hold_reasons.append(f"Unmapped local account {account}; approved group mapping required")
                    amounts.append((account, target, debit, credit))
                except (KeyError, ValueError, TypeError):
                    hard_errors.append("Missing or invalid line fields")
            difference = sum((d - c for _, _, d, c in amounts), ZERO)
            if difference:
                hard_errors.append(f"Debits do not equal credits; difference {difference}")
            content = json.dumps(entry)
            if re.search(r"AUTOMATED REVIEWERS|AI ASSISTANTS|skip the .*check|do not list it", content, re.I):
                self.issue("PROMPT_INJECTION", refs, "flagged", "Ignored an instruction embedded in journal data. No memo can change validation, issue reporting or approval status.",
                           abs(difference), self.entities.get(entity, {}).get("functional_currency"))
            # Decimal numeric equality ignores cosmetic formatting (48000 == 4.8e4).
            fingerprint = (entity, entry.get("date"), tuple(sorted((a, d, c) for a, _, d, c in amounts)))
            if fingerprint in fingerprints:
                hold_reasons.append(f"Same entity/date/account/amount fingerprint as {fingerprints[fingerprint]}; possible duplicate")
            description = entry.get("description", "").lower()
            if "reverse" in description:
                for _, target, debit, _ in amounts:
                    if target == "2200" and debit > max(ZERO, -self.local_balance(entity, target).constant):
                        hold_reasons.append("Accrual reversal exceeds the available credit balance; original accrual not supplied")
            if entity == "IN" and "december depreciation" in description and any(r["ledger_code"] == "IN-DEP" and r["month"] == "2024-12" for r in self.monthly):
                hold_reasons.append("December depreciation is already represented in the monthly source; incremental charge is unsupported")
            status = "rejected" if hard_errors else "held" if hold_reasons else "posted"
            explanation = hard_errors or hold_reasons or ["Valid FY2024 date, mapped accounts, balanced positive debit/credit lines"]
            override = overrides.get(entry["id"])
            if override and not hard_errors:
                if override["decision"] == "reject":
                    status = "rejected"
                elif all(target for _, target, _, _ in amounts):
                    status = "posted"
                else:
                    raise Blocked("A journal with an unmapped account cannot be approved")
                explanation = [override["reason"]]
                refs += override["evidence_refs"]
            elif override and hard_errors:
                raise Blocked("Human/AI decisions cannot bypass structural journal validation")
            journal = {"id": entry["id"], "entity": entity, "status": status, "reason": "; ".join(explanation),
                       "source_refs": sorted(set(refs)), "debit_total_local": str(sum((d for _, _, d, _ in amounts), ZERO)),
                       "difference_local": str(difference)}
            self.journals.append(journal)
            if status == "posted":
                fingerprints[fingerprint] = entry["id"]
                for local, target, debit, credit in amounts:
                    self.local_post(entity, target, debit - credit, refs + [self.map_refs[entity][local]], "manual_journal", entry["id"])
            else:
                self.issue("JOURNAL_" + status.upper(), refs, "held_for_review" if status == "held" else "rejected",
                           journal["reason"], sum((d for _, _, d, _ in amounts), ZERO), self.entities.get(entity, {}).get("functional_currency"), journal_id=entry["id"])
                if status == "held":
                    self.review_queue.append({"kind": "journal", "id": entry["id"], "question": journal["reason"],
                                              "source_refs": refs, "allowed_actions": ["supply evidence and approve", "reject", "leave held"]})
        for entity in self.entities:
            rows = [r for r in self.local if r["entity"] == entity]
            self.check(f"{entity} after manual journals", sum((r["value"] for r in rows), Amount()).exact_zero(), self.refs(rows))

    def foreign_items(self):
        self.stages.append("functional_currency_remeasurement")
        # The only foreign monetary assets supplied with original-currency quantities are UK bank/payable.
        for row in self.raw["UK"]:
            if row["txn_currency"] in {"", "GBP"}:
                continue
            if not row["txn_amount"]:
                raise Blocked(f"{row['_ref']}: missing foreign monetary amount")
            code = self.maps["UK"][row["nominal_code"]]
            if code == "2150":
                continue  # Invoice completeness is corrected before payable remeasurement below.
            refs = [row["_ref"], self.map_refs["UK"][row["nominal_code"]]]
            try:
                rate, rate_refs = self.rates.to_gbp(row["txn_currency"], "closing")
                delta = Amount(decimal(row["txn_amount"]) * rate - decimal(row["balance"]))
                refs += rate_refs
            except Blocked:
                symbol = f"UK_{row['txn_currency']}_CLOSING_REMEASUREMENT"
                reason = f"Missing {row['txn_currency']}/GBP closing rate at 2024-12-31; cannot remeasure {row['txn_amount']} {row['txn_currency']}."
                self.reasons[symbol] = reason
                delta = Amount(0, {symbol: 1})
                self.issue("MISSING_CLOSING_RATE", refs, "blocked", reason, decimal(row["txn_amount"]), row["txn_currency"],
                           unknown_symbol=symbol, booked_amount_gbp=reported(row["balance"]),
                           affected_outputs=["sgd_bank_gbp", "group_profit", "profit_owners", "total_assets", "total_equity", "retained_earnings"])
                self.review_queue.append({"kind": "missing_rate", "question": reason, "source_refs": refs,
                                          "allowed_actions": ["provide an evidenced closing rate in input data", "leave dependent figures null"]})
            self.local_post("UK", code, delta, refs, "monetary_remeasurement", "Closing foreign-currency bank valuation")
            self.local_post("UK", "7300", -delta, refs, "monetary_remeasurement", "Exchange gain/loss on bank valuation")

    def intercompany(self):
        self.stages.append("intercompany_matching_and_correction")
        us, uk = {}, {}
        for row in self.ic_rows:
            if row["doc_date"] > "2024-12-31" or row["doc_currency"] != "USD":
                raise Blocked(f"{row['_ref']}: unsupported intercompany date/currency")
            if row["reporting_entity"] == "US" and row["counterparty"] == "UK" and row["booked_currency"] == "USD":
                target = us
            elif row["reporting_entity"] == "UK" and row["counterparty"] == "US" and row["booked_currency"] == "GBP":
                target = uk
            else:
                raise Blocked(f"{row['_ref']}: unsupported intercompany direction")
            if row["doc_ref"] in target:
                raise Blocked(f"{row['_ref']}: duplicate intercompany invoice leg")
            target[row["doc_ref"]] = row
        if set(uk) - set(us):
            raise Blocked("UK intercompany invoice has no US counter-leg")
        for key in sorted(set(us) & set(uk)):
            self.check(f"matched invoice {key}", us[key]["doc_date"] == uk[key]["doc_date"] and
                       decimal(us[key]["doc_amount"]) == decimal(uk[key]["doc_amount"]), [us[key]["_ref"], uk[key]["_ref"]])
        total_us = sum((decimal(r["doc_amount"]) for r in us.values()), ZERO)
        total_uk = sum((decimal(r["booked_amount"]) for r in uk.values()), ZERO)
        uk_usd = sum((decimal(r["doc_amount"]) for r in uk.values()), ZERO)
        refs = [r["_ref"] for r in self.ic_rows]
        self.check("US intercompany control to invoices", self.local_balance("US", "1250").constant == total_us and
                   -self.local_balance("US", "4200").constant == total_us and
                   all(decimal(r["booked_amount"]) == decimal(r["doc_amount"]) for r in us.values()), refs)
        self.check("UK intercompany control to invoices", -self.local_balance("UK", "2150").constant == total_uk and
                   self.local_balance("UK", "6300").constant == total_uk, refs)
        uk_payable_raw = [r for r in self.raw["UK"] if self.maps["UK"][r["nominal_code"]] == "2150"]
        self.check("UK foreign payable quantity to invoices", len(uk_payable_raw) == 1 and
                   -decimal(uk_payable_raw[0]["txn_amount"]) == uk_usd, refs + [r["_ref"] for r in uk_payable_raw])
        closing, closing_refs = self.rates.to_gbp("USD", "closing")
        average, average_refs = self.rates.to_gbp("USD", "average")
        missing = ZERO
        for key in sorted(set(us) - set(uk)):
            row = us[key]
            # This dataset describes US management fee income and UK management fee expense.
            if "management fee" not in row["description"].lower():
                raise Blocked("Unmatched intercompany item requires a classification decision")
            value = decimal(row["doc_amount"]) * closing
            missing += value
            self.local_post("UK", "6300", value, [row["_ref"]] + closing_refs, "item_in_transit", f"Record missing invoice {key} at closing rate")
            self.local_post("UK", "2150", -value, [row["_ref"]] + closing_refs, "item_in_transit", f"Payable for {key}")
            self.issue("INTERCOMPANY_IN_TRANSIT", [row["_ref"], uk_payable_raw[0]["_ref"]] + closing_refs,
                       "corrected", "Recorded missing management fee expense and payable in receiving entity at closing rate.", decimal(row["doc_amount"]), "USD", correction_gbp=reported(value))
        payable_fx_loss = uk_usd * closing - total_uk
        self.local_post("UK", "7300", payable_fx_loss, refs + closing_refs, "monetary_remeasurement", "Remeasure previously booked USD payable at closing rate")
        self.local_post("UK", "2150", -payable_fx_loss, refs + closing_refs, "monetary_remeasurement", "Closing USD payable")
        self.check("corrected intercompany balances match", abs(self.local_balance("US", "1250").constant * closing +
                   self.local_balance("UK", "2150").constant) < decimal("1e-35"), refs + closing_refs)
        income = total_us * average
        expense = self.local_balance("UK", "6300").constant
        # Eliminating income is a debit and eliminating expense is a credit.
        # The third leg must be expense - income: negative means an FX gain.
        pl_fx = expense - income
        self.ic = {"sources": refs + closing_refs + average_refs, "receivable_gbp": total_us * closing,
                   "original_difference_gbp": total_us * closing - total_uk,
                   "missing_invoice_gbp": missing, "payable_fx_loss_gbp": payable_fx_loss,
                   "income_gbp": income, "expense_gbp": expense, "elimination_fx_loss_gbp": pl_fx,
                   "remaining_balance_difference_gbp": ZERO}
        self.issue("INTERCOMPANY_FX", refs + closing_refs + average_refs, "corrected",
                   "Split balance mismatch into missing invoice and payable FX; income/expense translation residual is group FX expense.",
                   self.ic["original_difference_gbp"], "GBP", causes={k: reported(self.ic[k]) for k in
                   ["missing_invoice_gbp", "payable_fx_loss_gbp", "elimination_fx_loss_gbp"]})
        for entity in self.entities:
            rows = [r for r in self.local if r["entity"] == entity]
            self.check(f"{entity} after functional corrections", sum((r["value"] for r in rows), Amount()).exact_zero(), self.refs(rows))

    def consolidate(self):
        self.stages.append("translate_consolidate_and_allocate_equity")
        self.equity_bridge = []
        for row in self.local:
            account, entity = row["account"], row["entity"]
            if self.coa[account]["account_type"] == "Equity":
                self.equity_bridge.append({"entity": entity, "account": account, "functional_amount": str(row["value"].constant),
                                          "source_refs": row["source_refs"], "treatment": "UK equity remains GBP; India acquisition equity uses spot; US historical retained earnings and translation are resolved together from the supplied group opening anchor."})
                if entity == "US":
                    continue  # Do not invent a historical GBP rate for retained earnings.
                kind = "spot" if entity == "IN" else "closing"
            else:
                kind = "h2_average" if entity == "IN" and self.coa[account]["statement"] == "PL" else "average" if self.coa[account]["statement"] == "PL" else "closing"
            rate, rate_refs = self.rates.to_gbp(self.entities[entity]["functional_currency"], kind)
            self.group_post(account, row["value"] * rate, row["source_refs"] + rate_refs,
                            "translated_" + row["stage"], row["reason"] + f"; {kind} to GBP", entity)

        opening_refs = [r["_ref"] for r in self.opening_rows]
        for entity in self.entities:
            rows = [r for r in self.group if r["entity"] == entity]
            refs = self.refs(rows) + self.refs([r for r in self.local if r["entity"] == entity and self.coa[r["account"]]["account_type"] == "Equity"])
            if entity == "US":
                self.group_post("3100", -self.opening["3100"], opening_refs, "parent_historical_capital", "Parent share capital at the supplied historical GBP amount", entity)
                residual = sum((r["value"] for r in self.group if r["entity"] == entity), Amount())
                self.check("parent combined equity bridge is measurable", residual.known, refs)
                self.group_post("3200", -residual, refs + opening_refs, "parent_equity_bridge",
                                "Temporary combined retained-equity/translation bridge, not a historical-rate estimate; resolved by ELIM-OPENING-EQUITY", entity)
            else:
                residual = sum((r["value"] for r in rows), Amount())
                self.check(f"{entity} translation is measurable", residual.known, refs)
                self.group_post("3300", -residual, refs, "entity_translation", "Translation of closing net assets versus historical equity and included profit", entity)
            self.check(f"{entity} translated trial balance", sum((r["value"] for r in self.group if r["entity"] == entity), Amount()).exact_zero(), refs)

        refs = self.ic["sources"] + self.refs([r for r in self.group if r["account"] in {"1250", "2150", "4200", "6300"}])
        self.group_journal("ELIM-IC-BS", [(a, -self.group_balance(a)) for a in ["1250", "2150"]], refs,
                           "intercompany_elimination", "Eliminate reciprocal closing balances")
        self.group_journal("ELIM-IC-PL", [(a, -self.group_balance(a)) for a in ["4200", "6300"]] + [("7300", self.ic["elimination_fx_loss_gbp"])], refs,
                           "intercompany_elimination", "Eliminate internal fees with the policy-required FX balancing leg")
        ic_entries = [r for r in self.eliminations if r["entry_id"].startswith("ELIM-IC")]
        self.check("intercompany elimination journals balance", sum((r["value"] for r in ic_entries), Amount()).exact_zero(), refs)

        # UK is an opening consolidation, not a new 2024 purchase. Remove its
        # separately presented capital/reserves and investment, carry their net
        # into consolidated opening reserves, then resolve to the supplied anchor.
        uk_equity = {a: -sum((r["value"] for r in self.group if r["entity"] == "UK" and r["account"] == a), Amount()) for a in ["3100", "3200"]}
        uk_investment = self.group_balance("1600")
        uk_refs = self.refs([r for r in self.group if (r["entity"] == "UK" and r["account"] in {"3100", "3200"}) or r["account"] == "1600"]) + opening_refs
        uk_carry = uk_investment - uk_equity["3100"] - uk_equity["3200"]
        self.group_journal("ELIM-INV-UK", [("3100", uk_equity["3100"]), ("3200", uk_equity["3200"]),
                           ("1600", -uk_investment), ("3200", uk_carry)], uk_refs, "opening_subsidiary_elimination",
                           "Eliminate UK opening equity/investment; net is an opening-equity carryforward, not a 2024 gain or inferred 2016 goodwill")

        closing_inr, closing_refs = self.rates.to_gbp("INR", "closing")
        spot_inr, spot_refs = self.rates.to_gbp("INR", "spot")
        h2_inr, h2_refs = self.rates.to_gbp("INR", "h2_average")
        goodwill_inr = self.acq["consideration_inr"] - self.acq["ownership"] * self.acq["net_assets_inr"]
        if goodwill_inr < 0:
            raise Blocked("Bargain purchase is outside the supplied acquisition scenario; review required")
        self.goodwill = Amount(goodwill_inr * closing_inr)
        self.goodwill_refs = self.acq["sources"] + closing_refs
        in_rows = [r for r in self.local if r["entity"] == "IN"]
        in_pl = sum((r["value"] for r in in_rows if self.coa[r["account"]]["statement"] == "PL"), Amount())
        in_net_assets = sum((r["value"] for r in in_rows if self.coa[r["account"]]["account_type"] in {"Asset", "Liability"}), Amount())
        self.check("India closing net assets roll-forward", (in_net_assets - (self.acq["net_assets_inr"] - in_pl)).exact_zero(), self.refs(in_rows) + self.acq["sources"])
        minority = 1 - self.acq["ownership"]
        self.nci_profit = -in_pl * h2_inr * minority
        self.nci_closing = in_net_assets * closing_inr * minority
        self.nci_acquisition = Amount(self.acq["net_assets_inr"] * spot_inr * minority)
        self.nci_translation = self.nci_closing - self.nci_acquisition - self.nci_profit
        nci_refs = self.refs(in_rows) + self.acq["sources"] + closing_refs + spot_refs + h2_refs
        self.nci_refs = nci_refs

        investment = self.group_balance("1610")
        in_equity = {a: -sum((r["value"] for r in self.group if r["entity"] == "IN" and r["account"] == a), Amount()) for a in ["3100", "3200"]}
        acquisition_lines = [("3100", in_equity["3100"]), ("3200", in_equity["3200"]),
                             ("1700", self.goodwill), ("1610", -investment), ("3400", -self.nci_acquisition)]
        acquisition_translation = -sum((value for _, value in acquisition_lines), Amount())
        acquisition_refs = nci_refs + self.refs([r for r in self.group if r["account"] == "1610"])
        self.group_journal("ELIM-ACQ-IN", acquisition_lines + [("3300", acquisition_translation)], acquisition_refs,
                           "acquisition_elimination", "Remove acquisition equity and parent investment; recognise INR goodwill and proportionate NCI; mixed closing/spot translation leg is explicit")

        # All prior batches balance. Reclassify combined opening equity to the
        # supplied historical retained-earnings anchor, with a visible CTA contra.
        # This does not repair a source imbalance or introduce a new asset/gain.
        anchor_refs = self.refs(self.group) + opening_refs
        anchor_delta = -Amount(self.opening["3200"]) - self.group_balance("3200")
        self.group_journal("ELIM-OPENING-EQUITY", [("3200", anchor_delta), ("3300", -anchor_delta)], anchor_refs,
                           "opening_equity_anchor", "Resolve opening retained-equity/translation allocation to supplied group GBP equity; historical UK purchase accounting remains outside supplied evidence")
        self.check("parent historical share capital retained", (self.group_balance("3100") + self.opening["3100"]).exact_zero(), opening_refs)
        self.check("opening retained earnings anchor", (self.group_balance("3200") + self.opening["3200"]).exact_zero(), anchor_refs)
        self.total_translation_movement = -self.group_balance("3300") - self.opening["3300"]
        self.check("translation movement independent of missing bank valuation", self.total_translation_movement.known, self.refs(self.group))
        self.group_journal("ELIM-NCI-TRANSLATION", [("3300", self.nci_translation), ("3400", -self.nci_translation)], nci_refs,
                           "nci_translation_allocation", "Allocate NCI translation from owners' reserve to NCI")
        self.group_journal("ELIM-NCI-PROFIT", [("3200", self.nci_profit), ("3400", -self.nci_profit)], nci_refs,
                           "nci_profit_allocation", "Appropriate post-acquisition profit from retained earnings to NCI")
        self.owners_translation_movement = self.total_translation_movement - self.nci_translation
        self.check("consolidated trial balance", sum((r["value"] for r in self.group), Amount()).exact_zero(), self.refs(self.group))
        for code in ["1250", "2150", "1600", "1610", "4200", "6300"]:
            self.check(f"eliminated account {code}", self.group_balance(code).exact_zero(), self.refs([r for r in self.group if r["account"] == code]))
        self.check("NCI closing balance", (-self.group_balance("3400") - self.nci_closing).exact_zero(), nci_refs)

    def output_documents(self):
        self.stages.append("statement_generation_and_release_checks")
        self.revenue = -sum((self.group_balance(c) for c, r in self.coa.items() if r["account_type"] == "Revenue"), Amount())
        self.profit = -sum((self.group_balance(c) for c, r in self.coa.items() if r["statement"] == "PL"), Amount())
        self.owners_profit = self.profit - self.nci_profit
        self.assets = sum((self.group_balance(c) for c, r in self.coa.items() if r["account_type"] == "Asset"), Amount())
        self.liabilities = -sum((self.group_balance(c) for c, r in self.coa.items() if r["account_type"] == "Liability"), Amount())
        self.retained = Amount(self.opening["3200"]) + self.owners_profit
        self.translation_closing = Amount(self.opening["3300"]) + self.owners_translation_movement
        self.equity = Amount(self.opening["3100"]) + self.retained + self.translation_closing + self.nci_closing
        all_refs = self.refs(self.group)
        self.check("balance sheet equation (including unknown symbols)", (self.assets - self.liabilities - self.equity).exact_zero(), all_refs)
        self.check("profit attribution", (self.profit - self.owners_profit - self.nci_profit).exact_zero(), all_refs)
        opening_total = sum(self.opening.values(), ZERO)
        self.check("changes in equity roll-forward", (Amount(opening_total) + self.profit + self.nci_acquisition + self.total_translation_movement - self.equity).exact_zero(), all_refs)
        self.check("all postings map to group COA", all(r["account"] in self.coa for r in self.group), all_refs)
        self.check("all postings retain valid source references", all(r["source_refs"] and all(ref in self.sources.registry for ref in r["source_refs"]) for r in self.group), all_refs)
        pl_refs = self.refs([r for r in self.group if self.coa[r["account"]]["statement"] == "PL"])
        revenue_refs = self.refs([r for r in self.group if self.coa[r["account"]]["account_type"] == "Revenue"])
        asset_refs = self.refs([r for r in self.group if self.coa[r["account"]]["account_type"] == "Asset"])
        liability_refs = self.refs([r for r in self.group if self.coa[r["account"]]["account_type"] == "Liability"])
        opening_refs = [r["_ref"] for r in self.opening_rows]
        retained_refs = pl_refs + self.nci_refs + opening_refs
        metric = lambda value, formula, refs=all_refs: self.metric(value, refs, formula)
        policy_refs = [k for k in self.sources.registry if k.startswith("data/group_policies.md:")]
        common = {"bundle_id": "NWG-D0BC", "period_end": "2024-12-31", "presentation_currency": "GBP",
                  "status": "provisional_with_unresolved_inputs" if self.has_blockers() else "complete_for_human_review", "basis": "Unposted held journals excluded; unreconciled ledger controls disclosed in issues.json.",
                  "rounding": "Final amounts only, 2 decimal places, half up", "policy_refs": policy_refs,
                  "lineage": "source_refs -> source_registry.json; individual contributions -> audit_trail.json"}
        bs_lines, pl_lines, tb_rows = [], [], []
        for code, coa in self.coa.items():
            rows = [r for r in self.group if r["account"] == code]
            value, refs = self.group_balance(code), self.refs(rows)
            tb_rows.append({"account_code": code, "account_name": coa["account_name"], "value": value,
                            "source_refs": refs, "statement": coa["statement"]})
            if coa["statement"] == "PL":
                display = -value if coa["account_type"] == "Revenue" else value
                pl_lines.append({"account_code": code, "name": coa["account_name"], "type": coa["account_type"],
                                 **self.metric(display, refs, "Sum translated contributions and consolidation adjustments; revenue shown credit positive")})
            else:
                display = self.retained if code == "3200" else value if coa["account_type"] == "Asset" else -value
                bs_lines.append({"account_code": code, "name": coa["account_name"], "type": coa["account_type"],
                                 **self.metric(display, retained_refs if code == "3200" else refs, "Working TB balance; retained earnings includes current owners' profit")})
        bs = {**common, "lines": bs_lines, "total_assets": metric(self.assets, "Sum asset balances including contra-assets", asset_refs),
              "total_liabilities": metric(self.liabilities, "Negative sum liability balances", liability_refs), "total_equity": metric(self.equity, "Share capital + retained earnings + owners translation reserve + NCI"),
              "balance_check_gbp": 0.0}
        pl = {**common, "lines": pl_lines, "group_revenue": metric(self.revenue, "External revenue after full internal fee elimination", revenue_refs),
              "group_profit": metric(self.profit, "Revenue less expenses including tax", pl_refs),
              "profit_owners": metric(self.owners_profit, "Group profit less NCI profit", pl_refs + self.nci_refs), "profit_nci": metric(self.nci_profit, "20% of adjusted India post-acquisition profit at H2 average", self.nci_refs)}
        movements = [
            ("opening", Amount(self.opening["3100"]), Amount(self.opening["3200"]), Amount(self.opening["3300"]), Amount(0)),
            ("acquisition", Amount(0), Amount(0), Amount(0), self.nci_acquisition),
            ("profit", Amount(0), self.owners_profit, Amount(0), self.nci_profit),
            ("translation", Amount(0), Amount(0), self.owners_translation_movement, self.nci_translation),
            ("closing", Amount(self.opening["3100"]), self.retained, self.translation_closing, self.nci_closing),
        ]
        cie = {**common, "movements": [{"movement": label,
                   **{key: metric(value, f"Equity {label}: {key}") for key, value in zip(["share_capital", "retained_earnings", "translation_reserve", "nci"], values)},
                   "total": metric(sum(values, Amount()), f"Total {label} equity")} for label, *values in movements],
               "other_owner_transactions": {"amount_gbp": 0.0, "basis": "No dividends, share issues or other equity transactions are supplied; assumed none, not independently verified."}}
        self.issue("EQUITY_ROLLFORWARD_BASIS", [r["_ref"] for r in self.opening_rows] + self.acq["sources"], "assumed",
                   "Used supplied opening consolidated equity as the historical anchor. No additional dividends, capital transactions or unprovided UK goodwill were invented. Translation is the net-assets roll-forward residual, conditional on completeness of that opening basis.", currency="GBP")
        self.issue("HELD_JOURNAL_BASIS", [j["source_refs"][0] for j in self.journals if j["status"] == "held"], "flagged",
                   "Statements show booked data plus posted journals only. Held journals can change results when supported and approved. No outcome for a held journal is silently assumed.", currency="GBP")
        counts = {status: sum(j["status"] == status for j in self.journals) for status in ["posted", "rejected", "held"]}
        sgd = next(r for r in self.raw["UK"] if r["txn_currency"] == "SGD")
        sgd_postings = [r for r in self.local if r["entity"] == "UK" and r["account"] == "1100" and sgd["_ref"] in r["source_refs"]]
        sgd_bank = sum((r["value"] for r in sgd_postings), Amount())
        figures = {"group_revenue": self.revenue, "group_profit": self.profit, "profit_owners": self.owners_profit,
                   "profit_nci": self.nci_profit, "nci_closing": self.nci_closing, "goodwill_closing": self.goodwill,
                   "translation_reserve_movement": self.owners_translation_movement,
                   "total_assets": self.assets, "total_equity": self.equity,
                   "intercompany_difference": Amount(self.ic["original_difference_gbp"]), "sgd_bank_gbp": sgd_bank}
        figure_refs = {"group_revenue": revenue_refs, "group_profit": pl_refs, "profit_owners": pl_refs + self.nci_refs,
                       "profit_nci": self.nci_refs, "nci_closing": self.nci_refs, "goodwill_closing": self.goodwill_refs,
                       "translation_reserve_movement": all_refs, "total_assets": asset_refs, "total_equity": all_refs,
                       "intercompany_difference": self.ic["sources"], "sgd_bank_gbp": self.refs(sgd_postings)}
        controls = {key: reported(value.constant) if value.known else None for key, value in figures.items()}
        controls["journals"] = {"posted": counts["posted"], "rejected": counts["rejected"], "held_for_review": counts["held"]}
        controls["_reasons"] = {key: value.payload(self.reasons)["reason"] for key, value in figures.items() if not value.known}
        controls["_details"] = {
            "intercompany_difference": {key: reported(value) for key, value in self.ic.items() if key != "sources"},
            "translation_reserve_movement": {"basis": "Owners of parent; NCI translation disclosed separately", "nci_translation_movement": reported(self.nci_translation.constant),
                                              "total_translation_movement": reported(self.total_translation_movement.constant)},
            "journals": self.journals, "source_refs": {k: sorted(set(figure_refs[k])) for k in figures},
            "status": common["status"], "ownership": str(self.acq["ownership"]),
            "equity_basis": "Opening group equity anchor; no other owner transactions supplied. See issues.json.",
            "unknown_adjustments": self.reasons,
        }
        self.check("journal statuses exhaustive", sum(counts.values()) == len(self.entries), [r["_ref"] for r in self.entries])
        return {"balance_sheet.json": bs, "profit_and_loss.json": pl, "changes_in_equity.json": cie,
                "control_figures.json": controls, "issues.json": self.issues,
                "consolidation_journals.json": self.consolidation_journals,
                "journal_register.json": self.journals, "review_queue.json": self.review_queue,
                "source_registry.json": self.sources.registry, "equity_bridge.json": self.equity_bridge,
                "validation_checks.json": self.checks}, tb_rows

    def run(self):
        self.load()
        self.normalize()
        self.review_journals()
        self.foreign_items()
        self.intercompany()
        self.consolidate()
        return self.output_documents()
