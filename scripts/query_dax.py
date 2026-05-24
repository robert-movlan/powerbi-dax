"""
Execute a DAX query against a Power BI dataset via the Execute Queries REST API.

Usage:
    python scripts/query_dax.py --dax "EVALUATE TOPN(10, 'Sales')"
    python scripts/query_dax.py --file query.dax
    python scripts/query_dax.py --file query.dax --json    # raw JSON output

The result is printed as a tab-aligned table to stdout and also saved as raw
JSON to .cache/last_result.json for follow-up analysis.

Power BI Execute Queries API reference:
  https://learn.microsoft.com/en-us/rest/api/power-bi/datasets/execute-queries
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import requests
from tabulate import tabulate

from auth import get_access_token

# Default workspace and dataset, override via env vars
DEFAULT_WORKSPACE_ID = "9d565c26-a49b-4449-8096-94c47b172bc0"
DEFAULT_DATASET_ID = "08a78a76-18f2-4c03-ac5e-1a434ba6b6b8"

API_BASE = "https://api.powerbi.com/v1.0/myorg"


def execute_dax(dax: str, dataset_id: str, workspace_id: str | None = None) -> dict:
    """
    POST a DAX query to Power BI and return the parsed JSON response.

    If workspace_id is provided, uses the group-scoped endpoint, which is more
    reliable for shared/Premium workspaces.
    """
    token = get_access_token()

    if workspace_id:
        url = f"{API_BASE}/groups/{workspace_id}/datasets/{dataset_id}/executeQueries"
    else:
        url = f"{API_BASE}/datasets/{dataset_id}/executeQueries"

    body = {
        "queries": [{"query": dax}],
        "serializerSettings": {"includeNulls": True},
    }

    resp = requests.post(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        json=body,
        timeout=120,
    )

    if resp.status_code != 200:
        # Surface the actual error body — Power BI returns useful detail
        try:
            err = resp.json()
        except ValueError:
            err = {"raw": resp.text}
        print(f"error: HTTP {resp.status_code}", file=sys.stderr)
        print(json.dumps(err, indent=2), file=sys.stderr)
        sys.exit(2)

    return resp.json()


def rows_from_response(response: dict) -> list[dict]:
    """Pull the row list out of the nested Execute Queries response shape."""
    results = response.get("results", [])
    if not results:
        return []
    tables = results[0].get("tables", [])
    if not tables:
        return []
    return tables[0].get("rows", [])


def main() -> None:
    parser = argparse.ArgumentParser(description="Execute a DAX query against Power BI")
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--dax", help="DAX query string (must start with EVALUATE)")
    src.add_argument("--file", help="Path to a file containing the DAX query")
    parser.add_argument(
        "--dataset",
        default=os.getenv("PBI_DATASET_ID", DEFAULT_DATASET_ID),
        help="Dataset (semantic model) ID. Defaults to .env PBI_DATASET_ID or hard-coded default.",
    )
    parser.add_argument(
        "--workspace",
        default=os.getenv("PBI_WORKSPACE_ID", DEFAULT_WORKSPACE_ID),
        help="Workspace (group) ID. Defaults to .env PBI_WORKSPACE_ID or hard-coded default.",
    )
    parser.add_argument(
        "--json", action="store_true", help="Print raw JSON instead of a formatted table"
    )
    parser.add_argument(
        "--limit", type=int, default=100, help="Max rows to display (default 100)"
    )
    args = parser.parse_args()

    if args.file:
        dax = Path(args.file).read_text()
    else:
        dax = args.dax

    if "EVALUATE" not in dax.upper():
        print(
            "warning: query does not contain EVALUATE — Power BI DAX queries must start with EVALUATE",
            file=sys.stderr,
        )

    response = execute_dax(dax, args.dataset, args.workspace)

    # Cache full response for follow-up analysis
    cache_dir = Path(__file__).resolve().parent.parent / ".cache"
    cache_dir.mkdir(exist_ok=True)
    (cache_dir / "last_result.json").write_text(json.dumps(response, indent=2))

    rows = rows_from_response(response)

    if args.json:
        print(json.dumps(response, indent=2))
        return

    if not rows:
        print("(no rows returned)")
        return

    total = len(rows)
    display = rows[: args.limit]
    headers = list(display[0].keys())
    table = [[row.get(h) for h in headers] for row in display]
    print(tabulate(table, headers=headers, tablefmt="github"))
    if total > args.limit:
        print(f"\n... showing first {args.limit} of {total} rows. Use --limit to see more.")
    else:
        print(f"\n{total} row(s)")


if __name__ == "__main__":
    main()
