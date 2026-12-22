"""Filters, profiling, features and encryption. No services needed."""
import numpy as np
import pandas as pd
import pytest

from enhancex import crypto, data, features, filters


def sample():
    return pd.DataFrame({
        "id": [1, 2, 2, 3, 4], "city": [" Delhi", "\\N", "\\N", "PUNE", "pune"], "age": [30.0, None, None, 41.0, 900.0],
        "name": ['{"first": "A", "last": "B"}'] * 5, "price": ["₹1,200", "5", "5", "x", "7"],
    })


CASES = [
    ("remove_duplicates", {}, lambda o: len(o) == 4),
    ("flag_duplicates", {}, lambda o: o.is_duplicate.sum() == 2),
    ("standardise_blanks", {"columns": ["city"]}, lambda o: o.city.isna().sum() == 2),
    ("drop_missing_rows", {"columns": ["age"]}, lambda o: len(o) == 3),
    ("drop_missing_columns", {"percent": 30}, lambda o: "age" not in o),
    ("fill_missing", {"columns": ["age"], "method": "median"}, lambda o: o.age[1] == 41),
    ("fill_missing", {"columns": ["age"], "method": "mean"}, lambda o: abs(o.age[1] - 971 / 3) < 1e-9),
    ("fill_missing", {"columns": ["age"], "method": "fixed value", "value": "7"}, lambda o: o.age[1] == 7),
    ("fill_missing", {"columns": ["age"], "method": "previous value"}, lambda o: o.age[1] == 30),
    ("fill_missing", {"columns": ["city"], "method": "mode"}, lambda o: o.city.notna().all()),
    ("outliers", {"columns": ["age"], "strength": 0.5, "action": "flag"}, lambda o: list(o.age_outlier) == [False] * 4 + [True]),
    ("outliers", {"columns": ["age"], "strength": 0.5, "action": "remove"}, lambda o: len(o) == 4),
    ("outliers", {"columns": ["age"], "strength": 0.5, "action": "cap"}, lambda o: o.age.max() < 900 and len(o) == 5),
    ("outliers", {"columns": ["age"], "method": "zscore", "strength": 1, "action": "remove"}, lambda o: 900 not in set(o.age)),
    ("outliers", {"columns": ["age"], "method": "percentile", "strength": 10, "action": "cap"}, lambda o: o.age.max() < 900),
    ("convert_type", {"columns": ["price"], "to": "number"}, lambda o: o.price[0] == 1200 and np.isnan(o.price[3])),
    ("convert_type", {"columns": ["id"], "to": "text"}, lambda o: data.kind(o.id) == "text"),
    ("text_case", {"columns": ["city"], "case": "title"}, lambda o: o.city[3] == o.city[4] == "Pune"),
    ("trim_spaces", {"columns": ["city"]}, lambda o: o.city[0] == "Delhi"),
    ("replace_value", {"columns": ["city"], "find": "PUNE", "replace": "Pune"}, lambda o: o.city[3] == "Pune"),
    ("check_range", {"column": "age", "low": 0, "high": 120, "action": "remove"}, lambda o: len(o) == 4),
    ("check_pattern", {"column": "price", "pattern": "digits only", "action": "remove"}, lambda o: list(o.price) == ["5", "5", "7"]),
    ("check_unique", {"column": "id", "action": "flag"}, lambda o: o.id_unique.sum() == 3),
    ("check_unique", {"column": "id", "action": "remove repeats"}, lambda o: len(o) == 4),
    ("rename_column", {"column": "id", "name": "key"}, lambda o: "key" in o),
    ("drop_columns", {"columns": ["id"]}, lambda o: "id" not in o),
    ("split_column", {"column": "price", "separator": ",", "parts": 2}, lambda o: o.price_2[0] == "200"),
    ("merge_columns", {"columns": ["id", "city"], "separator": "-", "name": "m"}, lambda o: o.m[3] == "3-PUNE"),
    ("flatten", {"column": "name"}, lambda o: o.name_first[0] == "A" and "name" not in o),
    ("mask_column", {"columns": ["price"], "visible": 1}, lambda o: o.price[0] == "*****0"),
    ("one_hot", {"columns": ["city"]}, lambda o: o.city_PUNE.sum() == 1),
    ("scale", {"columns": ["id"], "method": "min-max"}, lambda o: o.id.max() == 1),
]


@pytest.mark.parametrize("fid,params,check", CASES, ids=[f"{c[0]}-{i}" for i, c in enumerate(CASES)])
def test_filter(fid, params, check):
    before = sample()
    after, code, _ = filters.run(fid, params, before)
    assert check(after)
    assert before.equals(sample()), "the original must not change"
    scope = {"df": sample(), "pd": pd, "json": __import__("json")}
    exec(code, scope)
    assert scope["df"].equals(after), "the shown code must do the same thing"
    assert filters.compare(before, after)["rows_after"] == len(after)


def test_every_filter_is_covered():
    assert {c[0] for c in CASES} == set(filters.FILTERS)


def test_columns_made_from_the_target_are_left_out():
    r = np.random.default_rng(1)
    df = pd.DataFrame({"area": r.normal(100, 20, 300), "city": r.choice(["a", "b"], 300)})
    df["price"] = df.area * 10 + r.normal(0, 40, 300)
    df["premium"] = np.where(df.price > 1000, "yes", "no")
    linear, logistic = features.suggest(df, "price", "linear", 3, None), features.suggest(df, "premium", "logistic", 3, None)
    assert [x["column"] for x in linear["leakage"]] == ["premium"] and [x["column"] for x in logistic["leakage"]] == ["price"]
    assert all("premium" not in s["columns"] for s in linear["sets"])


def test_removed_outliers_are_charted_for_the_chosen_column():
    df = pd.DataFrame({"a": range(50), "b": [1.0] * 25 + [2.0] * 24 + [900.0]})
    after, _, _ = filters.run("outliers", {"columns": ["b"], "action": "remove"}, df)
    assert [c["x"] for c in filters.compare(df, after, ["b"])["charts"] if c["type"] == "histogram"] == ["b"]


def test_parameters_cannot_inject_code():
    evil = "x'); import os; os.abort() #"
    out, code, _ = filters.run("replace_value", {"columns": ["city"], "find": evil, "replace": evil}, sample())
    assert out.equals(sample())
    df = sample().rename(columns={"city": evil})
    assert filters.run("trim_spaces", {"columns": [evil]}, df)[0][evil][0] == "Delhi"
    with pytest.raises(filters.FilterError):
        filters.run("trim_spaces", {"columns": ["nope"]}, sample())
    with pytest.raises(filters.FilterError):
        filters.run("remove_duplicates", {"keep": "last); evil("}, sample())


def test_profile_finds_problems():
    p = data.profile(sample())
    assert p["duplicates"] == 1 and p["missing_cells"] == 4 and p["score"] < 100
    assert {"standardise_blanks", "remove_duplicates", "trim_spaces"} <= {f["filter"] for f in p["fixes"]}
    for f in p["fixes"]:
        filters.run(f["filter"], f["params"], sample())


def test_read_formats():
    df = sample().drop(columns=["name"])
    for fmt in ("csv", "xlsx", "parquet"):
        assert len(data.read_raw(data.to_bytes(df, fmt), fmt)) == 5
    assert list(data.read_raw(b"a;b\n1;2\n", "csv").columns) == ["a", "b"]


def model_data(n=600):
    r = np.random.default_rng(1)
    a, b, noise = r.normal(size=n), r.normal(size=n), r.normal(size=n)
    y = 3 * a - 2 * b + r.normal(size=n) * 0.3
    return pd.DataFrame({"row_id": range(n), "a": a, "a_copy": a + r.normal(size=n) * 0.01, "b": b, "noise": noise,
                         "city": r.choice(["x", "y"], n), "price": y, "leak": y * 2 + 1, "sold": np.where(y > 0, "yes", "no")})


def test_linear_suggestions():
    r = features.suggest(model_data().drop(columns="sold"), "price", "linear", k=2)
    assert [x["column"] for x in r["leakage"]] == ["leak"]
    assert all("leak" not in s["columns"] for s in r["sets"])
    low = next(s for s in r["sets"] if s["name"] == "Low overlap" or "Low overlap" in s["also"])
    assert "b" in low["columns"] and len({"a", "a_copy"} & set(low["columns"])) == 1 and low["score"] > 0.95
    assert "row_id" in {s["column"] for s in r["skipped"]}


def test_logistic_suggestions():
    df = model_data().drop(columns=["price", "leak"])
    for scoring in features.METHODS["logistic"]:
        r = features.suggest(df, "sold", "logistic", k=3, scoring=scoring)
        assert r["sets"][0]["score"] > 0.95
    with pytest.raises(features.FeatureError):
        features.suggest(df, "a", "logistic")
    assert {t["column"]: t["task"] for t in features.targets(model_data())}["price"] == "linear"
    assert len(features.correlation(df)["columns"]) >= 4


@pytest.mark.parametrize("size", [0, 5, crypto.CHUNK, crypto.CHUNK + 1, 3 * crypto.CHUNK])
def test_encryption_roundtrip(tmp_path, size):
    key, body = crypto.new_key(), bytes(size)
    enc = crypto.Encryptor(tmp_path / "f", key, "d1")
    enc.update(body)
    enc.finish()
    assert b"".join(crypto.decrypt_stream(tmp_path / "f", key, "d1")) == body


def test_encryption_detects_tampering(tmp_path):
    key, body = crypto.new_key(), np.random.default_rng(0).bytes(3 * crypto.CHUNK)
    enc = crypto.Encryptor(tmp_path / "f", key, "d1")
    enc.update(body)
    enc.finish()
    raw, n = (tmp_path / "f").read_bytes(), crypto.CHUNK + 16
    flipped = bytearray(raw)
    flipped[500] ^= 1
    swapped = raw[:11] + raw[11 + n : 11 + 2 * n] + raw[11 : 11 + n] + raw[11 + 2 * n :]
    for bad in (bytes(flipped), swapped, raw[: 11 + n], raw[:-1]):
        (tmp_path / "g").write_bytes(bad)
        with pytest.raises(crypto.DecryptionError):
            list(crypto.decrypt_stream(tmp_path / "g", key, "d1"))
    for k, aad in ((crypto.new_key(), "d1"), (key, "d2")):
        with pytest.raises(crypto.DecryptionError):
            list(crypto.decrypt_stream(tmp_path / "f", k, aad))
