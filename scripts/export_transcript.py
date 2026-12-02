"""Export the contributing user/assistant/tool conversation from a local Codex log.

No summarization or removal of failed attempts. Platform-internal instructions,
reasoning and telemetry are not part of the conversation export. Source records
are otherwise copied verbatim except secret/personal-email redactions.
"""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", type=Path, required=True, help="Local session JSONL for this contributing chat")
    parser.add_argument("--destination", type=Path, default=ROOT / "transcripts")
    args = parser.parse_args()
    source = args.session.resolve()
    raw = source.read_bytes()
    destination = args.destination.resolve()
    if destination == source.parent or destination in source.parents:
        parser.error("Export destination must not overwrite the source session directory")
    destination.mkdir(parents=True, exist_ok=True)
    patterns = [
        # Bounded email components and a left boundary avoid quadratic scanning
        # of long code/base64 strings in full tool transcripts.
        ("personal_email", re.compile(r"(?<![A-Za-z0-9.!#$%&'*+/=?^_`{|}~-])[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63}){1,8}")),
        ("secret", re.compile(r"\b(?:sk-(?:(?:proj|svcacct)-)?[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|ya29\.[A-Za-z0-9_-]{20,})\b")),
    ]
    exported, kinds, redactions, cutoff = [], Counter(), Counter(), None
    lines = raw.decode("utf-8").splitlines(keepends=True)
    for index, line in enumerate(lines):
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            if index == len(lines) - 1 and not line.endswith("\n"):
                break  # An active log can have one incomplete final record.
            raise
        payload = record.get("payload", {})
        kind = payload.get("type")
        is_message = kind == "message" and payload.get("role") in {"user", "assistant"} and payload.get("channel") != "analysis"
        is_tool = kind in {"function_call", "function_call_output", "custom_tool_call", "custom_tool_call_output"}
        is_abort = record.get("type") == "event_msg" and kind == "turn_aborted"
        if not ((record.get("type") == "response_item" and (is_message or is_tool)) or is_abort):
            continue
        for label, pattern in patterns:
            line, count = pattern.subn("[REDACTED_EMAIL]" if label == "personal_email" else "[REDACTED_SECRET]", line)
            redactions[label] += count
        json.loads(line)  # The redaction must not damage protocol structure.
        exported.append(line if line.endswith("\n") else line + "\n")
        kinds[kind] += 1
        cutoff = record.get("timestamp", cutoff)
    if not exported:
        raise RuntimeError("No contributing conversation records found")
    output = "".join(exported).encode("utf-8")
    (destination / "codex_session.jsonl").write_bytes(output)
    manifest = {
        "format": "Original JSONL response-item records for all user/assistant messages and tool calls/results, plus interruption records",
        "source_log_sha256_at_snapshot": hashlib.sha256(raw).hexdigest(),
        "export_sha256": hashlib.sha256(output).hexdigest(),
        "exported_at_utc": datetime.now(timezone.utc).isoformat(),
        "conversation_cutoff_utc": cutoff,
        "exported_record_count": len(exported), "record_counts": dict(kinds), "redactions": dict(redactions),
        "coverage": "All conversation/tool records in the selected source up to the cutoff; includes failed attempts and dead ends. No summaries substituted.",
        "not_conversation": "Platform-internal instructions, private model reasoning, telemetry and duplicate internal event mirrors are not exported.",
        "active_session": "This is a snapshot of an active chat. Refresh after the final contributing interaction before submitting.",
    }
    (destination / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Exported {len(exported)} conversation/tool records. Redactions: {dict(redactions)}")
    print(f"Cutoff: {cutoff}. Refresh after the final contributing interaction.")


if __name__ == "__main__":
    main()
