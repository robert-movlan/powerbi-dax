"""
Introspect a Power BI semantic model: list tables, columns, measures, and
relationships. Uses the INFO.* DAX functions (available in modern Power BI / Fabric).

Output is printed as a human-readable summary AND saved as structured JSON to
.cache/schema.json so subsequent skill invocations don't need to re-introspect.

Usage:
    python scripts/introspect_schema.py
    python scripts/introspect_schema.py --json     # JSON only
    python scripts/introspect_schema.py --refresh  # force re-introspect
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from query_dax import execute_dax, rows_from_response, DEFAULT_DATASET_ID, DEFAULT_WORKSPACE_ID

CACHE_PATH = Path(__file__).resolve().parent.parent / ".cache" / "schema.json"

# INFO.* DAX views that describe the model
INTROSPECTION_QUERIES = {
    "tables": "EVALUATE SELECTCOLUMNS(INFO.TABLES(), \"ID\", [ID], \"Name\", [Name], \"IsHidden\", [IsHidden], \"Description\", [Description])",
    "columns": "EVALUATE SELECTCOLUMNS(INFO.COLUMNS(), \"TableID\", [TableID], \"Name\", [ExplicitName], \"DataType\", [ExplicitDataType], \"IsHidden\", [IsHidden])",
    "measures": "EVALUATE SELECTCOLUMNS(INFO.MEASURES(), \"TableID\", [TableID], \"Name\", [Name], \"Expression\", [Expression], \"IsHidden\", [IsHidden])",
    "relationships": "EVALUATE SELECTCOLUMNS(INFO.RELATIONSHIPS(), \"FromTableID\", [FromTableID], \"FromColumnID\", [FromColumnID], \"ToTableID\", [ToTableID], \"ToColumnID\", [ToColumnID], \"IsActive\", [IsActive])",
}


def introspect(dataset_id: str, workspace_id: str) -> dict:
    """Run all INFO queries and merge into a single schema dict."""
    schema: dict = {}
    for key, dax in INTROSPECTION_QUERIES.items():
        try:
            resp = execute_dax(dax, dataset_id, workspace_id)
            schema[key] = rows_from_response(resp)
        except SystemExit:
            # execute_dax exits on HTTP errors; fall back to empty for this section
            print(f"warning: failed to introspect {key} (continuing)", file=sys.stderr)
            schema[key] = []
    return schema


def _strip_bracket_keys(rows: list[dict]) -> list[dict]:
    """INFO queries sometimes return keys like '[Name]' — strip the brackets."""
    cleaned = []
    for row in rows:
        cleaned.append({k.strip("[]"): v for k, v in row.items()})
    return cleaned


def build_table_view(schema: dict) -> list[dict]:
    """Group columns and measures under their parent tables, return a tree view."""
    tables = _strip_bracket_keys(schema.get("tables", []))
    columns = _strip_bracket_keys(schema.get("columns", []))
    measures = _strip_bracket_keys(schema.get("measures", []))

    tables_by_id = {t["ID"]: {**t, "columns": [], "measures": []} for t in tables}

    for c in columns:
        tid = c.get("TableID")
        if tid in tables_by_id:
            tables_by_id[tid]["columns"].append(
                {"name": c.get("Name"), "type": c.get("DataType"), "hidden": c.get("IsHidden")}
            )

    for m in measures:
        tid = m.get("TableID")
        if tid in tables_by_id:
            tables_by_id[tid]["measures"].append(
                {"name": m.get("Name"), "expression": m.get("Expression"), "hidden": m.get("IsHidden")}
            )

    return list(tables_by_id.values())


def print_summary(schema: dict) -> None:
    view = build_table_view(schema)
    visible = [t for t in view if not t.get("IsHidden")]
    print(f"Model has {len(view)} tables ({len(visible)} visible)\n")
    for t in view:
        if t.get("IsHidden"):
            continue
        name = t.get("Name")
        cols = [c for c in t["columns"] if not c.get("hidden")]
        meas = [m for m in t["measures"] if not m.get("hidden")]
        print(f"📊 {name}")
        if cols:
            print(f"   columns ({len(cols)}): {', '.join(c['name'] for c in cols[:15])}"
                  + (" …" if len(cols) > 15 else ""))
        if meas:
            print(f"   measures ({len(meas)}): {', '.join(m['name'] for m in meas[:10])}"
                  + (" …" if len(meas) > 10 else ""))
        print()

    rels = _strip_bracket_keys(schema.get("relationships", []))
    if rels:
        print(f"Relationships: {len(rels)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Introspect a Power BI semantic model")
    parser.add_argument(
        "--dataset",
        default=os.getenv("PBI_DATASET_ID", DEFAULT_DATASET_ID),
    )
    parser.add_argument(
        "--workspace",
        default=os.getenv("PBI_WORKSPACE_ID", DEFAULT_WORKSPACE_ID),
    )
    parser.add_argument("--json", action="store_true", help="Print raw schema JSON")
    parser.add_argument("--refresh", action="store_true", help="Re-introspect even if cache exists")
    args = parser.parse_args()

    if CACHE_PATH.exists() and not args.refresh:
        schema = json.loads(CACHE_PATH.read_text())
        print(f"(using cached schema from {CACHE_PATH}; --refresh to re-fetch)\n", file=sys.stderr)
    else:
        schema = introspect(args.dataset, args.workspace)
        CACHE_PATH.parent.mkdir(exist_ok=True)
        CACHE_PATH.write_text(json.dumps(schema, indent=2))

    if args.json:
        print(json.dumps(schema, indent=2))
    else:
        print_summary(schema)


if __name__ == "__main__":
    main()
