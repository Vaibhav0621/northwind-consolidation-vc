"""Typed source readers. File/physical-line identifiers survive every stage."""

import csv
import hashlib
import json
import re
from collections import deque
from pathlib import Path

from .money import decimal


class Blocked(ValueError):
    pass


class Sources:
    def __init__(self, folder):
        self.folder = Path(folder).resolve()
        self.registry = {}
        self.manifest = {}

    def ref(self, name, line):
        return f"data/{name}:{line}"

    def text(self, name):
        path = self.folder / name
        raw = path.read_bytes()
        self.manifest[f"data/{name}"] = hashlib.sha256(raw).hexdigest()
        text = raw.decode("utf-8-sig")
        for line, value in enumerate(text.splitlines(), 1):
            self.registry[self.ref(name, line)] = {"file": f"data/{name}", "line": line, "raw": value}
        return text

    def csv(self, name, required):
        text = self.text(name)
        # newline='' prevents newline conversion; reader.line_num preserves physical lines.
        import io
        reader = csv.DictReader(io.StringIO(text, newline=""))
        if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise Blocked(f"{name}: missing or duplicate CSV headers")
        if set(required) - set(reader.fieldnames):
            raise Blocked(f"{name}: missing columns {sorted(set(required) - set(reader.fieldnames))}")
        result = []
        for row in reader:
            if None in row or any(v is None for v in row.values()):
                raise Blocked(f"{name}:{reader.line_num}: malformed CSV row")
            row["_ref"] = self.ref(name, reader.line_num)
            result.append(row)
        if not result:
            raise Blocked(f"{name}: empty input")
        return result

    def journals(self):
        text = self.text("adjustments.json")
        data = json.loads(text)
        if data.get("period") != "FY2024" or not isinstance(data.get("entries"), list):
            raise Blocked("adjustments.json: unsupported period or missing entries")
        ids = set()
        for entry in data["entries"]:
            entry_id = entry.get("id")
            if not entry_id or entry_id in ids:
                raise Blocked("adjustments.json: missing or duplicate journal ID")
            ids.add(entry_id)
            match = re.search(r'"id"\s*:\s*' + re.escape(json.dumps(entry_id)), text)
            entry["_ref"] = self.ref("adjustments.json", text[:match.start()].count("\n") + 1)
        return data["entries"]


class Rates:
    def __init__(self, rows):
        self.rows = rows
        self.graphs = {}
        seen = set()
        expected_dates = {"opening": "2023-12-31", "closing": "2024-12-31", "spot": "2024-07-01",
                          "average": "FY2024", "h2_average": "2024-07-01 to 2024-12-31"}
        for row in rows:
            base, quote, kind = row["base_currency"], row["quote_currency"], row["rate_type"]
            if kind not in expected_dates or row["as_of"] != expected_dates[kind]:
                raise Blocked(f"{row['_ref']}: rate type/date mismatch")
            key = (base, quote, kind)
            if key in seen:
                raise Blocked(f"{row['_ref']}: duplicate rate")
            seen.add(key)
            value = decimal(row["rate"])
            if value <= 0 or row["convention"] != f"{quote} per 1 {base}":
                raise Blocked(f"{row['_ref']}: invalid rate or quote convention")
            graph = self.graphs.setdefault(kind, {})
            graph.setdefault(base, []).append((quote, value, row["_ref"]))
            graph.setdefault(quote, []).append((base, 1 / value, row["_ref"]))

    def to_gbp(self, currency, kind):
        if currency == "GBP":
            return decimal(1), []
        queue = deque([(currency, decimal(1), [])])
        visited = set()
        while queue:
            node, product, refs = queue.popleft()
            if node == "GBP":
                return product, refs
            if node in visited:
                continue
            visited.add(node)
            for neighbor, rate, ref in self.graphs.get(kind, {}).get(node, []):
                queue.append((neighbor, product * rate, refs + [ref]))
        raise Blocked(f"Missing {kind} conversion path from {currency} to GBP")


def acquisition(sources):
    text = sources.text("acquisition_note.md")

    def extract(pattern):
        match = re.search(pattern, text)
        if not match:
            raise Blocked(f"acquisition_note.md: required acquisition fact missing ({pattern})")
        ref = sources.ref("acquisition_note.md", text[:match.start()].count("\n") + 1)
        return match.group(1), ref

    consideration, c_ref = extract(r"Consideration:\*\* INR ([\d,]+)")
    ownership, o_ref = extract(r"Interest acquired:\*\* ([\d.]+)%")
    net_assets, n_ref = extract(r"\*\*Net assets at completion\*\*\s*\|\s*\*\*([\d,]+)\*\*")
    completion, d_ref = extract(r"Completion date:\*\* ([^\r\n]+)")
    if completion.strip() != "1 July 2024":
        raise Blocked("Acquisition date differs from the supported FY2024 scenario")
    amounts = {}
    for label in ("Equity share capital", "Reserves and surplus at 1 April 2024", "Profit for 1 April to 30 June 2024"):
        number, ref = extract(re.escape(label) + r"\s*\|\s*([\d,]+)")
        amounts[label] = (decimal(number.replace(",", "")), ref)
    total = decimal(net_assets.replace(",", ""))
    if sum(x[0] for x in amounts.values()) != total:
        raise Blocked("Acquisition net assets do not add up")
    return {"consideration_inr": decimal(consideration.replace(",", "")),
            "ownership": decimal(ownership) / 100, "net_assets_inr": total,
            "components": amounts, "sources": [c_ref, o_ref, n_ref, d_ref] + [v[1] for v in amounts.values()]}
