"""Regenerate the operation inventory from two downloaded official OpenAPI files."""

import argparse
import json
from pathlib import Path

from unifi_cli.inventory import Operation


def main() -> None:
    """Write deterministic UTF-8 JSON, validating both inputs before replacing the output."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site_manager", type=Path)
    parser.add_argument("network", type=Path)
    args = parser.parse_args()
    operations = Operation.from_spec("site-manager", json.loads(args.site_manager.read_bytes()))
    operations += Operation.from_spec("network", json.loads(args.network.read_bytes()))
    output = Path(__file__).resolve().parents[1] / "src/unifi_cli/operations.json"
    lines = [json.dumps(op.model_dump(), sort_keys=True) for op in operations]
    output.write_text("[\n  " + ",\n  ".join(lines) + "\n]\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
