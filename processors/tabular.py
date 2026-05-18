import csv
import json
from collections import Counter, defaultdict
from pathlib import Path


def parse_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    columns = list(rows[0].keys()) if rows else []
    return rows, columns


def parse_json_file(path):
    with open(path, encoding="utf-8") as f:
        payload = json.load(f)
    if isinstance(payload, list):
        if not payload:
            return [], []
        if isinstance(payload[0], dict):
            return payload, list(payload[0].keys())
        return [{"value": item} for item in payload], ["value"]
    if isinstance(payload, dict):
        return [payload], list(payload.keys())
    return [{"value": payload}], ["value"]


def load_dataset(path):
    ext = Path(path).suffix.lower()
    if ext == ".csv":
        return parse_csv(path)
    if ext == ".json":
        return parse_json_file(path)
    raise ValueError("Unsupported tabular file type")


def summarize_columns(rows, columns):
    summary = []
    for col in columns:
        values = [row.get(col) for row in rows if row.get(col) not in (None, "")]
        non_empty = len(values)
        numeric = []
        for v in values:
            try:
                numeric.append(float(str(v).replace(",", "")))
            except ValueError:
                pass
        col_info = {
            "name": col,
            "non_empty": non_empty,
            "empty": len(rows) - non_empty,
            "unique": len({str(v) for v in values}),
            "is_numeric": len(numeric) >= max(1, len(values) // 2),
        }
        if numeric:
            col_info["min"] = min(numeric)
            col_info["max"] = max(numeric)
            col_info["avg"] = round(sum(numeric) / len(numeric), 2)
        summary.append(col_info)
    return summary


def apply_filters(rows, search=None, column=None):
    if not search:
        return rows
    search_lower = search.lower()
    filtered = []
    for row in rows:
        if column and column in row:
            if search_lower in str(row[column]).lower():
                filtered.append(row)
        else:
            if any(search_lower in str(v).lower() for v in row.values()):
                filtered.append(row)
    return filtered


def build_group_aggregate(rows, group_by, value_col, agg="sum"):
    buckets = defaultdict(list)
    for row in rows:
        key = str(row.get(group_by, "Unknown"))
        raw = row.get(value_col, "")
        try:
            buckets[key].append(float(str(raw).replace(",", "")))
        except ValueError:
            continue

    labels = []
    values = []
    for key in sorted(buckets.keys(), key=lambda k: sum(buckets[k]), reverse=True)[:12]:
        nums = buckets[key]
        if not nums:
            continue
        labels.append(key)
        if agg == "avg":
            values.append(round(sum(nums) / len(nums), 2))
        elif agg == "count":
            values.append(len(nums))
        else:
            values.append(round(sum(nums), 2))
    return labels, values


def build_chart_configs(rows, columns, summary, options=None):
    options = options or {}
    charts = []
    chart_type = options.get("chart_type", "bar")
    group_by = options.get("group_by")
    value_col = options.get("value_column")
    agg = options.get("aggregate", "sum")

    numeric_cols = [s["name"] for s in summary if s.get("is_numeric")]
    text_cols = [s["name"] for s in summary if not s.get("is_numeric")]

    if group_by and value_col and group_by in columns and value_col in columns:
        labels, values = build_group_aggregate(rows, group_by, value_col, agg)
        if labels:
            charts.append(
                {
                    "id": "user-chart",
                    "type": chart_type if chart_type in ("bar", "line", "pie") else "bar",
                    "title": f"{agg.title()} of {value_col} by {group_by}",
                    "labels": labels,
                    "datasets": [{"label": value_col, "data": values}],
                }
            )
            return charts

    if numeric_cols and text_cols and rows:
        gb = text_cols[0]
        vc = numeric_cols[0]
        labels, values = build_group_aggregate(rows, gb, vc, "sum")
        if labels:
            charts.append(
                {
                    "id": "auto-bar",
                    "type": "bar",
                    "title": f"Total {vc} by {gb}",
                    "labels": labels,
                    "datasets": [{"label": vc, "data": values}],
                }
            )

    if len(numeric_cols) >= 2 and rows:
        x_col, y_col = numeric_cols[0], numeric_cols[1]
        points = []
        for row in rows[:30]:
            try:
                points.append(
                    {
                        "x": float(str(row[x_col]).replace(",", "")),
                        "y": float(str(row[y_col]).replace(",", "")),
                    }
                )
            except ValueError:
                continue
        if points:
            charts.append(
                {
                    "id": "scatter",
                    "type": "scatter",
                    "title": f"{y_col} vs {x_col}",
                    "datasets": [
                        {
                            "label": f"{x_col} / {y_col}",
                            "data": points,
                        }
                    ],
                }
            )

    return charts
