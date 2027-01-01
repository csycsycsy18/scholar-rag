"""Check tracked files and all reachable Git trees. Diagnostics never print matched values."""

from __future__ import annotations

import argparse
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# User content has no public directory. Deliberately narrow the accepted file types.
ALLOW = re.compile(
    r"(?:README(?:\.en)?\.md|LICENSE|CHANGELOG\.md|SECURITY\.md|CONTRIBUTING\.md|\.gitattributes|"
    r"\.gitignore|\.gitleaksignore|\.env\.example|compose\.yaml|pyproject\.toml|uv\.lock|"
    r"\.github/(?:workflows/[a-z-]+\.yml|ISSUE_TEMPLATE/[a-z-]+\.md|pull_request_template\.md)|"
    r"configs/(?:default|demo|example)\.toml|"
    r"src/scholar_rag/(?:[a-z_]+/)*[a-z_0-9]+\.py|src/scholar_rag/ingestion/ocr\.ps1|"
    r"src/scholar_rag/migrations/[0-9]{3}_[a-z_]+\.sql|"
    r"src/scholar_rag/resources/(?:(?:cs|math|english|politics)\.md|questions\.jsonl)|"
    r"docs/(?:[a-z-]+\.md|images/[a-z-]+\.svg)|"
    r"tests/(?:unit|integration|e2e)/test_[a-z_]+\.py|"
    r"scripts/[a-z_]+\.(?:py|sh|ps1)|examples/(?:[a-z_]+\.py|synthetic_dataset/README\.md)|"
    r"benchmarks/(?:evaluate\.py|datasets/synthetic\.jsonl|reports/(?:README\.md|synthetic-v1\.json))|"
    r"skills/scholar-rag-(?:ingest|search|study|tutor)/(?:SKILL.md|agents/openai.yaml))"
)
DENY = {
    "personal path": re.compile(
        r"(?i)(?:[a-z]:[\\/](?:users|documents|google download)[\\/]|/(?:home|users)/[^/\s]+/)"
    ),
    "private database": re.compile(
        r"(?i)(?:postgres(?:ql)?://[^\s]+|[a-z0-9-]+\.postgres\.database\.azure\.com)"
    ),
    "notebook id": re.compile(
        r"(?i)(?:notion\.(?:site|so)/\S+|(?<![a-f0-9])[a-f0-9]{32}(?![a-f0-9]))"
    ),
    "private key": re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----"),
    "learner export": re.compile(
        r"(?im)^COPY\s+\S+\s+(?:\(.*\)\s+)?FROM stdin|^INSERT INTO .+ VALUES\s*\(\s*[\x27\x22]"
    ),
    "unsafe vector dump": re.compile(r"(?:-?\d+\.\d{4,},\s*){48}"),
}


def problems(path: str, raw: bytes):
    if not ALLOW.fullmatch(path):
        return ["unapproved file"]
    if len(raw) > 2_000_000 or b"\x00" in raw:
        return ["binary or oversized"]
    try:
        contents = raw.decode("utf-8")
    except UnicodeDecodeError:
        return ["non-UTF8"]
    results = [label for label, rule in DENY.items() if rule.search(contents)]
    if path == ".env.example":
        for line in contents.splitlines():
            if (
                line
                and not line.startswith("#")
                and ("PASSWORD" in line or "TOKEN" in line)
                and line.partition("=")[2]
            ):
                results.append("populated secret field")
    return results


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def audit(history=True):
    versions = set()
    findings = []
    revisions = ["index"]
    if history:
        revisions += git("rev-list", "--all").decode("ascii").splitlines()
    for revision in revisions:
        files = (
            git("ls-files", "--stage", "-z")
            if revision == "index"
            else git("ls-tree", "-rz", revision)
        )
        for record in files.split(b"\0"):
            if not record:
                continue
            meta, filename = record.split(b"\t", 1)
            path = filename.decode("utf8")
            mode, _, _ = meta.split()
            key = meta.split()[1 if revision == "index" else 2].decode("ascii")
            if (path, key) in versions:
                continue
            versions.add((path, key))
            if mode not in (b"100644", b"100755"):
                findings.append((path, "link or unexpected mode"))
                continue
            if not ALLOW.fullmatch(path) or int(git("cat-file", "-s", key)) > 2_000_000:
                findings.append((path, "unapproved path or size"))
                continue
            for issue in problems(path, git("cat-file", "blob", key)):
                findings.append((path, issue))
    print(
        f"Checked {len(versions)} distinct file versions across the index and {len(revisions) - 1} commits."
    )
    if findings:
        for path, rule in findings[:20]:
            print(f"{path!r} flagged by {rule}")
        raise SystemExit(1)
    print("No tracked-file policy violations.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--index-only", action="store_true")
    audit(not parser.parse_args().index_only)
