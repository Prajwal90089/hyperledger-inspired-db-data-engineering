"""Example datasets for learning. Made up by this code, with problems placed on purpose, so no real person or company is in them.

Every experiment says what to do and what it teaches. One with a `filter` ticks itself when a matching step is applied."""
import io
import json
from functools import lru_cache

import numpy as np
import pandas as pd

ROWS = 600
CITIES = ["Pune", "Delhi", "Mumbai", "Chennai"]


def _csv(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode()


def _some(r, n: int, k: int):
    return r.choice(n, k, replace=False)


def _orders() -> bytes:
    r, n = np.random.default_rng(1), ROWS
    first, last = r.choice(["Asha", "Ravi", "Meera", "John", "Sara"], n), r.choice(["Rao", "Khan", "Iyer", "Paul"], n)
    amount = r.gamma(3, 700, n).round(0).astype(int)
    df = pd.DataFrame({
        "order_id": np.arange(5001, 5001 + n),
        "customer": [json.dumps({"forename": a, "surname": b}) for a, b in zip(first, last, strict=True)],
        "city": r.choice(["Pune", " Pune", "PUNE", "Delhi", "delhi ", "Mumbai"], n),
        "amount": [f"₹{a:,}" for a in amount],
        "order_date": (pd.Timestamp("2026-01-01") + pd.to_timedelta(r.integers(0, 180, n), "D")).strftime("%Y-%m-%d"),
        "payment": r.choice(["card", "upi", "cash", "-", "\\N"], n, p=[0.35, 0.35, 0.15, 0.08, 0.07]),
    })
    df.loc[_some(r, n, 12), "order_id"] = 5001
    return _csv(pd.concat([df, df.sample(18, random_state=1)]))


def _sensors() -> bytes:
    r, n = np.random.default_rng(2), ROWS
    hour = np.arange(n)
    df = pd.DataFrame({
        "reading_id": hour + 1, "sensor_id": r.choice(["S-01", "S-02", "S-03"], n), "reading_time": pd.Timestamp("2026-03-01") + pd.to_timedelta(hour, "h"),
        "temperature_c": (27 + 6 * np.sin(hour * 2 * np.pi / 24) + r.normal(0, 1, n)).round(1), "humidity_pct": (60 + r.normal(0, 8, n)).round(0),
        "battery_note": np.where(r.random(n) < 0.04, "low", None),
    })
    df.loc[_some(r, n, 9), "temperature_c"] = 999.0
    df.loc[_some(r, n, 6), "humidity_pct"] = 140.0
    df.loc[_some(r, n, 45), "temperature_c"] = None
    out = io.BytesIO()
    df.to_excel(out, index=False)
    return out.getvalue()


def _house_sales() -> bytes:
    r, n = np.random.default_rng(3), ROWS
    area, rooms, age = r.normal(1400, 350, n).clip(450).round(0), r.integers(1, 6, n), r.integers(0, 40, n)
    df = pd.DataFrame({
        "sale_id": np.arange(1, n + 1), "city": r.choice(["Pune", "pune", " Delhi", "Delhi", "Mumbai", "MUMBAI", "-"], n, p=[0.24, 0.06, 0.06, 0.24, 0.3, 0.06, 0.04]),
        "area_sqft": area, "rooms": rooms, "age_years": age, "price": (area * 85 + rooms * 6000 - age * 700 + r.normal(0, 12000, n)).round(0),
    })
    df.loc[_some(r, n, 50), "area_sqft"] = None
    df.loc[_some(r, n, 7), "price"] *= 25
    df.loc[_some(r, n, 30), "age_years"] = None
    return _csv(pd.concat([df, df.sample(20, random_state=3)]))


def _customers() -> bytes:
    r, n = np.random.default_rng(4), ROWS
    first, last = r.choice(["Asha", "Ravi", "Meera", "John", "Sara", "Imran"], n), r.choice(["Rao", "Khan", "Iyer", "Paul"], n)
    ids = np.arange(1, n + 1)
    df = pd.DataFrame({
        "customer_id": ids, "full_name": [f"{a} {b}" for a, b in zip(first, last, strict=True)],
        "email": [f"{a.lower()}{i}@example.com" for a, i in zip(first, ids, strict=True)], "phone": [f"98{i:08d}" for i in r.integers(0, 10**8, n)],
        "age": r.integers(18, 75, n).astype(float), "monthly_income": [f"₹{v:,}" for v in r.normal(52000, 14000, n).clip(12000).astype(int)],
        "plan": r.choice(["basic", "Basic", "premium", "PREMIUM"], n), "joined_on": (pd.Timestamp("2024-01-01") + pd.to_timedelta(r.integers(0, 700, n), "D")).strftime("%d %b %Y"),
    })
    df.loc[_some(r, n, 8), "age"] = r.choice([-1, 0, 212, 999], 8)
    df.loc[_some(r, n, 15), "email"] = "not given"
    df.loc[_some(r, n, 25), "age"] = None
    return _csv(df)


def _house_prices() -> bytes:
    r, n = np.random.default_rng(5), ROWS
    area, age, distance = r.normal(1400, 350, n).clip(450).round(0), r.integers(0, 40, n), r.gamma(3, 3, n).round(1)
    city, extra = r.choice(CITIES, n), {"Pune": 0, "Delhi": 18000, "Mumbai": 45000, "Chennai": 6000}
    price = (area * 85 - age * 900 - distance * 1500 + pd.Series(city).map(extra).to_numpy() + r.normal(0, 14000, n)).round(0)
    return _csv(pd.DataFrame({
        "listing_id": np.arange(1, n + 1), "city": city, "area_sqft": area, "area_sqm": (area * 0.0929 + r.normal(0, 0.5, n)).round(1), "rooms": (area / 380 + r.normal(0, 0.6, n)).round().clip(1).astype(int),
        "age_years": age, "distance_km": distance, "door_number": r.integers(1, 400, n), "registration_tax": (price * 0.06).round(0), "price": price,
    }))


def _churn() -> bytes:
    r, n = np.random.default_rng(6), ROWS
    months, calls, bill = r.integers(1, 60, n), r.poisson(2, n), r.normal(650, 160, n).clip(200).round(0)
    plan = r.choice(["monthly", "yearly"], n, p=[0.6, 0.4])
    chance = 1 / (1 + np.exp(-(-1.4 - 0.05 * months + 0.75 * calls + 1.1 * (plan == "monthly") + 0.001 * (bill - 650))))
    left = r.random(n) < chance
    return _csv(pd.DataFrame({
        "customer_id": np.arange(1, n + 1), "months_with_us": months, "support_calls": calls, "monthly_bill": bill, "total_billed": (months * bill).round(0),
        "plan": plan, "city": r.choice(CITIES, n), "exit_refund": np.where(left, r.integers(50, 400, n), 0), "left_company": np.where(left, "yes", "no"),
    }))


def ex(id_, title, tab, do, learn, filter_=None, params=None, code=None):
    return {"id": id_, "title": title, "tab": tab, "do": do, "learn": learn, "filter": filter_, "params": params or {}, "code": code and "df = load()  # the data as it is now\n" + code}


SAMPLES = {
    "orders": {
        "layer": 1, "name": "shop_orders_raw.csv", "title": "Shop orders", "make": _orders,
        "about": "A raw export from an online shop, just as it arrives from a client. Practise spotting what is wrong before the Silver team gets it.",
        "experiments": [
            ex("copies", "Find repeated rows", "clean", "Use Mark duplicate rows with no columns chosen.", "Exact copies often come from a file being exported twice. Marking shows how many there are without removing anything.", "flag_duplicates"),
            ex("ids", "Check that each order has its own ID", "clean", "Use Check for unique IDs on order_id, and mark the problems.", "More rows fail than there are exact copies: some different orders share the same ID. That is worth telling the client.", "check_unique", {"column": "order_id", "action": "flag"}),
            ex("blanks", "Uncover hidden blanks", "clean", "Use Find hidden blanks on payment, and watch the Missing values number at the top.", "Many systems write - or \\N for nothing. Until they are turned into real blanks, the data looks more complete than it is.", "standardise_blanks", {"columns": ["payment"]}),
            ex("nested", "Open a nested field", "clean", "Use Flatten nested fields on customer.", "Exports from apps often pack several values into one field. Opening it gives one column for each value.", "flatten", {"column": "customer"}),
            ex("cities", "See the same city written in different ways", "explore", "Draw a bar chart across city, counting rows.", "One city shows up as several bars, because of capitals and spaces. Totals by city would be wrong until Silver fixes this."),
            ex("upload", "Bring in the file like a real delivery", "", "Choose Download file at the top. In a test project where you are in Bronze, use Bring in raw data to upload it.", "The file is encrypted as it arrives, and the Silver team gets the key files. This is your real job in Bronze."),
        ],
    },
    "sensors": {
        "layer": 1, "name": "sensor_readings_raw.xlsx", "title": "Weather sensors", "make": _sensors,
        "about": "Hourly readings from three sensors in an Excel file, with some faulty values and gaps.",
        "experiments": [
            ex("fault", "Catch a faulty sensor", "clean", "Use Check a number range on temperature_c with 60 as the highest, and mark the problems.", "Devices often send 999 when they fail. It is an error code, not a temperature.", "check_range", {"column": "temperature_c", "high": 60, "action": "flag"}),
            ex("impossible", "Find impossible humidity", "clean", "Use Check a number range on humidity_pct, from 0 to 100, and mark the problems.", "A percentage cannot pass 100. Rules like this come from knowing the subject, not from statistics.", "check_range", {"column": "humidity_pct", "low": 0, "high": 100, "action": "flag"}),
            ex("empty", "Remove a column that is almost empty", "clean", "Use Remove mostly empty columns and keep the limit at 60%.", "battery_note is filled in for only a few rows. Ask what an empty value means first: here it may mean the battery was fine.", "drop_missing_columns", {"percent": 60}),
            ex("average", "See how one error moves the average", "notebook", "Run the ready-made code in the notebook.", "A handful of 999 values raises the average by many degrees, while the median hardly moves.",
               code="ok = df[df['temperature_c'] < 60]\nresult = pd.DataFrame({'all readings': df['temperature_c'].agg(['mean', 'median']), 'without faults': ok['temperature_c'].agg(['mean', 'median'])})\ndisplay(result.reset_index())"),
            ex("line", "See the pattern of a day", "explore", "Draw a line chart across reading_time, with the median of temperature_c.", "The faults appear as spikes far above everything else. Charts find problems that tables hide."),
        ],
    },
    "house_sales": {
        "layer": 2, "name": "house_sales_messy.csv", "title": "Messy house sales", "make": _house_sales,
        "about": "House sales with copies, gaps, mixed spelling and a few prices with extra digits. Practise a full clean-up.",
        "experiments": [
            ex("copies", "Remove repeated rows", "clean", "Use Remove duplicate rows with no columns chosen.", "Do this first. Copies count twice in every average and total that follows.", "remove_duplicates"),
            ex("flag", "Mark outliers before touching them", "clean", "Use Handle outliers on price, with Mark them in a new column.", "Look before you remove. A very high price can be a mansion or a typing mistake.", "outliers", {"columns": ["price"], "action": "flag"}),
            ex("cap", "Pull extreme prices in", "clean", "Undo the last step. Use Handle outliers on price again, but choose to pull values in to the nearest normal value.", "The row stays, and only the extreme number changes. This suits small datasets, where every row matters.", "outliers", {"columns": ["price"], "action": "cap"}),
            ex("remove", "Remove extreme prices", "clean", "Undo again, and choose Remove the rows. Compare the before and after charts with the last experiment.", "Removing suits clear mistakes, when you have rows to spare.", "outliers", {"columns": ["price"], "action": "remove"}),
            ex("mean", "Fill gaps with the mean", "clean", "Use Fill missing values on area_sqft with the mean.", "The gaps close, but a tall bar appears in the middle of the chart, because every gap got the same value.", "fill_missing", {"columns": ["area_sqft"], "method": "mean"}),
            ex("median", "Fill gaps with the median", "clean", "Undo, then fill area_sqft with the median.", "The median is the middle value, so extreme numbers do not move it. When unsure, it is the safer choice.", "fill_missing", {"columns": ["area_sqft"], "method": "median"}),
            ex("case", "Make city names match", "clean", "Use Make text case consistent on city, with title.", "Pune, pune and PUNE become one city. Use Remove extra spaces too, because a space also makes a different value.", "text_case", {"columns": ["city"], "case": "title"}),
            ex("before", "Does the order of steps matter?", "notebook", "Run the ready-made code in the notebook.", "Filling with the mean before removing outliers puts wrong numbers into the gaps. Handle outliers first.",
               code="d = df.copy()\nd.loc[d.sample(60, random_state=0).index, 'price'] = None\nlimit = d['price'].median() * 4\nfirst_fill = d['price'].fillna(d['price'].mean())\nclean = d['price'].where(~(d['price'] > limit))\nfirst_outliers = clean.fillna(clean.mean())\nprint('Gaps filled with, when filling first:', round(d['price'].mean()))\nprint('Gaps filled with, after outliers:    ', round(clean.mean()))\nfig, ax = plt.subplots(figsize=(8, 4))\nsns.kdeplot(first_fill[first_fill < limit], ax=ax, label='Fill first')\nsns.kdeplot(first_outliers, ax=ax, label='Outliers first')\nax.legend()\nplt.title('The order of steps changes the result')\nplt.show()"),
        ],
    },
    "customers": {
        "layer": 2, "name": "customer_list_messy.csv", "title": "Customer list", "make": _customers,
        "about": "Made-up customers with personal details, impossible ages and numbers stored as text. Practise validation and privacy.",
        "experiments": [
            ex("ages", "Remove impossible ages", "clean", "Use Check a number range on age, from 18 to 110, and remove the problems.", "-1, 212 and 999 are not ages. Missing ages are left alone, so you can decide about them separately.", "check_range", {"column": "age", "low": 18, "high": 110, "action": "remove"}),
            ex("emails", "Check email addresses", "clean", "Use Check a text pattern on email, and mark the problems.", "Text such as 'not given' fills the cell, so it does not count as missing. Only a pattern check finds it.", "check_pattern", {"column": "email", "pattern": "email", "action": "flag"}),
            ex("income", "Turn text into numbers", "clean", "Use Change data type on monthly_income, to number.", "₹45,000 is text to a computer. After converting, you can average it and chart it.", "convert_type", {"columns": ["monthly_income"], "to": "number"}),
            ex("dates", "Turn text into dates", "clean", "Use Change data type on joined_on, to date.", "Real dates sort correctly and can be grouped by month.", "convert_type", {"columns": ["joined_on"], "to": "date"}),
            ex("names", "Split full names", "clean", "Use Split a column on full_name. Type one space as the separator.", "The original column stays, so nothing is lost. Real names can have more than two parts.", "split_column", {"column": "full_name", "separator": " ", "parts": 2}),
            ex("mask", "Hide phone numbers", "clean", "Use Mask personal details on phone, keeping 2 characters.", "Analysts rarely need full phone numbers. Hide what the next team does not need.", "mask_column", {"columns": ["phone"], "visible": 2}),
            ex("groups", "Compare plans in code", "notebook", "Run the ready-made code in the notebook. Then add age to the average yourself.", "groupby answers most business questions: one line for each group, with the number you care about.",
               code="d = df.copy()\nd['income'] = pd.to_numeric(d['monthly_income'].astype(str).str.replace('[₹,]', '', regex=True))\nd['plan'] = d['plan'].str.lower()\nresult = d.groupby('plan')['income'].agg(['count', 'mean', 'median']).round(0).reset_index()\ndisplay(result)"),
        ],
    },
    "house_prices": {
        "layer": 3, "name": "house_prices_clean.csv", "title": "House prices", "make": _house_prices,
        "about": "Clean data for predicting a number: the price. Practise linear regression, with two traps to find.",
        "experiments": [
            ex("suggest", "Get column sets for a price model", "features", "Choose price as the target and Linear regression, then Suggest column sets.", "Area matters most. The score comes from rows the model never saw, so it is an honest guess at how it would do on new houses."),
            ex("leak", "Find the column that gives away the answer", "features", "Look for the warning in the same result.", "registration_tax is worked out from the price. A model using it looks perfect, and is useless for a house that has not been sold."),
            ex("overlap", "Drop a column that repeats another", "clean", "Use Remove columns on area_sqm. Then suggest sets again.", "area_sqft and area_sqm say the same thing. Together they make a linear model unstable, and a high overlap value (VIF) shows it.", "drop_columns", {"columns": ["area_sqm"]}),
            ex("fewer", "Try fewer columns", "features", "Suggest sets with 2 columns, then with 6. Compare the scores.", "After the strongest columns, each extra one adds little. A small model is easier to explain."),
            ex("cities", "Turn cities into numbers", "clean", "Use Turn categories into columns on city.", "Most models only understand numbers. Each city becomes its own 0 or 1 column.", "one_hot", {"columns": ["city"]}),
            ex("model", "Build the model yourself", "notebook", "Run the ready-made code in the notebook. Then add distance_km to the list and run it again.", "The closer the points are to the line, the better the prediction.",
               code="from sklearn.linear_model import LinearRegression\nfrom sklearn.model_selection import train_test_split\ncolumns = ['area_sqft', 'age_years']\ntrain, test = train_test_split(df, test_size=0.25, random_state=0)\nmodel = LinearRegression().fit(train[columns], train['price'])\nprint('R² on unseen houses:', round(model.score(test[columns], test['price']), 3))\nplt.scatter(test['price'], model.predict(test[columns]))\nplt.plot([test['price'].min(), test['price'].max()], [test['price'].min(), test['price'].max()], color='grey')\nplt.xlabel('Real price')\nplt.ylabel('Predicted price')\nplt.title('Predicted against real')\nplt.show()"),
        ],
    },
    "churn": {
        "layer": 3, "name": "customers_leaving_clean.csv", "title": "Customers who leave", "make": _churn,
        "about": "Clean data for predicting yes or no: will a customer leave? Practise logistic regression.",
        "experiments": [
            ex("suggest", "Get column sets for a yes or no model", "features", "Choose left_company as the target and Logistic regression, then Suggest column sets.", "The score is AUC: 0.5 is a coin toss and 1 is perfect. Support calls and time with the company matter most."),
            ex("leak", "Find the column that gives away the answer", "features", "Look for the warning in the same result.", "exit_refund is only paid after someone leaves. You would not know it in time to stop them."),
            ex("scoring", "Compare two ways of scoring", "features", "Suggest sets again with a different scoring method.", "Columns that rank high with every method are the safest choice."),
            ex("scale", "Put numbers on the same scale", "clean", "Use Scale numbers on months_with_us and monthly_bill.", "Scaling lets you compare how strongly each column counts, because they all use the same range.", "scale", {"columns": ["months_with_us", "monthly_bill"], "method": "standard"}),
            ex("groups", "See who leaves", "explore", "Draw a box chart across left_company, of support_calls.", "People who leave tend to have called support more. A good chart explains a model to a manager."),
            ex("cutoff", "Move the cut-off", "notebook", "Run the ready-made code in the notebook. Which cut-off would you choose?", "A low cut-off finds more people who will leave, but also bothers more who would have stayed. The business decides, not the model.",
               code="from sklearn.linear_model import LogisticRegression\nfrom sklearn.model_selection import train_test_split\ncolumns = ['months_with_us', 'support_calls', 'monthly_bill']\ntrain, test = train_test_split(df, test_size=0.25, random_state=0)\nmodel = LogisticRegression(max_iter=2000).fit(train[columns], train['left_company'])\nchance = model.predict_proba(test[columns])[:, 1]\nleft = (test['left_company'] == 'yes').to_numpy()\nresult = pd.DataFrame([{'cut-off': str(c), 'leavers found %': round(100 * (chance[left] >= c).mean()), 'stayers bothered %': round(100 * (chance[~left] >= c).mean())} for c in (0.2, 0.35, 0.5, 0.65)])\ndisplay(result)"),
        ],
    },
}


@lru_cache
def file_of(sample: str) -> bytes:
    return SAMPLES[sample]["make"]()


def public(sample: str) -> dict:
    x = SAMPLES[sample]
    return {"id": sample, **{k: x[k] for k in ("layer", "name", "title", "about", "experiments")}}


def finished(sample: str, steps: list) -> list[str]:
    """Experiments whose filter was applied with the settings they ask for."""
    def same(e, s):
        return s["filter"] == e["filter"] and all(
            set(v) <= set(s["params"].get(k) or []) if isinstance(v, list) else s["params"].get(k) == v for k, v in e["params"].items())

    return [e["id"] for e in SAMPLES[sample]["experiments"] if e["filter"] and any(same(e, s) for s in steps)]
