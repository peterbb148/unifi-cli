"""Publish generated data through gh with an installation token on main only."""

import base64
import hashlib
import json
import os
import subprocess
from pathlib import Path

TITLE = "Review upstream UniFi API changes"
MARKER = "<!-- unifi-drive-published -->"
FILES = (
    "api/baseline.json",
    "api/REVIEW.md",
    "docs/api-coverage.md",
    "src/unifi_cli/operations.json",
    "skills/unifi-cli/references/commands.md",
)
MUTATION = """
mutation($input: CreateCommitOnBranchInput!) {
  createCommitOnBranch(input: $input) { commit { oid } }
}
"""


def gh(*args: str, payload: str | None = None) -> str:
    """Run gh without a shell and expose failures in the job log."""
    return subprocess.run(
        ["gh", *args], input=payload, text=True, stdout=subprocess.PIPE, check=True
    ).stdout.strip()


def notify_drive(url: str) -> None:
    """Annotate the existing Drive issue exactly once, including on partial retries."""
    body = gh("issue", "view", "16", "--json", "body", "--jq", ".body")
    if MARKER not in body:
        gh("issue", "edit", "16", "--body", f"{body}\n\n{MARKER}\nOfficial contract found: {url}")


def tracking_issue(body: str) -> int:
    """Reuse the open monitor issue across weekly runs."""
    issues = json.loads(
        gh(
            "issue",
            "list",
            "--state",
            "open",
            "--limit",
            "1000",
            "--json",
            "number,title,body,author",
        )
    )
    for issue in issues:
        if issue["title"] == TITLE and issue["author"].get("is_bot"):
            if issue["body"].strip() != body.strip():
                gh("issue", "edit", str(issue["number"]), "--body", body)
            return int(issue["number"])
    url = gh("issue", "create", "--title", TITLE, "--body", body)
    return int(url.split("/")[-1])


def commit(repo: str, base: str, branch: str) -> None:
    """Append only generated files with an atomic expected-head check."""
    additions = [
        {"path": path, "contents": base64.b64encode(Path(path).read_bytes()).decode()}
        for path in FILES
    ]
    signature = hashlib.sha256(json.dumps(additions).encode()).hexdigest()
    prefix = "Refresh UniFi API contracts\n\nMonitor digest: "
    refs = json.loads(gh("api", f"repos/{repo}/git/matching-refs/heads/{branch}"))
    ref = f"refs/heads/{branch}"
    head = next((r["object"]["sha"] for r in refs if r["ref"] == ref), None)
    if not head:
        gh("api", f"repos/{repo}/git/refs", "-f", f"ref={ref}", "-f", f"sha={base}")
        head = base
    elif head != base:
        last = json.loads(gh("api", f"repos/{repo}/commits/{head}"))
        message = last["commit"]["message"].strip()
        if not message.startswith(prefix) or (last.get("author") or {}).get("type") != "Bot":
            raise RuntimeError("Review branch has manual changes. Reconcile the tracking issue.")
        status = gh("api", f"repos/{repo}/compare/{base}...{head}", "--jq", ".status")
        if status != "ahead":
            raise RuntimeError(
                f"Rebase {branch} onto main before publishing. The draft lacks base {base}."
            )
        if message == prefix + signature:
            return
    data = {
        "branch": {"repositoryNameWithOwner": repo, "branchName": branch},
        "expectedHeadOid": head,
        "message": {
            "headline": "Refresh UniFi API contracts",
            "body": f"Monitor digest: {signature}",
        },
        "fileChanges": {"additions": additions},
    }
    gh(
        "api",
        "graphql",
        "--input",
        "-",
        payload=json.dumps({"query": MUTATION, "variables": {"input": data}}),
    )


def publish() -> None:
    """Create one draft per active review and resume interrupted runs."""
    repo = os.environ["GITHUB_REPOSITORY"]
    snapshot = json.loads(Path("api/baseline.json").read_bytes())
    if "drive" in snapshot:
        notify_drive(snapshot["drive"]["url"])
    report = Path("api/REVIEW.md").read_text(encoding="utf-8")
    coverage = Path("docs/api-coverage.md").read_text(encoding="utf-8")
    number = tracking_issue(coverage + "\n" + report[:50000])
    branch = f"codex/{number}-api-update"
    commit(repo, os.environ["GITHUB_SHA"], branch)
    if not json.loads(gh("pr", "list", "--head", branch, "--base", "main", "--json", "number")):
        body = (
            f"Closes #{number}\n\nReview api/REVIEW.md and docs/api-coverage.md. "
            "Check for breaking changes and missing mappings, update manual skill guidance, "
            "regenerate the command reference, and request Copilot review before merging."
        )
        print(
            gh(
                "pr",
                "create",
                "--draft",
                "--base",
                "main",
                "--head",
                branch,
                "--title",
                TITLE,
                "--body",
                body,
            )
        )


if __name__ == "__main__":
    publish()
