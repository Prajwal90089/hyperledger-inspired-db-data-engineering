"""Notebook kernel. Reads one JSON request per line on stdin and answers with one JSON line."""
import ast
import base64
import io
import json
import math
import os
import signal
import sys
import traceback

wire = os.fdopen(os.dup(1), "w")
os.dup2(os.open(os.devnull, os.O_WRONLY), 1)  # stray prints from C code cannot corrupt the protocol

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import seaborn as sns  # noqa: E402

MAX_TEXT, MAX_ROWS, MAX_IMAGES = 200_000, 200, 12
PALETTES = {
    "light": ("#ffffff", "#191919", "#666666", "#e4e4e4", ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]),
    "dark": ("#191919", "#efefef", "#9c9c9c", "#333333", ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"]),
}
outputs = []


def style(theme):
    bg, ink, muted, grid, colors = PALETTES.get(theme, PALETTES["light"])
    plt.rcParams.update({
        "figure.figsize": (8, 4.5), "figure.dpi": 160, "figure.facecolor": bg, "axes.facecolor": bg, "savefig.facecolor": bg, "text.color": ink,
        "axes.labelcolor": muted, "axes.titlecolor": ink, "axes.titleweight": "bold", "axes.titlelocation": "left", "axes.titlesize": 12,
        "xtick.color": muted, "ytick.color": muted, "axes.edgecolor": grid, "grid.color": grid, "grid.linewidth": 0.8, "axes.grid": True, "axes.axisbelow": True,
        "axes.spines.top": False, "axes.spines.right": False, "lines.linewidth": 2, "patch.edgecolor": bg, "legend.frameon": False, "font.size": 10,
        "axes.prop_cycle": plt.cycler(color=colors),
    })


def safe(v):
    if v is None or v is pd.NaT or (isinstance(v, (float, np.floating)) and not math.isfinite(v)):
        return None
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        return float(v)
    return None if v is pd.NA else str(v)[:300]


def display(*items):
    """Show a table, chart or value. Works like display() in Databricks."""
    for x in items:
        if isinstance(x, pd.Series):
            x = x.to_frame(x.name if x.name is not None else "value")
        if isinstance(x, pd.DataFrame):
            total, part = len(x), x.head(MAX_ROWS)
            plain = isinstance(x.index, pd.RangeIndex) and x.index.name is None
            part = part if plain else part.reset_index()
            part = part.iloc[:, :100]
            kinds = ["number" if pd.api.types.is_numeric_dtype(t) and not pd.api.types.is_bool_dtype(t) else "text" for t in part.dtypes]
            outputs.append({"type": "table", "total": total, "columns": [{"name": str(c), "kind": k} for c, k in zip(part.columns, kinds)],
                            "rows": [[safe(v) for v in r] for r in part.itertuples(index=False, name=None)]})
        elif isinstance(x, matplotlib.figure.Figure):
            figure(x)
        elif x is not None:
            outputs.append({"type": "text", "text": repr(x)[:MAX_TEXT]})


def figure(fig):
    if sum(o["type"] == "image" for o in outputs) < MAX_IMAGES:
        buf = io.BytesIO()
        fig.savefig(buf, format="png", bbox_inches="tight")
        outputs.append({"type": "image", "png": base64.b64encode(buf.getvalue()).decode()})
    plt.close(fig)


def show(*_, **__):
    for n in plt.get_fignums():
        figure(plt.figure(n))


def load():
    """The dataset as it is now in EnhanceX, including filters applied since."""
    return pd.read_parquet("/in/data.parquet")


def save(df):
    """Send a table back to EnhanceX as the next step."""
    if not isinstance(df, pd.DataFrame) or not len(df.columns):
        raise TypeError("save() needs a DataFrame with at least one column")
    df = df.reset_index(drop=True).copy()
    df.columns = [str(c) for c in df.columns]
    if df.columns.duplicated().any():
        raise ValueError("Two columns have the same name")
    for c in df.columns:
        if df[c].dtype == object:
            df[c] = df[c].map(lambda v: None if safe(v) is None else str(v))
    df.to_parquet("/out/next.parquet", index=False)
    outputs.append({"type": "saved", "rows": len(df), "columns": len(df.columns)})


class Tee(io.TextIOBase):
    def write(self, s):
        if outputs and outputs[-1]["type"] == "stream":
            if len(outputs[-1]["text"]) < MAX_TEXT:
                outputs[-1]["text"] += s
        elif s:
            outputs.append({"type": "stream", "text": s[:MAX_TEXT]})
        return len(s)


plt.show = show
signal.signal(signal.SIGINT, signal.default_int_handler)
scope = {"__name__": "__main__", "pd": pd, "np": np, "plt": plt, "sns": sns, "display": display, "load": load, "save": save}


def run(code):
    tree = ast.parse(code, "<cell>")
    last = tree.body.pop() if tree.body and isinstance(tree.body[-1], ast.Expr) else None
    exec(compile(tree, "<cell>", "exec"), scope)
    if last is not None and not code.rstrip().endswith(";"):
        value = eval(compile(ast.Expression(last.value), "<cell>", "eval"), scope)
        is_artist = isinstance(value, (matplotlib.artist.Artist, sns.axisgrid.Grid)) or (
            isinstance(value, (list, tuple, np.ndarray)) and len(value) and isinstance(np.ravel(np.asarray(value, dtype=object))[0], matplotlib.artist.Artist))
        if value is not None and not is_artist:
            display(value)
    show()


def answer(**kw):
    wire.write(json.dumps(kw) + "\n")
    wire.flush()


style("light")
scope["df"] = load()
answer(ready=True)
while True:
    try:
        line = sys.stdin.readline()
    except KeyboardInterrupt:
        continue
    if not line:
        break
    req, outputs[:] = json.loads(line), []
    ok, old = True, (sys.stdout, sys.stderr)
    sys.stdout = sys.stderr = Tee()
    try:
        style(req.get("theme"))
        run(req["code"])
    except KeyboardInterrupt:
        ok = False
        outputs.append({"type": "error", "name": "Stopped", "text": "The cell was stopped."})
    except BaseException as e:  # noqa: BLE001 - user code may raise anything, including SystemExit
        ok, tb = False, e.__traceback__
        while tb and tb.tb_frame.f_code.co_filename != "<cell>":
            tb = tb.tb_next
        outputs.append({"type": "error", "name": type(e).__name__, "text": "".join(traceback.format_exception(type(e), e, tb))[-20000:]})
    finally:
        plt.close("all")
        sys.stdout, sys.stderr = old
    answer(id=req["id"], ok=ok, outputs=outputs)
