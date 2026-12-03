"""Fill the submission email from a GitHub origin URL. Never pushes or sends."""

import argparse
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent


def repository_web_url(value):
    value = value.strip()
    if value.startswith("git@github.com:"):
        path = value.split(":", 1)[1]
    else:
        parsed = urlsplit(value)
        if parsed.scheme not in {"https", "ssh"} or parsed.hostname != "github.com" or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("Use a credential-free GitHub HTTPS or SSH repository URL")
        path = parsed.path.lstrip("/")
    path = path.rstrip("/")
    if path.endswith(".git"):
        path = path[:-4]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", path):
        raise ValueError("Expected a GitHub OWNER/REPOSITORY URL")
    return "https://github.com/" + path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository-url", help="Optional URL; otherwise read the configured origin")
    parser.add_argument("--output", type=Path, default=ROOT / "submission" / "EMAIL_TO_SEND.txt")
    args = parser.parse_args()
    value = args.repository_url
    if not value:
        result = subprocess.run(["git", "remote", "get-url", "origin"], cwd=ROOT, capture_output=True, text=True)
        if result.returncode:
            parser.error("Configure the GitHub origin first, or pass --repository-url. Nothing was sent or uploaded.")
        value = result.stdout
    try:
        url = repository_web_url(value)
    except ValueError as exc:
        parser.error(str(exc))
    template = (ROOT / "submission" / "email_template.txt").read_text(encoding="utf-8")
    text = template.replace("{{REPOSITORY_URL}}", url)
    if "{{" in text:
        raise ValueError("Email still contains an unresolved template field")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(text, encoding="utf-8", newline="\n")
    print(f"Ready-to-copy email: {args.output.resolve()}")
    print("Send it to the original assessment contact. This script does not send email or publish a repository.")


if __name__ == "__main__":
    main()
