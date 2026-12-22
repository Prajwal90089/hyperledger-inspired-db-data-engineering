"""Correlation and feature selection for linear and logistic regression."""
import warnings

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.feature_selection import (
    RFE,
    SelectKBest,
    VarianceThreshold,
    chi2,
    f_classif,
    f_regression,
    mutual_info_classif,
    mutual_info_regression,
)
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LassoCV, LinearRegression, LogisticRegression
from sklearn.metrics import mean_absolute_error, r2_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import MinMaxScaler, OneHotEncoder, StandardScaler

from . import data

MAX_ROWS = 20_000
METHODS = {"linear": ["f_regression", "mutual_info"], "logistic": ["f_classif", "chi2", "mutual_info"]}


class FeatureError(Exception):
    pass


def _separates(groups: pd.Series, values: pd.Series) -> bool:
    """True when every group covers its own range of values with no overlap, which real causes almost never do."""
    g = values.dropna().groupby(groups).agg(["min", "max", "size"]).sort_values("min")
    return len(g) > 1 and g["size"].min() >= 5 and bool((g["max"].iloc[:-1].to_numpy() < g["min"].iloc[1:].to_numpy()).all())


def correlation(df: pd.DataFrame, method: str = "pearson") -> dict:
    cols = [c for c in df.columns if data.kind(df[c]) in ("number", "boolean") and df[c].nunique() > 1 and not _id_like(df[c], c)][:30]
    if len(cols) < 2:
        raise FeatureError("At least two number columns with different values are needed")
    m = df[cols].astype("float64").corr(method=method)
    return {"columns": cols, "matrix": [[None if pd.isna(v) else round(float(v), 3) for v in row] for row in m.to_numpy()], "method": method}


def targets(df: pd.DataFrame) -> list[dict]:
    """Columns that could be predicted, with the regression type that fits."""
    out = []
    for c in df.columns:
        s, k = df[c].dropna(), data.kind(df[c])
        n = s.nunique()
        if n < 2:
            continue
        if n <= 10 and s.value_counts().min() >= 10:
            out.append({"column": c, "task": "logistic", "why": f"{n} categories"})
        elif k == "number" and n > 20 and not _id_like(df[c], c):
            out.append({"column": c, "task": "linear", "why": "a number with many different values"})
    return out


def _id_like(s: pd.Series, name: str) -> bool:
    n = s.nunique()
    if data.kind(s) == "number":
        whole = (s.dropna() % 1 == 0).all()
        return bool(whole and n > 0.95 * len(s) and (name.lower().endswith("id") or s.dropna().is_monotonic_increasing))
    return n > 0.5 * len(s) and n > 20


def _vif(x: pd.DataFrame) -> dict[str, float]:
    if x.shape[1] < 2:
        return {c: 1.0 for c in x}
    corr = np.corrcoef(x.to_numpy(dtype=float), rowvar=False)
    v = np.diag(np.linalg.pinv(corr))
    r2_one = np.linalg.matrix_rank(corr) < len(corr)  # perfect overlap somewhere: pinv understates it
    out = {}
    for i, c in enumerate(x):
        others = np.delete(corr[i], i)
        out[c] = 999.0 if r2_one and np.abs(others).max() > 0.999 else float(min(max(v[i], 1.0), 999.0))
    return out


def _model(task, numeric, categorical):
    parts = []
    if numeric:
        parts.append(("n", make_pipeline(SimpleImputer(strategy="median"), StandardScaler()), numeric))
    if categorical:
        parts.append(("c", make_pipeline(SimpleImputer(strategy="most_frequent"), OneHotEncoder(handle_unknown="ignore")), categorical))
    return make_pipeline(ColumnTransformer(parts), LinearRegression() if task == "linear" else LogisticRegression(max_iter=1000))


def _score(task, cols, categorical, xtr, xte, ytr, yte):
    model = _model(task, [c for c in cols if c not in categorical], [c for c in cols if c in categorical])
    model.fit(xtr[cols], ytr)
    if task == "linear":
        pred = model.predict(xte[cols])
        pick = np.random.default_rng(0).permutation(len(yte))[:300]
        return {"metric": "R²", "score": round(float(r2_score(yte, pred)), 3), "error": round(float(mean_absolute_error(yte, pred)), 3),
                "points": [[float(np.asarray(yte)[i]), float(pred[i])] for i in pick]}
    prob = model.predict_proba(xte[cols])
    if prob.shape[1] == 2:
        s = roc_auc_score(yte, prob[:, 1])
    else:
        s = roc_auc_score(yte, prob, multi_class="ovr", labels=model.classes_)
    return {"metric": "AUC", "score": round(float(s), 3), "accuracy": round(float(model.score(xte[cols], yte)), 3)}


def suggest(df: pd.DataFrame, target: str, task: str, k: int = 5, scoring: str | None = None) -> dict:
    if target not in df.columns:
        raise FeatureError("Choose a target column from this dataset")
    if task not in METHODS:
        raise FeatureError("Choose linear or logistic regression")
    scoring = scoring or METHODS[task][0]
    if scoring not in METHODS[task]:
        raise FeatureError("That scoring method does not fit this type of regression")
    df = df[df[target].notna()]
    if len(df) < 50:
        raise FeatureError("At least 50 rows with a target value are needed")
    df = df.sample(MAX_ROWS, random_state=0) if len(df) > MAX_ROWS else df
    y = df[target]
    if task == "linear":
        if data.kind(y) != "number":
            raise FeatureError("Linear regression needs a number as the target")
        y = y.astype("float64")
    else:
        y = y.astype("str")
        counts = y.value_counts()
        if not 2 <= len(counts) <= 10:
            raise FeatureError("Logistic regression needs a target with 2 to 10 categories")
        if counts.min() < 5:
            raise FeatureError("Every category in the target needs at least 5 rows")

    skipped, numeric, categorical = [], [], []
    for c in df.columns.drop(target):
        kind, s = data.kind(df[c]), df[c]
        if s.isna().mean() > 0.6:
            skipped.append({"column": c, "why": "more than 60% missing"})
        elif s.nunique() < 2:
            skipped.append({"column": c, "why": "only one value"})
        elif kind == "date":
            skipped.append({"column": c, "why": "dates need converting to numbers first"})
        elif _id_like(s, c):
            skipped.append({"column": c, "why": "looks like an ID or free text"})
        elif kind == "number":
            numeric.append(c)
        elif s.nunique() <= 20:
            categorical.append(c)
        else:
            skipped.append({"column": c, "why": "too many different text values"})
    if not numeric + categorical:
        raise FeatureError("No usable columns were found")
    x = df[numeric + categorical].copy()
    x[numeric] = x[numeric].astype("float64")
    for c in categorical:
        x[c] = x[c].astype("object").where(x[c].notna(), "missing").astype(str)

    # Choose on one part and score on another, so the score is not flattered by the choice.
    xtr, xte, ytr, yte = train_test_split(x, y, test_size=0.25, random_state=0, stratify=y if task == "logistic" else None)
    med = xtr[numeric].median()
    ntr = xtr[numeric].fillna(med)
    dummies = [pd.get_dummies(xtr[c], prefix=c, dtype=float) for c in categorical]
    wide = pd.concat([ntr, *dummies], axis=1)
    owner = {**{c: c for c in numeric}, **{d: c for c, dd in zip(categorical, dummies, strict=True) for d in dd.columns}}
    owners = [owner[c] for c in wide.columns]
    constant = VarianceThreshold(0.0).fit(wide)
    wide, owners = wide.loc[:, constant.get_support()], [o for o, keep in zip(owners, constant.get_support(), strict=True) if keep]

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if scoring == "mutual_info":
            fn = mutual_info_regression if task == "linear" else mutual_info_classif
            raw = fn(wide, ytr, random_state=0)
        else:
            fn = {"f_regression": f_regression, "f_classif": f_classif, "chi2": chi2}[scoring]
            raw = SelectKBest(fn, k="all").fit(MinMaxScaler().fit_transform(wide) if scoring == "chi2" else wide, ytr).scores_
    raw = np.nan_to_num(raw, nan=0.0, posinf=1e12)
    score = pd.Series(raw, index=owners).groupby(level=0).max().sort_values(ascending=False)
    ranked, k = list(score.index), max(1, min(k, len(score)))
    vif = _vif(ntr[[c for c in numeric if c in ranked]]) if numeric else {}

    y_num = ytr if task == "linear" else pd.Series(pd.factorize(ytr)[0], index=ytr.index)
    link = {c: abs(float(np.corrcoef(ntr[c], y_num)[0, 1])) for c in numeric if ntr[c].std() > 0} if task == "linear" or ytr.nunique() == 2 else {}
    leaks = {c: f"almost identical to {target} (correlation {v:.3f}), so it may give away the answer" for c, v in link.items() if v > 0.98}
    split = [c for c in categorical if task == "linear" and _separates(xtr[c], ytr)] + [c for c in numeric if task == "logistic" and _separates(ytr, xtr[c])]
    leaks |= {c: f"able to split {target} perfectly, so it was probably worked out from it" for c in split if c not in leaks}
    corr = ntr.corr().abs() if numeric else pd.DataFrame()

    safe = [c for c in ranked if c not in leaks] or ranked
    sets = [{"name": f"Strongest {min(k, len(safe))}", "how": f"The columns with the highest {scoring} scores (Select K Best)", "columns": safe[:k]}]
    low = []
    for c in safe:
        if len(low) < k and all(c not in corr or o not in corr or corr.at[c, o] < 0.7 for o in low):
            low.append(c)
    sets.append({"name": "Low overlap", "how": "Strong columns that do not repeat each other (correlation under 0.7)", "columns": low})
    use = [i for i, o in enumerate(owners) if o in safe]
    xs, own = StandardScaler().fit_transform(wide.iloc[:, use]), [owners[i] for i in use]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if task == "linear":
            weights = np.abs(LassoCV(cv=4, random_state=0).fit(xs, ytr).coef_)
            rfe = RFE(LinearRegression(), n_features_to_select=min(k, xs.shape[1])).fit(xs, ytr)
        else:
            weights = np.abs(LogisticRegression(l1_ratio=1, solver="saga", C=0.1, max_iter=300).fit(xs, ytr).coef_).max(axis=0)
            rfe = RFE(LogisticRegression(max_iter=300), n_features_to_select=min(k, xs.shape[1])).fit(xs, ytr)
    lasso = pd.Series(weights, index=own).groupby(level=0).max().sort_values(ascending=False)
    if len(lasso[lasso > 1e-6]):
        sets.append({"name": "Lasso choice", "how": "Columns a Lasso model keeps after dropping weak ones", "columns": list(lasso[lasso > 1e-6].index[:k])})
    sets.append({"name": "Step by step (RFE)", "how": "Repeatedly removes the least useful column", "columns": list(dict.fromkeys(o for o, s in zip(own, rfe.support_, strict=True) if s))})

    seen, unique = {}, []
    for s in sets:
        key = tuple(sorted(s["columns"]))
        if key in seen:
            seen[key]["also"].append(s["name"])
            continue
        s.update(also=[], **_score(task, s["columns"], categorical, xtr, xte, ytr, yte))
        worst = max((vif.get(c, 1) for c in s["columns"]), default=1)
        s["overlap"] = "high" if worst > 10 else "some" if worst > 5 else "low"
        seen[key] = s
        unique.append(s)
    unique.sort(key=lambda s: -s["score"])
    top = float(score.max()) or 1.0
    result = {
        "target": target, "task": task, "scoring": scoring, "rows_used": len(df), "sets": unique, "skipped": skipped,
        "scores": [{"column": c, "score": round(100 * float(v) / top, 1), "vif": round(vif[c], 1) if c in vif else None,
                    "kind": "category" if c in categorical else "number"} for c, v in score.items()][:25],
        "leakage": [{"column": c, "why": why} for c, why in leaks.items()],
        "note": "Scores come from a quarter of the rows that were kept aside. They are a guide, not a guarantee.",
    }
    if task == "logistic":
        counts = y.value_counts()
        result["balance"] = [{"label": str(i), "value": int(v)} for i, v in counts.items()]
        if counts.min() / counts.max() < 0.25:
            result["warning"] = "The categories are uneven, so accuracy can look better than it is. Use AUC instead."
    return result
