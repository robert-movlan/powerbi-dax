"""
List Power BI workspaces and the semantic models (datasets) within them.
Useful for discovering IDs to put in your .env file.

Usage:
    python scripts/list_workspaces.py                    # list workspaces
    python scripts/list_workspaces.py --workspace <id>   # list datasets in workspace
"""

from __future__ import annotations

import argparse
import sys

import requests
from tabulate import tabulate

from auth import get_access_token
from query_dax import API_BASE


def list_workspaces() -> list[dict]:
    token = get_access_token()
    resp = requests.get(
        f"{API_BASE}/groups",
        headers={"Authorization": f"Bearer {token}"},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json().get("value", [])


def list_datasets(workspace_id: str) -> list[dict]:
    token = get_access_token()
    resp = requests.get(
        f"{API_BASE}/groups/{workspace_id}/datasets",
        headers={"Authorization": f"Bearer {token}"},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json().get("value", [])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", help="If set, list datasets in this workspace")
    args = parser.parse_args()

    if args.workspace:
        items = list_datasets(args.workspace)
        if not items:
            print(f"no datasets in workspace {args.workspace}", file=sys.stderr)
            return
        rows = [[d.get("id"), d.get("name"), d.get("configuredBy", "")] for d in items]
        print(tabulate(rows, headers=["Dataset ID", "Name", "Configured By"], tablefmt="github"))
    else:
        items = list_workspaces()
        if not items:
            print("no workspaces visible to this account", file=sys.stderr)
            return
        rows = [[w.get("id"), w.get("name"), w.get("type", ""), w.get("state", "")] for w in items]
        print(tabulate(rows, headers=["Workspace ID", "Name", "Type", "State"], tablefmt="github"))


if __name__ == "__main__":
    main()
