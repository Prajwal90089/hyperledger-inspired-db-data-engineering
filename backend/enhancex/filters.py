"""Predefined filters.

Each filter builds a short pandas snippet from validated parameters, and that same snippet is what runs.
The code shown to the user is therefore exactly what happened. Parameters only enter code through repr().
"""
import json

import numpy as np
import pandas as pd

from . import data

PATTERNS = {
    "email": r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}",
    "phone": r"\+?[\d\s().-]{7,18}",
    "url": r"https?://\S+",
    "letters only": r"[^\W\d_]+",
    "digits only": r"\d+",
    "date (YYYY-MM-DD)": r"\d{4}-\d{2}-\d{2}",
}


class FilterError(Exception):
    pass


def p(name, label, type_, **kw):
    return {"name": name, "label": label, "type": type_, **kw}


def cols(kind=None, required=True, label="Columns"):
    return p("columns", label, "columns", kind=kind, required=required)


def col(kind=None, name="column", label="Column"):
    return p(name, label, "column", kind=kind, required=True)


def choice(name, label, options, default=None):
    return p(name, label, "choice", options=options, default=default or options[0], required=True)


def num(name, label, default=None, required=True, **kw):
    return p(name, label, "number", default=default, required=required, **kw)


def text(name, label, default="", required=True):
    return p(name, label, "text", default=default, required=required)


FILTERS: dict[str, dict] = {}


def register(id_, group, name, explain, params, example=""):
    def deco(fn):
        FILTERS[id_] = {"id": id_, "group": group, "name": name, "explain": explain, "example": example, "params": params, "code": fn}
        return fn

    return deco


# ---- Duplicates
@register("remove_duplicates", "Duplicates", "Remove duplicate rows",
          "Finds rows that repeat and keeps one of each. Choose columns to decide what counts as the same, or none to compare whole rows.",
          [cols(required=False, label="Compare these columns (none = whole row)"), choice("keep", "Which copy to keep", ["first", "last"])],
          "Two rows with the same order_id: only the first stays.")
def _(a):
    subset = repr(a["columns"]) if a["columns"] else "None"
    return f"df = df.drop_duplicates(subset={subset}, keep={a['keep']!r})"


@register("flag_duplicates", "Duplicates", "Mark duplicate rows",
          "Adds a true/false column called is_duplicate and removes nothing, so you can check the copies first.",
          [cols(required=False, label="Compare these columns (none = whole row)")], "Every copy, including the first, is marked true.")
def _(a):
    subset = repr(a["columns"]) if a["columns"] else "None"
    return f"df['is_duplicate'] = df.duplicated(subset={subset}, keep=False)"


# ---- Missing values
@register("standardise_blanks", "Missing values", "Find hidden blanks",
          "Turns text that only stands for 'nothing', such as \\N, -, N/A or empty text, into real missing values so other filters can see them.",
          [cols("text")], "'\\N' in the number column becomes an empty cell.")
def _(a):
    return (f"blanks = {data.BLANKS!r}\nfor c in {a['columns']!r}:\n"
            "    df[c] = df[c].mask(df[c].astype('str').str.strip().isin(blanks))")


@register("drop_missing_rows", "Missing values", "Remove rows with missing values",
          "Deletes rows that have gaps in the chosen columns. Use this when a row is useless without the value.",
          [cols(required=False, label="Check these columns (none = all)"), choice("how", "Remove a row when", ["any value is missing", "all values are missing"])],
          "An order without a customer id is removed.")
def _(a):
    subset = repr(a["columns"]) if a["columns"] else "None"
    return f"df = df.dropna(subset={subset}, how={a['how'].split()[0]!r})"


@register("drop_missing_columns", "Missing values", "Remove mostly empty columns",
          "Deletes columns where the share of missing values is above your limit.",
          [num("percent", "Remove when more than this % is missing", 60, min=0, max=100)], "A notes column that is 95% empty is removed.")
def _(a):
    return f"df = df.loc[:, df.isna().mean() * 100 <= {a['percent']!r}]"


@register("fill_missing", "Missing values", "Fill missing values",
          "Fills gaps with a value worked out from the same column. Median is safer than mean when there are extreme values. Mode is the most common value.",
          [cols(), choice("method", "Fill with", ["median", "mean", "mode", "previous value", "next value", "fixed value"]),
           text("value", "Fixed value (only for 'fixed value')", required=False)],
          "Missing ages become the median age.")
def _(a):
    c, m = a["columns"], a["method"]
    if m in ("median", "mean"):
        return f"for c in {c!r}:\n    df[c] = df[c].astype('float64').fillna(df[c].{m}())"
    if m == "mode":
        return f"for c in {c!r}:\n    if df[c].notna().any():\n        df[c] = df[c].fillna(df[c].mode().iloc[0])"
    if m == "fixed value":
        if a["value"] == "":
            raise FilterError("Enter the fixed value to fill with")
        return (f"value = {a['value']!r}\nfor c in {c!r}:\n"
                "    df[c] = df[c].astype('float64').fillna(float(value)) if pd.api.types.is_numeric_dtype(df[c]) else df[c].fillna(value)")
    return f"for c in {c!r}:\n    df[c] = df[c].{'ffill' if m == 'previous value' else 'bfill'}()"


# ---- Outliers
@register("outliers", "Outliers", "Handle outliers",
          "Finds numbers far from the rest. IQR suits most data. Z-score suits bell-shaped data. Percentile keeps a fixed middle share. Some outliers are real, so flag first.",
          [cols("number"), choice("method", "Method", ["iqr", "zscore", "percentile"]),
           num("strength", "Strength (IQR 1.5, Z-score 3, percentile 1)", required=False, min=0),
           choice("action", "What to do", ["flag", "cap", "remove"])],
          "A price of 9,999,999 among prices near 500 is flagged.")
def _(a):
    k = a["strength"] if a["strength"] is not None else {"iqr": 1.5, "zscore": 3, "percentile": 1}[a["method"]]
    if a["method"] == "percentile" and not 0 < k < 50:
        raise FilterError("For percentile, strength must be between 0 and 50")
    bounds = {
        "iqr": f"q1, q3 = df[c].quantile(0.25), df[c].quantile(0.75)\n    low, high = q1 - {k!r} * (q3 - q1), q3 + {k!r} * (q3 - q1)",
        "zscore": f"low, high = df[c].mean() - {k!r} * df[c].std(), df[c].mean() + {k!r} * df[c].std()",
        "percentile": f"low, high = df[c].quantile({k!r} / 100), df[c].quantile(1 - {k!r} / 100)",
    }[a["method"]]
    c = a["columns"]
    if a["action"] == "flag":
        return f"for c in {c!r}:\n    {bounds}\n    df[c + '_outlier'] = (df[c] < low) | (df[c] > high)"
    if a["action"] == "cap":
        return f"for c in {c!r}:\n    {bounds}\n    df[c] = df[c].astype('float64').clip(low, high)"
    return (f"keep = pd.Series(True, index=df.index)\nfor c in {c!r}:\n    {bounds}\n"
            "    keep &= df[c].isna() | df[c].between(low, high)\ndf = df[keep]")


# ---- Types and format
@register("convert_type", "Types and format", "Change data type",
          "Changes how a column is stored. Values that cannot be converted become missing. Currency signs and thousands commas are removed for numbers.",
          [cols(), choice("to", "Convert to", ["number", "date", "text", "true/false"])], "'₹1,200' becomes 1200.")
def _(a):
    c = a["columns"]
    body = {
        "number": "df[c] = pd.to_numeric(df[c].astype('str').str.replace(r'[,\\s$€£₹]', '', regex=True), errors='coerce')",
        "date": "df[c] = pd.to_datetime(df[c], errors='coerce', format='mixed')",
        "text": "df[c] = df[c].astype('str')",
        "true/false": "df[c] = df[c].astype('str').str.strip().str.lower().map({'true': True, 'yes': True, 'y': True, '1': True, "
                      "'false': False, 'no': False, 'n': False, '0': False}).astype('boolean')",
    }[a["to"]]
    return f"for c in {c!r}:\n    {body}"


@register("text_case", "Types and format", "Make text case consistent", "Rewrites text so the same word is always written the same way.",
          [cols("text"), choice("case", "Change to", ["lower", "upper", "title"])], "'INDIA' and 'india' both become 'India' with title.")
def _(a):
    return f"for c in {a['columns']!r}:\n    df[c] = df[c].str.{a['case']}()"


@register("trim_spaces", "Types and format", "Remove extra spaces", "Removes spaces at the start and end, and turns repeated spaces into one.",
          [cols("text")], "'  New   York ' becomes 'New York'.")
def _(a):
    return f"for c in {a['columns']!r}:\n    df[c] = df[c].str.strip().str.replace(r'\\s+', ' ', regex=True)"


@register("replace_value", "Types and format", "Find and replace", "Replaces one exact value with another. Parts of longer values are not touched.",
          [cols("text"), text("find", "Find"), text("replace", "Replace with", required=False)], "'Bangalore' becomes 'Bengaluru'.")
def _(a):
    return f"for c in {a['columns']!r}:\n    df[c] = df[c].replace({a['find']!r}, {a['replace']!r})"


# ---- Validation
@register("check_range", "Validation", "Check a number range", "Finds numbers outside the limits that make sense for a column. Missing values are left alone.",
          [col("number"), num("low", "Lowest allowed", required=False), num("high", "Highest allowed", required=False), choice("action", "What to do", ["flag", "remove"])],
          "Ages must be between 0 and 120.")
def _(a):
    if a["low"] is None and a["high"] is None:
        raise FilterError("Enter a lowest or highest value")
    c, checks = a["column"], []
    if a["low"] is not None:
        checks.append(f"(df[{c!r}] >= {a['low']!r})")
    if a["high"] is not None:
        checks.append(f"(df[{c!r}] <= {a['high']!r})")
    ok = f"ok = df[{c!r}].isna() | ({' & '.join(checks)})\n"
    return ok + (f"df[{c + '_in_range'!r}] = ok" if a["action"] == "flag" else "df = df[ok]")


@register("check_pattern", "Validation", "Check a text pattern", "Checks that text has the right shape. Missing values are left alone.",
          [col("text"), choice("pattern", "Should look like", list(PATTERNS)), choice("action", "What to do", ["flag", "remove"])], "'user@' is not a valid email.")
def _(a):
    c = a["column"]
    ok = f"ok = df[{c!r}].isna() | df[{c!r}].str.fullmatch({PATTERNS[a['pattern']]!r}).fillna(False).astype(bool)\n"
    return ok + (f"df[{c + '_valid'!r}] = ok" if a["action"] == "flag" else "df = df[ok]")


@register("check_unique", "Validation", "Check for unique IDs", "Finds IDs that are missing or used more than once.",
          [col(), choice("action", "What to do", ["flag", "remove repeats"])], "Two customers with id 1042.")
def _(a):
    c = a["column"]
    if a["action"] == "flag":
        return f"df[{c + '_unique'!r}] = df[{c!r}].notna() & ~df[{c!r}].duplicated(keep=False)"
    return f"df = df[df[{c!r}].notna()].drop_duplicates(subset=[{c!r}], keep='first')"


# ---- Structure
@register("rename_column", "Structure", "Rename a column", "Gives a column a clearer name.", [col(), text("name", "New name")])
def _(a):
    return f"df = df.rename(columns={{{a['column']!r}: {a['name']!r}}})"


@register("drop_columns", "Structure", "Remove columns", "Deletes columns you do not need.", [cols()])
def _(a):
    return f"df = df.drop(columns={a['columns']!r})"


@register("split_column", "Structure", "Split a column", "Splits text at a separator into new columns. The original stays.",
          [col("text"), text("separator", "Split at"), num("parts", "Number of new columns", 2, min=2, max=10)], "'Asha Rao' becomes 'Asha' and 'Rao'.")
def _(a):
    c, n = a["column"], int(a["parts"])
    return (f"parts = df[{c!r}].astype('str').str.split({a['separator']!r}, n={n - 1}, expand=True, regex=False).reindex(columns=range({n}))\n"
            f"for i in range({n}):\n    df[{c!r} + f'_{{i + 1}}'] = parts[i]")


@register("merge_columns", "Structure", "Merge columns", "Joins columns into one new text column. The originals stay.",
          [cols(), text("separator", "Put between values", " ", required=False), text("name", "New column name")], "first_name and last_name become full_name.")
def _(a):
    return f"df[{a['name']!r}] = df[{a['columns']!r}].astype('str').fillna('').agg({a['separator']!r}.join, axis=1)"


@register("flatten", "Structure", "Flatten nested fields", "Opens fields that hold several values, such as {\"forename\": \"Hap\"}, into separate columns.",
          [col("text")], "name becomes name_forename and name_surname.")
def _(a):
    c = a["column"]
    return ("def parse(v):\n    try:\n        d = json.loads(v)\n    except (TypeError, ValueError):\n        return {}\n    return d if isinstance(d, dict) else {}\n"
            f"nested = pd.json_normalize(df[{c!r}].map(parse).tolist(), sep='_').set_axis(df.index)\n"
            f"df = df.drop(columns=[{c!r}]).join(nested.add_prefix({c + '_'!r}))")


# ---- Privacy and modelling
@register("mask_column", "Privacy", "Mask personal details", "Hides all but the last characters, so data can be shared more safely. This cannot be undone after saving.",
          [cols(), num("visible", "Characters to keep at the end", 2, min=0, max=10)], "'9876543210' becomes '********10'.")
def _(a):
    n = int(a["visible"])
    return (f"for c in {a['columns']!r}:\n    df[c] = df[c].astype('str').map(\n"
            f"        lambda v: '*' * max(len(v) - {n}, 0) + v[max(len(v) - {n}, 0):], na_action='ignore')")


@register("one_hot", "Prepare for models", "Turn categories into columns", "Makes one 0/1 column for each category, because most models only understand numbers.",
          [cols("text")], "city becomes city_Delhi and city_Mumbai.")
def _(a):
    return f"df = pd.get_dummies(df, columns={a['columns']!r}, dtype=int)"


@register("scale", "Prepare for models", "Scale numbers", "Puts numbers on a similar scale. Standard gives mean 0 and spread 1. Min-max gives 0 to 1.",
          [cols("number"), choice("method", "Method", ["standard", "min-max"])], "Income and age become comparable.")
def _(a):
    f = "(df[c] - df[c].mean()) / df[c].std()" if a["method"] == "standard" else "(df[c] - df[c].min()) / (df[c].max() - df[c].min())"
    return f"for c in {a['columns']!r}:\n    if df[c].nunique() > 1:\n        df[c] = {f}"


def catalogue() -> list[dict]:
    return [{k: v for k, v in f.items() if k != "code"} for f in FILTERS.values()]


def validate(filter_id: str, params: dict, df: pd.DataFrame) -> dict:
    f = FILTERS.get(filter_id)
    if not f:
        raise FilterError("Unknown filter")
    out = {}
    for spec in f["params"]:
        v, label = params.get(spec["name"], spec.get("default")), spec["label"]
        if spec["type"] in ("column", "columns"):
            names = ([v] if v else []) if spec["type"] == "column" else (v or [])
            if not isinstance(names, list) or any(not isinstance(n, str) or n not in df.columns for n in names):
                raise FilterError("A chosen column is not in this dataset")
            if spec["required"] and not names:
                raise FilterError(f"Choose a value for: {label}")
            if spec["kind"] and any(data.kind(df[n]) != spec["kind"] for n in names):
                raise FilterError(f"This filter only works on {spec['kind']} columns")
            out[spec["name"]] = names[0] if spec["type"] == "column" else list(dict.fromkeys(names))
        elif spec["type"] == "number":
            if v in (None, ""):
                if spec["required"]:
                    raise FilterError(f"Enter a number for: {label}")
                out[spec["name"]] = None
                continue
            try:
                v = float(v)
            except (TypeError, ValueError):
                raise FilterError(f"{label} must be a number") from None
            if not np.isfinite(v) or v < spec.get("min", -np.inf) or v > spec.get("max", np.inf):
                raise FilterError(f"{label} is out of range")
            out[spec["name"]] = int(v) if v.is_integer() else v
        elif spec["type"] == "choice":
            if v not in spec["options"]:
                raise FilterError(f"Choose a valid option for: {label}")
            out[spec["name"]] = v
        else:
            v = "" if v is None else v
            if not isinstance(v, str) or len(v) > 200:
                raise FilterError(f"{label} must be text of up to 200 characters")
            if spec["required"] and v == "":
                raise FilterError(f"Enter a value for: {label}")
            out[spec["name"]] = v
    return out


def run(filter_id: str, params: dict, df: pd.DataFrame) -> tuple[pd.DataFrame, str, dict]:
    clean = validate(filter_id, params, df)
    code = FILTERS[filter_id]["code"](clean)
    if clean.get("name") and clean["name"] in df.columns:
        raise FilterError("A column with that name already exists")
    scope = {"df": df.copy(), "pd": pd, "json": json}
    try:
        exec(code, scope)  # noqa: S102 - built above from our own templates and repr() of validated values
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as e:
        raise FilterError(f"This filter could not run on these columns ({type(e).__name__})") from None
    after = scope["df"]
    if not len(after.columns):
        raise FilterError("That would remove every column")
    if after.columns.duplicated().any():
        raise FilterError("That would create two columns with the same name")
    return after, code, clean


def _changed(b: pd.Series, a: pd.Series) -> pd.Series:
    both_missing = b.isna() & a.isna()
    if b.dtype == a.dtype and b.dtype != object:
        same = b == a
    else:  # the type changed, so compare what a person would see
        same = b.astype("str") == a.astype("str")
    return ~(both_missing | same.fillna(False).astype(bool))


def compare(before: pd.DataFrame, after: pd.DataFrame, chosen=()) -> dict:
    """What a step did: counts, sample rows and chart data."""
    shared = [c for c in before.columns if c in after.columns]
    added = [c for c in after.columns if c not in before.columns]
    removed_cols = [c for c in before.columns if c not in after.columns]
    kept = before.index.intersection(after.index)
    b, a = before.loc[kept, shared], after.loc[kept, shared]
    changed = pd.DataFrame({c: _changed(b[c], a[c]) for c in shared}, index=kept)
    changed_cols = [c for c in shared if changed[c].any()]
    changed_rows = changed.any(axis=1) if shared else pd.Series(False, index=kept)
    removed = before.index.difference(after.index)

    charts = []
    # Marking filters only add a true/false column, so count marked rows instead of saying nothing changed.
    marked = after.loc[kept, [c for c in added if c.endswith("_outlier")]].astype(bool).any(axis=1) & ~changed_rows
    outcome = [("Unchanged", int((~changed_rows & ~marked).sum())), ("Changed", int(changed_rows.sum())), *([("Marked", int(marked.sum()))] if marked.any() else []), ("Removed", len(removed))]
    charts.append({"type": "split", "title": "What happened to each row", "parts": [{"label": k, "value": v} for k, v in outcome]})

    def gaps(df, c):
        return int(df[c].isna().sum() + data.blank_mask(df[c]).sum())

    gap_cols = [c for c in shared if gaps(before, c) != gaps(after, c)][:12]
    if gap_cols:
        charts.append({"type": "grouped_bar", "title": "Missing values by column", "categories": gap_cols,
                       "series": [{"name": "Before", "values": [gaps(before, c) for c in gap_cols]}, {"name": "After", "values": [gaps(after, c) for c in gap_cols]}]})
    numeric = [c for c in shared if data.kind(before[c]) == "number" and data.kind(after[c]) == "number"]
    focus = [c for c in numeric if c in changed_cols] or ([c for c in numeric if c + "_outlier" in added or c + "_in_range" in added]) or ([c for c in numeric if c in chosen] or numeric if len(removed) else [])
    for c in focus[:4]:
        h = data.histogram(before[c])
        if not h["edges"]:
            continue
        inside = data.histogram(after[c], edges=np.array(h["edges"]))
        chart = {"type": "histogram", "title": f"Distribution of {c}", "x": c, "edges": h["edges"], "clipped": h["clipped"],
                 "series": [{"name": "Before", "values": h["counts"]}, {"name": "After", "values": inside["counts"]}]}
        flag = after[c + "_outlier"] if c + "_outlier" in added else None
        if flag is not None and flag.any() and not flag.all():
            ok = after.loc[~flag.astype(bool), c].dropna()
            chart["marks"] = [{"label": "Lowest normal", "value": float(ok.min())}, {"label": "Highest normal", "value": float(ok.max())}]
            chart["series"] = [{"name": "Normal", "values": data.histogram(ok, edges=np.array(h["edges"]))["counts"]},
                               {"name": "Outlier", "values": data.histogram(after.loc[flag.astype(bool), c], edges=np.array(h["edges"]))["counts"]}]
            chart["stacked"], chart["note"] = True, "The dashed lines show the lowest and highest normal values."
        charts.append(chart)
    for c in [c for c in added if data.kind(after[c]) == "boolean" and not (c.endswith("_outlier") and len(charts) > 1)][:3]:
        yes = int(after[c].fillna(False).sum())
        charts.append({"type": "split", "title": c, "parts": [{"label": "True", "value": yes}, {"label": "False", "value": len(after) - yes}]})
    for c in [c for c in changed_cols if data.kind(before[c]) == "text" and data.kind(after[c]) == "text" and before[c].nunique() <= 60][:2]:
        top_b, top_a = before[c].astype("str").value_counts(), after[c].astype("str").value_counts()
        cats = list(dict.fromkeys([*top_b.index[:7], *top_a.index[:7]]))[:10]
        charts.append({"type": "grouped_bar", "title": f"Values in {c}", "categories": [str(x)[:30] for x in cats],
                       "series": [{"name": "Before", "values": [int(top_b.get(x, 0)) for x in cats]}, {"name": "After", "values": [int(top_a.get(x, 0)) for x in cats]}]})

    show = (changed_cols + added + [c for c in shared if c not in changed_cols])[:8]
    idx = list(changed_rows[changed_rows].index[:8]) or list(after.index[:8])
    sample = [{"row": int(i) + 1 if isinstance(i, (int, np.integer)) else str(i),
               "cells": [{"before": data.clean(before.at[i, c]) if c in before.columns and i in before.index else None, "after": data.clean(after.at[i, c]),
                          "changed": c in added or (c in shared and i in changed.index and bool(changed.at[i, c]))} for c in show]} for i in idx]
    return {
        "rows_before": len(before), "rows_after": len(after), "rows_removed": len(removed), "rows_changed": int(changed_rows.sum()),
        "columns_added": added, "columns_removed": removed_cols, "columns_changed": changed_cols, "charts": charts,
        "sample": {"columns": show, "rows": sample},
        "removed_sample": {"columns": list(before.columns[:8]), "rows": [[data.clean(v) for v in r] for r in before.loc[removed[:5]].iloc[:, :8].itertuples(index=False, name=None)]},
    }
