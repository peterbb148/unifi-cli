"""Compare official UniFi API documents with the reviewed repository baseline."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import httpx
from jsonschema import Draft4Validator, Draft202012Validator
from openapi_spec_validator.schemas import schema_v30, schema_v31

from scripts.inventory import INVENTORY, serialize
from unifi_cli.cli import app
from unifi_cli.inventory import Operation, bindings, inventory

INDEX = "https://developer.ui.com/llms.txt"
BASELINE = Path("api/baseline.json")
REPORT = Path("docs/api-coverage.md")
REVIEW = Path("api/REVIEW.md")
IMPLEMENTED = ("site-manager", "network")
REQUIRED = {*IMPLEMENTED, "protect"}
OPTIONAL = {"drive", "unifi-drive", "unas", "unas-pro"}
METHODS = {"get", "post", "put", "patch", "delete", "options", "head", "trace"}
type Document = dict[str, Any]
type Snapshot = dict[str, Document]


def discover(index: str) -> dict[str, str]:
    """Accept only named, versioned HTTPS specifications on the exact vendor host."""
    links: dict[str, str] = {}
    for line in index.splitlines():
        if "openapi" not in line.lower() or "[" not in line:
            continue
        label = re.search(r"\[([\w -]+) OpenAPI Spec(?:ification)?\]", line, re.IGNORECASE)
        if not label:
            continue
        service = label[1].lower().replace(" ", "-")
        if service not in REQUIRED | OPTIONAL:
            continue
        match = re.fullmatch(
            r"\((https://developer\.ui\.com/([a-z-]+)/v\d+\.\d+\.\d+/openapi\.json)\).*",
            line[label.end() :],
        )
        if not match or not (service == match[2] or service in OPTIONAL and match[2] in OPTIONAL):
            raise ValueError(f"Invalid official specification URL for {service}")
        name = "drive" if service in OPTIONAL else service
        if name in links:
            raise ValueError(f"Duplicate specification for {name}")
        links[name] = match[1]
    if missing := REQUIRED - links.keys():
        raise ValueError(f"Missing required API specifications: {sorted(missing)}")
    if "drive" not in links and re.search(
        r"(?im)^.*(?:\b(?:drive|unas)\b.*(?:openapi|API v\d)|/(?:drive|unas[^/]*)/.*openapi)", index
    ):
        raise ValueError("Unrecognized Drive API listing. Review the official index.")
    return links


def digest(value: object) -> str:
    """Ignore whitespace and key ordering while retaining every JSON value."""
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def validate_contract(service: str, doc: Document) -> None:
    """Validate offline, including JSON Schema inside OpenAPI 3.1 schema objects."""
    validator: Draft4Validator | Draft202012Validator
    if str(doc.get("openapi")).startswith("3.0."):
        validator = Draft4Validator(schema_v30)
    else:
        # The 3.1 document schema leaves its dynamic schema anchor unconstrained.
        meta = {"$dynamicAnchor": "meta", "$ref": "https://json-schema.org/draft/2020-12/schema"}
        validator = Draft202012Validator(
            {**schema_v31, "$defs": {**schema_v31["$defs"], "schema": meta}}
        )
    reviewed = {}
    if service == "network":
        reviewed = json.loads(BASELINE.read_bytes())["network"]["schemas"]
    for error in validator.iter_errors(doc):
        path = "/".join(map(str, error.absolute_path))
        # Scope known vendor deviations to the reviewed fields, never their child schemas.
        if service == "network":
            if path == "info/license" and error.validator == "required" and error.instance == {}:
                continue
            if (
                path == "components/schemas"
                and error.validator == "pattern"
                and error.instance in reviewed
            ):
                continue
        if (
            service == "protect"
            and path == "paths//v1/arm-profiles/post/responses/201"
            and error.validator == "required"
            and error.validator_value == ["description"]
        ):
            continue
        raise ValueError(f"Invalid {service} OpenAPI at {path}: {error.message}")


def snapshot(service: str, url: str, doc: Document) -> Document:
    """Fingerprint operations, component schemas and the entire upstream document."""
    validate_contract(service, doc)
    version = doc["info"]["version"]
    if not re.fullmatch(r"3\.[01]\.\d+", doc["openapi"]) or not re.fullmatch(r"[\w.+-]+", version):
        raise ValueError(f"Invalid OpenAPI or API version for {service}")
    if not doc["info"].get("title") or not isinstance(doc["paths"], dict):
        raise ValueError(f"Invalid API document for {service}")
    operations = {}
    for path, item in doc["paths"].items():
        if not re.fullmatch(r"/[A-Za-z0-9._*/{}-]+", path) or ".." in path.split("/"):
            raise ValueError(f"Invalid path for {service}")
        if not isinstance(item, dict):
            raise TypeError("Expected a path object")
        for method, operation in item.items():
            if method in {"parameters", "description", "summary", "servers"} or method.startswith(
                "x-"
            ):
                continue
            if method not in METHODS or not isinstance(operation, dict):
                raise ValueError(f"Invalid operation for {service}")
            responses = operation.get("responses")
            if (
                not isinstance(responses, dict)
                or not responses
                or not all(isinstance(v, dict) for v in responses.values())
            ):
                raise ValueError(f"Invalid responses for {service} {path}")
            operations[f"{method.upper()} {path}"] = digest([item.get("parameters"), operation])
    if not operations:
        raise ValueError(f"No operations for {service}")
    schemas = doc.get("components", {}).get("schemas", {})
    if not isinstance(schemas, dict) or not all(
        re.fullmatch(r"[\w. ()-]+", key) and isinstance(v, (dict, bool))
        for key, v in schemas.items()
    ):
        raise ValueError(f"Invalid component schemas for {service}")
    return {
        "url": url,
        "published": url.split("/")[-2],
        "info_version": version,
        "sha256": digest(doc),
        "operations": operations,
        "schemas": {key: digest(value) for key, value in schemas.items()},
    }


def fetch(client: httpx.Client) -> tuple[Snapshot, list[Operation]]:
    """Read all contracts before writing anything. Never follow redirected downloads."""
    index = client.get(INDEX).raise_for_status().text
    links = discover(index)
    docs = {key: client.get(url).raise_for_status().json() for key, url in links.items()}
    current = {key: snapshot(key, url, docs[key]) for key, url in links.items()}
    operations = Operation.from_spec("site-manager", docs["site-manager"])
    operations += Operation.from_spec("network", docs["network"])
    return current, operations


def changes(previous: Snapshot, current: Snapshot) -> list[str]:
    """Treat all changed definitions as requiring review, including potential breaks."""
    if previous.keys() - current.keys():
        raise ValueError("A previously monitored service disappeared from the index")
    lines = []
    for service, new in sorted(current.items()):
        old = previous.get(service)
        if old == new:
            continue
        if not old:
            lines.append(f"- New service: {service} {new['published']}")
            continue
        lines.append(
            f"- {service}: {old['published']} → {new['published']} (info.version {new['info_version']})"
        )
        for section in ("operations", "schemas"):
            before, after = old[section], new[section]
            for key in sorted(before.keys() | after.keys()):
                if before.get(key) == after.get(key):
                    continue
                action = (
                    "added" if key not in before else "removed" if key not in after else "changed"
                )
                lines.append(f"  - {section} {action}: `{key}`")
    return lines


def coverage(current: Snapshot, operations: list[Operation]) -> str:
    """Count exact CLI bindings without granting coverage for upstream-only operations."""
    mapped = {(op.service, op.operation_id, op.method, op.path) for _, op in bindings(app)}
    lines = [
        "# UniFi API coverage",
        "",
        "Generated from the reviewed API snapshot and registered CLI commands.",
        "",
        "| Service | Published | info.version | Operations | Mapped | Unmapped |",
        "| --- | --- | --- | ---: | ---: | ---: |",
    ]
    for service, entry in sorted(current.items()):
        count = len(entry["operations"])
        matched = sum(
            (op.service, op.operation_id, op.method, op.path) in mapped
            for op in operations
            if op.service == service
        )
        lines.append(
            f"| [{service}]({entry['url']}) | {entry['published']} | {entry['info_version']} | {count} | {matched} | {count - matched} |"
        )
    if "drive" not in current:
        lines.extend(["", "UniFi Drive / UNAS Pro is awaiting an official specification (#16)."])
    return "\n".join(lines) + "\n"


def prepare(previous: Snapshot, current: Snapshot, operations: list[Operation]) -> bool:
    """Stage reviewed inputs as data only, leaving an explicit merge gate on changes."""
    diff = changes(previous, current)
    if not diff:
        return False
    INVENTORY.write_text(serialize(operations), encoding="utf-8", newline="\n")
    registered = {(op.service, op.operation_id) for _, op in bindings(app)}
    missing = registered - {(op.service, op.operation_id) for op in operations}
    if missing:
        # A removed registration prevents importing the proposed CLI. Keep the draft blocked.
        diff.insert(
            0,
            "CLI bindings removed or renamed. Repair registrations before regenerating "
            "the skill. The existing reference is unverified.",
        )
        REPORT.write_text(coverage(current, operations), encoding="utf-8", newline="\n")
    else:
        # Typer registrations capture the packaged inventory at import time.
        command = [sys.executable, "-m", "scripts.skill_reference"]
        subprocess.run(command, check=True)
        subprocess.run([*command, "--check"], check=True)
    BASELINE.write_text(
        json.dumps(current, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    if not missing:
        subprocess.run([sys.executable, "-m", "scripts.monitor", "--coverage"], check=True)
    REVIEW.write_text(
        "# API changes requiring review\n\nCheck for breaking changes, reconcile commands, "
        "tests and documentation, review the skill guidance and regenerate its reference. "
        "Remove this file after review.\n\n" + "\n".join(diff) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return True


def main() -> None:
    """Run a read-only comparison unless explicitly preparing a proposal."""
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--prepare", action="store_true")
    mode.add_argument("--coverage", action="store_true", help="Refresh offline CLI coverage")
    args = parser.parse_args()
    previous = json.loads(BASELINE.read_text(encoding="utf-8"))
    if args.coverage:
        REPORT.write_text(coverage(previous, inventory()), encoding="utf-8", newline="\n")
        return
    with httpx.Client(timeout=30, follow_redirects=False) as client:
        current, operations = fetch(client)
    diff = changes(previous, current)
    if args.prepare and prepare(previous, current, operations):
        print(REPORT.read_text(encoding="utf-8"))
    else:
        print(coverage(current, operations))
    print("\n".join(diff) if diff else "No upstream changes.")


if __name__ == "__main__":
    main()
