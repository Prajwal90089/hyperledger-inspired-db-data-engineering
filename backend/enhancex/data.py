"""Reading, writing and describing tables."""
import hashlib
import io
import math
import re
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from pandas.api import types as t

BLANKS = ["", "-", "--", "\\N", "?", "n/a", "N/A", "na", "NA", "null", "NULL", "none", "None", "nan", "NaN", "#N/A"]


def read_raw(data: bytes, file_type: str) -> pd.DataFrame:
    if file_type == "xlsx":
        df = pd.read_excel(io.BytesIO(data), engine="openpyxl")
    elif file_type == "parquet":
        df = pd.read_parquet(io.BytesIO(data))
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("latin-1")
        header = text.split("\n", 1)[0]
        sep = max([",", ";", "\t", "|"], key=header.count)
        df = pd.read_csv(io.StringIO(text), sep=sep, low_memory=False)
    df.columns = unique_names([str(c).strip() for c in df.columns])
    return df


def unique_names(names: list[str]) -> list[str]:
    seen, out = set(), []
    for n in names:
        base, i = n or "column", 2
        n = base
        while n in seen:
            n, i = f"{base}_{i}", i + 1
        seen.add(n)
        out.append(n)
    return out


def storable(df: pd.DataFrame) -> pd.DataFrame:
    """Parquet needs one type per column, so mixed columns become text."""
    df = df.reset_index(drop=True).copy()
    df.columns = unique_names([str(c) for c in df.columns])
    for c in df.columns:
        if t.is_object_dtype(df[c]) and pd.api.types.infer_dtype(df[c], skipna=True) not in ("string", "boolean"):
            df[c] = df[c].map(lambda v: v if v is None or (isinstance(v, float) and math.isnan(v)) else str(v)).astype("str")
    return df


def write_parquet(df: pd.DataFrame, path: Path):
    storable(df).to_parquet(path, index=False)


def to_bytes(df: pd.DataFrame, fmt: str) -> bytes:
    buf = io.BytesIO()
    if fmt == "xlsx":
        df.to_excel(buf, index=False)
    elif fmt == "parquet":
        storable(df).to_parquet(buf, index=False)
    else:
        df.to_csv(buf, index=False)
    return buf.getvalue()


def kind(s: pd.Series) -> str:
    if t.is_bool_dtype(s):
        return "boolean"
    if t.is_numeric_dtype(s):
        return "number"
    if t.is_datetime64_any_dtype(s):
        return "date"
    return "text"


def clean(v):
    """JSON-safe value."""
    if v is None or v is pd.NaT or (isinstance(v, (float, np.floating)) and not math.isfinite(v)):
        return None
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        return float(v)
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    return str(v)[:500]


def rows(df: pd.DataFrame, offset: int = 0, limit: int = 100) -> dict:
    part = df.iloc[offset : offset + limit]
    return {
        "columns": [{"name": c, "kind": kind(df[c])} for c in df.columns],
        "rows": [[clean(v) for v in row] for row in part.itertuples(index=False, name=None)],
        "index": [int(i) if isinstance(i, (int, np.integer)) else str(i) for i in part.index],
        "total": len(df),
    }


def histogram(s: pd.Series, bins: int = 24, edges=None) -> dict:
    """Extreme values are counted in the end bars, so one huge number cannot flatten the whole chart."""
    v = pd.to_numeric(s, errors="coerce").replace([np.inf, -np.inf], np.nan).dropna().astype(float)
    if v.empty:
        return {"edges": [float(x) for x in edges] if edges is not None else [], "counts": [0] * (len(edges) - 1) if edges is not None else []}
    if edges is None:
        low, high = float(v.min()), float(v.max())
        a, b = iqr_bounds(v, 4)
        if b > a:
            low, high = max(low, a), min(high, b)
        edges = np.histogram_bin_edges(v.clip(low, high), bins)
    counts, e = np.histogram(v.clip(edges[0], edges[-1]), bins=edges)
    return {"edges": [float(x) for x in e], "counts": [int(x) for x in counts], "clipped": bool(v.min() < e[0] - 1e-9 * abs(e[0]) or v.max() > e[-1] + 1e-9 * abs(e[-1]))}


def blank_mask(s: pd.Series) -> pd.Series:
    if kind(s) != "text":
        return pd.Series(False, index=s.index)
    return s.notna() & s.astype("str").str.strip().isin(BLANKS)


def iqr_bounds(s: pd.Series, factor: float = 1.5) -> tuple[float, float]:
    q1, q3 = s.quantile(0.25), s.quantile(0.75)
    return float(q1 - factor * (q3 - q1)), float(q3 + factor * (q3 - q1))


PII = {"email": r"^[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}$", "phone": r"^\+?[\d\s().-]{8,18}$", "card number": r"^(?:\d[ -]?){13,19}$"}
PII_NAMES = ("name", "email", "phone", "address", "dob", "birth", "ssn", "passport", "aadhaar", "pan_no")


def duplicate_count(df: pd.DataFrame) -> int:
    try:
        return int(df.duplicated().sum()) if len(df) else 0
    except TypeError:  # lists or dicts inside cells cannot be compared directly
        return int(df.astype("str").duplicated().sum())


def unique_count(s: pd.Series) -> int:
    try:
        return int(s.nunique(dropna=False))
    except TypeError:
        return int(s.astype("str").nunique())


def plural(n: int, one: str, many: str = "") -> str:
    return f"{n:,} {one if n == 1 else many or one + 's'}"


def profile(df: pd.DataFrame) -> dict:
    """Column statistics, a quality score and suggested fixes. Computed locally with no AI."""
    n, columns, fixes = len(df), [], []
    duplicates = duplicate_count(df)
    missing_cells = inconsistent = 0
    for c in df.columns:
        s, k = df[c], kind(df[c])
        missing, blanks, uniq = int(s.isna().sum()), int(blank_mask(s).sum()), unique_count(s)
        missing_cells += missing + blanks
        info = {"name": c, "kind": k, "missing": missing, "blanks": blanks, "unique": uniq, "missing_pct": round(100 * (missing + blanks) / n, 1) if n else 0}
        info["id"] = bool(k != "date" and uniq == n and n > 20 and (k != "number" or (s.dropna() % 1 == 0).all()) and re.search(r"(^|[_ ])(id|key|code|no|number)$|Id$|ID$", c))
        if k == "number":
            v = s.dropna().astype(float)
            if len(v):
                info["stats"] = {a: clean(float(getattr(v, a)())) for a in ("min", "max", "mean", "median", "std")}
                info["histogram"] = histogram(v)
                if v.nunique() > 10 and not info["id"]:
                    low, high = iqr_bounds(v)
                    info["outliers"] = int(((v < low) | (v > high)).sum())
                    if info["outliers"] and c + "_outlier" not in df.columns:
                        fixes.append({"filter": "outliers", "params": {"columns": [c], "method": "iqr", "action": "flag"},
                                      "why": f"{plural(info['outliers'], 'value')} in {c} far from the rest. This marks them so you can check whether they are real"})
        else:
            top = s.dropna().astype("str").value_counts().head(6)
            info["top"] = [{"label": str(i)[:60], "value": int(v)} for i, v in top.items()]
        if k == "text":
            sample = s.dropna().astype("str")
            sample = sample[~sample.str.strip().isin(BLANKS)].head(500)
            if len(sample):
                as_number = pd.to_numeric(sample.str.replace(r"[,\s$€£₹]", "", regex=True), errors="coerce").notna().mean()
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    as_date = 0 if as_number > 0.5 else pd.to_datetime(sample.head(100), errors="coerce", format="mixed").notna().mean()
                target = "number" if as_number > 0.9 else "date" if as_date > 0.9 else None
                if target:
                    inconsistent += 1
                    fixes.append({"filter": "convert_type", "params": {"columns": [c], "to": target}, "why": f"{c} is stored as text but looks like a {target}"})
                if (s.dropna().astype("str").str.match(r"\s*\S.*\s$|\s+\S", flags=re.S) & ~blank_mask(s.dropna())).any():
                    fixes.append({"filter": "trim_spaces", "params": {"columns": [c]}, "why": f"{c} has extra spaces"})
                pii = next((p for p, rx in PII.items() if sample.head(200).str.match(rx).mean() > 0.8 and (p == "email" or uniq > n * 0.3)), None)
                if pii and not (pii == "phone" and target):
                    info["pii"] = pii
        masked = k == "text" and s.dropna().astype("str").head(500).str.contains("***", regex=False).mean() > 0.8  # by the masking filter
        if "pii" not in info and not masked and k in ("text", "date") and any(p in c.lower() for p in PII_NAMES):
            info["pii"] = "personal detail"
        columns.append(info)
    blank_cols = [c["name"] for c in columns if c["blanks"]]
    order = []
    if blank_cols:
        order.append({"filter": "standardise_blanks", "params": {"columns": blank_cols}, "why": "Some empty values are hidden behind text such as \\N, - or N/A"})
    if duplicates:
        order.append({"filter": "remove_duplicates", "params": {"columns": [], "keep": "first"}, "why": plural(duplicates, "exact copy", "exact copies")})
    for method, k in (("median", "number"), ("mode", "text")):
        cols = [c["name"] for c in columns if c["kind"] == k and 0 < c["missing"] + c["blanks"] < 0.5 * n]
        if cols:
            fixes.append({"filter": "fill_missing", "params": {"columns": cols, "method": method}, "why": f"Gaps in {', '.join(cols[:4])}{f' and {len(cols) - 4} more' if len(cols) > 4 else ''}. Filled with the {'middle value' if method == 'median' else 'most common value'}"})
    cells = max(1, n * len(df.columns))
    parts = {
        "Completeness": 100 * (1 - missing_cells / cells),
        "Uniqueness": 100 * (1 - duplicates / max(1, n)),
        "Consistency": 100 * (1 - inconsistent / max(1, len(df.columns))),
    }
    score = 0.5 * parts["Completeness"] + 0.3 * parts["Uniqueness"] + 0.2 * parts["Consistency"]
    # convert types before filling, so medians are taken on real numbers
    rank = {"trim_spaces": 0, "convert_type": 1, "outliers": 2, "fill_missing": 3}
    return {
        "rows": n, "column_count": len(df.columns), "columns": columns, "duplicates": duplicates, "missing_cells": missing_cells,
        "score": round(score, 1), "score_parts": {k: round(v, 1) for k, v in parts.items()},
        "fixes": order + sorted(fixes, key=lambda f: rank[f["filter"]]),
    }


MEASURES = ("rows", "column_count", "duplicates", "missing_cells", "score")


def measures(df: pd.DataFrame) -> dict:
    """The few numbers tracked after each step."""
    p = profile(df)
    return {k: p[k] for k in MEASURES}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
