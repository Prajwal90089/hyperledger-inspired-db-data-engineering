import { autocompletion, CompletionContext } from "@codemirror/autocomplete";
import { python } from "@codemirror/lang-python";
import { Prec } from "@codemirror/state";
import { keymap } from "@codemirror/view";
import CodeMirror from "@uiw/react-codemirror";
import { useEffect, useMemo, useRef, useState } from "react";
import { api, num, post } from "../api";
import { Chart } from "../charts";
import { saveFile } from "../keys";
import { useAction, useApp } from "../ui";

type Cell = { id: number; kind: "code" | "text"; source: string; outputs?: any[]; ok?: boolean; ms?: number; n?: number };
let ids = 1;
const cell = (kind: "code" | "text", source = ""): Cell => ({ id: ids++, kind, source });

const pick = (c: any[], kind: string, i = 0) => c.filter((x) => x.kind === kind && !x.id && x.unique > 1)[i]?.name;
const SNIPPETS: [string, (c: any[]) => string][] = [
  ["Distribution", (c) => `sns.histplot(data=df, x=${JSON.stringify(pick(c, "number") ?? "column")}, bins=30)\nplt.title("Distribution")\nplt.show()`],
  ["Compare groups", (c) => `sns.boxplot(data=df, x=${JSON.stringify(pick(c, "text") ?? "group")}, y=${JSON.stringify(pick(c, "number") ?? "value")})\nplt.title("Values by group")\nplt.show()`],
  ["Relationship", (c) => `sns.scatterplot(data=df, x=${JSON.stringify(pick(c, "number") ?? "x")}, y=${JSON.stringify(pick(c, "number", 1) ?? "y")})\nplt.title("Relationship")\nplt.show()`],
  ["Correlation heatmap", () => `corr = df.select_dtypes("number").corr()\nsns.heatmap(corr, cmap="vlag_r", vmin=-1, vmax=1, annot=len(corr) < 12, fmt=".2f")\nplt.title("Correlation")\nplt.show()`],
  ["Missing values", () => `df.isna().sum().sort_values().plot.barh()\nplt.title("Missing values by column")\nplt.show()`],
  ["Summary table", () => "display(df.describe())"],
  ["Save back to EnhanceX", () => "# Sends the table back as the next step\nsave(df)"],
];

/** A table result that can also be shown as a chart, like in Databricks. */
function TableOut({ o }: { o: any }) {
  const numbers = o.columns.filter((c: any) => c.kind === "number").map((c: any) => c.name), names = o.columns.map((c: any) => c.name), main = numbers.filter((n: string) => !/(^|_)id$/i.test(n)).concat(numbers);
  const [chart, setChart] = useState(false), [kind, setKind] = useState("bar"), [x, setX] = useState(names.find((n: string) => !numbers.includes(n)) ?? names[0]), [y, setY] = useState(main.find((n: string) => n !== x) ?? numbers[0]);
  const ix = names.indexOf(x), iy = names.indexOf(y), rows = o.rows.filter((r: any[]) => r[iy] != null);
  const spec = kind === "scatter" ? { type: "scatter", title: `${y} against ${x}`, x, y, points: rows.map((r: any[]) => [r[ix], r[iy]]).filter((p: any[]) => typeof p[0] === "number") }
    : { type: kind, title: `${y} by ${x}`, x, categories: rows.slice(0, kind === "bar" ? 25 : 200).map((r: any[]) => String(r[ix] ?? "(missing)")), series: [{ name: y, values: rows.slice(0, kind === "bar" ? 25 : 200).map((r: any[]) => r[iy]) }] };
  return (
    <div className="stack" style={{ gap: 8 }}>
      <div className="row"><button className={"btn small " + (chart ? "" : "primary")} onClick={() => setChart(false)}>Table</button><button className={"btn small " + (chart ? "primary" : "")} disabled={!numbers.length} onClick={() => setChart(true)}>Chart</button>
        {chart && <>{[["Type", kind, setKind, ["bar", "line", "scatter"]], ["Across", x, setX, names], ["Up", y, setY, numbers]].map(([l, v, s, opts]: any) => <label key={l} className="row muted" style={{ gap: 5 }}>{l}<select style={{ width: "auto", padding: "3px 6px" }} value={v} onChange={(e) => s(e.target.value)}>{opts.map((n: string) => <option key={n}>{n}</option>)}</select></label>)}</>}
        <span className="muted">{o.total > o.rows.length ? `First ${o.rows.length} of ${num(o.total)} rows` : `${num(o.total)} rows`}</span></div>
      {chart ? (kind === "scatter" && !(spec as any).points.length ? <p className="muted">Choose a number column for both directions.</p> : <Chart spec={spec} />) : (
        <div className="data"><table><thead><tr>{names.map((n: string, i: number) => <th key={i}>{n}</th>)}</tr></thead><tbody>{o.rows.map((r: any[], i: number) => <tr key={i}>{r.map((v, j) => <td key={j} className={typeof v === "number" ? "n" : ""}>{v == null ? <span className="null">missing</span> : typeof v === "number" ? v.toLocaleString(undefined, { maximumFractionDigits: 4 }) : String(v)}</td>)}</tr>)}</tbody></table></div>
      )}
    </div>
  );
}

const Output = ({ o }: { o: any }) => {
  if (o.type === "image") return <div><img src={`data:image/png;base64,${o.png}`} alt="Chart made by this cell" style={{ width: 760 }} /></div>;
  if (o.type === "table") return <TableOut o={o} />;
  if (o.type === "saved") return <div className="notice good">Saved as the next step. See it under Clean.</div>;
  return <pre className={o.type === "error" ? "err" : ""}>{o.text}</pre>;
};

export function Notebook({ s, setState, ai }: { s: any; setState: (s: any) => void; ai: boolean }) {
  const { dark, toast, user } = useApp();
  const [cells, setCells] = useState<Cell[]>([]), [ready, setReady] = useState(false), [running, setRunning] = useState<number | null>(null), [saved, setSaved] = useState(""), [question, setQuestion] = useState("");
  const [busy, run] = useAction(), count = useRef(0), live = useRef<Cell[]>([]), name = `Layer ${s.layer} notebook`;
  live.current = cells;
  // Practice code stays in this browser. It is not part of any project.
  const local = s.practice && `practice-notebook:${user!.id}:${s.practice.id}`, extra = (s.practice?.experiments ?? []).filter((e: any) => e.code).flatMap((e: any) => [cell("text", `Experiment: ${e.title}`), cell("code", e.code)]);
  const fetchAll = async () => (local ? [{ name, cells: JSON.parse(localStorage.getItem(local) ?? "[]") }] : api(`/projects/${s.project.id}/notebooks`));
  const store = async (body: any) => (local ? localStorage.setItem(local, JSON.stringify(body.cells)) : api(`/projects/${s.project.id}/notebooks`, { method: "PUT", body }));
  useEffect(() => {
    fetchAll().then((list) => {
      const mine = list.find((n: any) => n.name === name);
      setCells(mine?.cells.length ? mine.cells.map((c: any) => cell(c.kind, c.source)) : [cell("text", "Your table is called df. Press Shift and Enter to run a cell."), cell("code", "df.head()"), ...(extra.length ? extra : [cell("code", SNIPPETS[0][1](s.profile.columns))])]);
      setReady(true);
    }).catch((e) => toast(e.message, "bad"));
  }, []); // eslint-disable-line
  const sources = JSON.stringify(cells.map(({ kind, source }) => ({ kind, source })));
  useEffect(() => {
    if (!ready) return;
    const t = setTimeout(() => store({ name, cells: JSON.parse(sources) }).then(() => setSaved("Code saved")).catch(() => setSaved("Code not saved")), 900);
    return () => clearTimeout(t);
  }, [sources, ready]); // eslint-disable-line

  const update = (id: number, c: Partial<Cell>) => setCells((all) => all.map((x) => (x.id === id ? { ...x, ...c } : x)));
  const exec = async (id: number) => {
    const c = live.current.find((x) => x.id === id);
    if (!c || c.kind !== "code" || !c.source.trim()) return true;
    setRunning(id);
    const t = performance.now();
    try {
      const r = await post(`/sessions/${s.id}/cells/run`, { code: c.source, theme: dark ? "dark" : "light" });
      update(id, { outputs: r.outputs, ok: r.ok, ms: performance.now() - t, n: ++count.current });
      if (r.state) setState(r.state);
      return r.ok;
    } catch (e) {
      update(id, { outputs: [{ type: "error", text: (e as Error).message }], ok: false, ms: performance.now() - t });
      return false;
    } finally {
      setRunning(null);
    }
  };
  const all = async () => { for (const c of live.current) if (!(await exec(c.id))) break; };
  const insert = (after: number, c: Cell) => setCells((l) => { const i = l.findIndex((x) => x.id === after); return [...l.slice(0, i + 1), c, ...l.slice(i + 1)]; });
  const move = (id: number, d: number) => setCells((l) => { const i = l.findIndex((x) => x.id === id), j = i + d; if (j < 0 || j >= l.length) return l; const n = [...l]; [n[i], n[j]] = [n[j], n[i]]; return n; });
  const ask = (c: Cell | null) => run(async () => {
    const error = c?.outputs?.find((o) => o.type === "error")?.name;
    const r = await post(`/sessions/${s.id}/ai/code`, { question, code: c?.source ?? "", error: error ?? "" });
    const code = /```(?:python)?\n([\s\S]*?)```/.exec(r.text)?.[1]?.trim(), note = r.text.replace(/```[\s\S]*?```/g, "").trim();
    const last = c?.id ?? live.current.at(-1)?.id ?? 0;
    if (code) insert(last, cell("code", code));
    if (note) insert(last, cell("text", note));
    setQuestion("");
  });
  const toFile = () => {
    const body = { nbformat: 4, nbformat_minor: 5, metadata: { language_info: { name: "python" } }, cells: cells.map((c) => (c.kind === "code" ? { cell_type: "code", id: `c${c.id}`, metadata: {}, execution_count: null, outputs: [], source: c.source } : { cell_type: "markdown", id: `c${c.id}`, metadata: {}, source: c.source })) };
    saveFile("enhancex-notebook.ipynb", JSON.stringify(body, null, 1));
  };
  const load = async (f?: File) => f && run(async () => {
    const n = JSON.parse(await f.text());
    if (!Array.isArray(n.cells)) throw new Error("That is not a notebook file");
    setCells(n.cells.map((c: any) => cell(c.cell_type === "code" ? "code" : "text", Array.isArray(c.source) ? c.source.join("") : c.source ?? "")));
  }, "Notebook opened");

  const cols = s.profile.columns;
  const extensions = useMemo(() => [python(), autocompletion({ override: undefined }), python().language.data.of({ autocomplete: (ctx: CompletionContext) => {
    const w = ctx.matchBefore(/[\w ]*/);
    return w && (w.from !== w.to || ctx.explicit) ? { from: w.from, options: [...cols.map((c: any) => ({ label: c.name, type: "property", detail: c.kind })), ...["df", "display", "save", "load", "pd", "np", "plt", "sns"].map((l) => ({ label: l, type: "variable" }))] } : null;
  } })], [cols]);

  if (!s.notebooks) return <div className="notice warn">Notebooks are not available on this server, because Docker is not set up.</div>;
  return (
    <div className="nb">
      <div className="nb-bar row"><button className="btn primary" disabled={running != null} onClick={all}>Run all</button>
        {running != null && <button className="btn" onClick={() => post(`/sessions/${s.id}/kernel/interrupt`)}>Stop</button>}
        <button className="btn" onClick={() => run(async () => { await post(`/sessions/${s.id}/kernel/restart`); setCells((l) => l.map((c) => ({ ...c, outputs: undefined, ok: undefined, n: undefined }))); }, "Restarted")}>Restart</button>
        <select aria-label="Insert a ready-made cell" style={{ width: "auto" }} value="" onChange={(e) => setCells((l) => [...l, cell("code", SNIPPETS[+e.target.value][1](cols))])}><option value="">Insert ready-made cell…</option>{SNIPPETS.map(([n], i) => <option key={n} value={i}>{n}</option>)}</select>
        <button className="btn" onClick={toFile}>Download .ipynb</button><label className="btn">Open .ipynb<input type="file" accept=".ipynb" hidden onChange={(e) => load(e.target.files?.[0])} /></label><span className="muted">{saved}</span></div>
      {cells.map((c) => (
        <div key={c.id} className={"cell" + (c.ok === false ? " failed" : "")}>
          <div className="cell-head">{c.kind === "code" && <button className="btn small" disabled={running != null} onClick={() => exec(c.id)}>{running === c.id ? "Running…" : "Run"}</button>}<span className="grow">{c.kind === "text" ? "Note" : c.n ? `Run ${c.n}, ${((c.ms ?? 0) / 1000).toFixed(1)}s` : "Python"}</span>
            {ai && c.kind === "code" && c.ok === false && <button className="link" disabled={busy} onClick={() => ask(c)}>Fix with Claude</button>}
            <button className="link" aria-label="Move up" onClick={() => move(c.id, -1)}>Up</button><button className="link" aria-label="Move down" onClick={() => move(c.id, 1)}>Down</button><button className="link" onClick={() => setCells((l) => l.filter((x) => x.id !== c.id))}>Delete</button></div>
          {c.kind === "code" ? <CodeMirror value={c.source} theme={dark ? "dark" : "light"} extensions={[Prec.highest(keymap.of([{ key: "Shift-Enter", run: () => { exec(c.id); return true; } }, { key: "Mod-Enter", run: () => { exec(c.id); return true; } }])), ...extensions]} basicSetup={{ foldGutter: false, highlightActiveLine: false }} onChange={(v) => update(c.id, { source: v })} />
            : <div style={{ padding: "0 12px 12px" }}><textarea aria-label="Note" rows={Math.max(1, c.source.split("\n").length)} style={{ minHeight: 38 }} value={c.source} onChange={(e) => update(c.id, { source: e.target.value })} /></div>}
          {!!c.outputs?.length && <div className="out">{c.outputs.map((o, i) => <Output key={`${c.n}-${i}`} o={o} />)}</div>}
        </div>
      ))}
      <div className="add"><button className="btn" onClick={() => setCells((l) => [...l, cell("code")])}>Add code</button><button className="btn" onClick={() => setCells((l) => [...l, cell("text")])}>Add note</button></div>
      {ai && <form className="card row" onSubmit={(e) => { e.preventDefault(); ask(null); }}><input className="grow" style={{ width: "auto" }} aria-label="Describe the code you want" placeholder="Describe the code you want, such as: plot average price by city" value={question} onChange={(e) => setQuestion(e.target.value)} required /><button className="btn primary" disabled={busy}>{busy ? "Writing…" : "Write with Claude"}</button></form>}
    </div>
  );
}
