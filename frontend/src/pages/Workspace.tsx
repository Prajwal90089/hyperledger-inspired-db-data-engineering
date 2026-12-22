import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, num, post } from "../api";
import { Chart, Heatmap, Spark } from "../charts";
import { Columns, Field, Form, Layer, Loading, Modal, Tabs, useAction, useApp, useLoad } from "../ui";
import { useKeys } from "./Keys";
import { Notebook } from "./Notebook";
import { downloadExample, Experiments } from "./Practice";
import { decideHandoff } from "./Project";
import { RuleChecks } from "./Rules";

export function Workspace() {
  const { id } = useParams(), go = useNavigate(), needKeys = useKeys();
  const { data: s, error, refresh, setData } = useLoad(() => api(`/sessions/${id}`), [id]);
  const ai = useLoad(() => api("/ai-settings")).data?.enabled ?? false;
  const [picked, setTab] = useState(""), [seen, setSeen] = useState(new Set(["clean"])), [save, setSave] = useState<any>(null), [busy, run] = useAction();
  if (!s) return <div className="main"><Loading error={error} />{error && <button className="btn" style={{ marginTop: 12 }} onClick={() => go("/")}>Back to my projects</button>}</div>;
  const p = s.profile, back = s.practice ? "/practice" : `/projects/${s.project.id}`, tab = picked || (s.practice ? "experiments" : "clean"), m = s.steps.map((x: any) => x.measures);
  const open = (t: string) => { setTab(t); setSeen(new Set([...seen, t])); };
  const decide = async (accept: boolean) => {
    if (!(await needKeys())) return;
    const reason = accept ? "" : prompt("What needs fixing?") ?? "";
    if (!accept && !reason.trim()) return;
    if (await run(() => decideHandoff(s.handoff, s.dataset.sha256, accept, reason), accept ? "Accepted and signed" : "Sent back")) accept ? refresh() : go(back);
  };
  const tabs: [string, string][] = [...(s.practice ? [["experiments", "Experiments"]] : []) as [string, string][], ["clean", s.layer === 3 ? "Prepare" : "Clean"], ["explore", "Explore"], ["notebook", "Notebook"], ...(s.layer === 3 ? [["features", "Choose features"]] : []) as [string, string][], ...(ai ? [["chat", "Ask Claude"]] : []) as [string, string][]];
  return (
    <div className="work">
      <header className="work-head"><button className="link" onClick={() => go(back)}>{s.project.name}</button><Layer n={s.layer} /><h1 className="grow" style={{ fontSize: 17 }}>{s.dataset.name}</h1>
        {s.handoff?.status === "pending" && <><span className="muted">Is this data good to work with?</span><button className="btn primary" disabled={busy} onClick={() => decide(true)}>Accept</button><button className="btn" disabled={busy} onClick={() => decide(false)}>Send back</button></>}
        {s.practice && <button className="btn" onClick={() => run(() => downloadExample(s.practice))}>Download file</button>}
        {!s.practice && (!s.handoff || s.handoff.status === "accepted") && <button className="btn primary" onClick={() => setSave({ columns: null, tag: "" })}>Save result</button>}
        <button className="btn" onClick={() => (!s.current || confirm(s.practice ? "Finish practising? Your steps will be cleared, and finished experiments stay ticked." : "Lock this dataset? Steps you have not saved as a result will be lost.")) && run(() => api(`/sessions/${id}`, { method: "DELETE" }), s.practice ? "Practice finished" : "Locked. The decrypted copy was wiped").then((ok) => ok && go(back))}>{s.practice ? "Finish" : "Lock"}</button></header>
      <div className="stats"><div title={Object.entries(p.score_parts).map(([k, v]) => `${k} ${v}%`).join(", ")}><span>Quality score</span><b>{p.score}</b><div className="meter"><i style={{ width: p.score + "%" }} /></div></div>
        {[["Rows", p.rows], ["Columns", p.column_count], ["Duplicate rows", p.duplicates], ["Missing values", p.missing_cells], ["Steps", s.current]].map(([k, v]) => <div key={k}><span>{k}</span><b>{num(v as number)}</b></div>)}</div>
      <Tabs items={tabs} value={tab} onChange={open} />
      {s.practice && <div className="pane" hidden={tab !== "experiments"}><Experiments s={s} setState={setData} open={open} /></div>}
      <div className="pane" hidden={tab !== "clean"}><Clean s={s} setState={setData} ai={ai} trend={m} /></div>
      {seen.has("explore") && <div className="pane" hidden={tab !== "explore"}><Explore s={s} /></div>}
      {seen.has("notebook") && <div className="pane" hidden={tab !== "notebook"}><Notebook s={s} setState={setData} ai={ai} /></div>}
      {seen.has("features") && <div className="pane" hidden={tab !== "features"}><Features s={s} ai={ai} onSave={(x: any) => {
        if (!s.practice) return setSave(x);
        const columns = p.columns.map((c: any) => c.name).filter((n: string) => !x.columns.includes(n));
        if (columns.length) run(async () => setData(await post(`/sessions/${id}/filters/apply`, { filter: "drop_columns", params: { columns } })), "Kept only the columns in this set. Undo it under Prepare");
      }} /></div>}
      {seen.has("chat") && <div className="pane" hidden={tab !== "chat"}><Chat s={s} /></div>}
      {save && <Save s={s} start={save} onClose={() => setSave(null)} />}
    </div>
  );
}

function Save({ s, start, onClose }: any) {
  const all = s.profile.columns.map((c: any) => c.name);
  const [f, setF] = useState({ category: s.layer === 3 ? "final" : "business_ready", name: s.dataset.name.replace(/\.\w+$/, ""), tag: start.tag, columns: start.columns ?? all }), [warn, setWarn] = useState("");
  const [busy, run] = useAction(), go = useNavigate();
  const broken = s.quality?.applies_to.includes(f.category) ? s.quality.checks.filter((c: any) => !c.ok) : [];
  const submit = (acknowledge: boolean) => run(async () => {
    try {
      await post(`/sessions/${s.id}/save`, { ...f, acknowledge });
    } catch (e: any) {
      if (e.status === 409 && e.message.startsWith("There are still")) return setWarn(e.message);
      throw e;
    }
    go(`/projects/${s.project.id}`);
  });
  return (
    <Modal title="Save result" onClose={onClose}>
      <Form onSubmit={() => submit(false)}>
        {s.layer === 2 && <>
          <label className="row" style={{ flexWrap: "nowrap", alignItems: "start" }}><input type="radio" checked={f.category === "business_ready"} onChange={() => setF({ ...f, category: "business_ready" })} /><span><b>Business Ready</b><br /><span className="muted">Clean data for clients, analytics and other teams. Export it to S3 once your manager approves.</span></span></label>
          <label className="row" style={{ flexWrap: "nowrap", alignItems: "start" }}><input type="radio" checked={f.category === "gold_layer"} onChange={() => setF({ ...f, category: "gold_layer" })} /><span><b>Gold Layer</b><br /><span className="muted">Outliers handled too. It is encrypted with a new key, which is mailed to the Gold team.</span></span></label></>}
        <Field label="Name"><input required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
        <Field label="Tag" hint={s.layer === 3 ? "Pick one or type your own" : undefined}><input list="tags" value={f.tag} onChange={(e) => setF({ ...f, tag: e.target.value })} /></Field><datalist id="tags"><option value="Linear Regression" /><option value="Logistic Regression" /><option value="Analytics" /></datalist>
        <div className="field" style={{ fontWeight: 600, fontSize: 13 }}>Columns to include<Columns all={all} value={f.columns} onChange={(columns) => setF({ ...f, columns })} /></div>
        {broken.length > 0 && <div className="notice warn">This data does not meet the project's quality rules yet: {broken.map((c: any) => `${c.rule} (${c.now})`).join("; ")}.</div>}
        {warn && <div className="notice warn stack"><span>{warn}. Clean them first, or save anyway.</span><div><button type="button" className="btn small" disabled={busy} onClick={() => submit(true)}>Save anyway</button></div></div>}
        <button className="btn primary" disabled={busy || !f.columns.length}>{busy ? "Encrypting…" : "Encrypt and save"}</button>
      </Form>
    </Modal>
  );
}

const OPTION: Record<string, string> = { iqr: "IQR (suits most data)", zscore: "Z-score (bell-shaped data)", percentile: "Percentile (keep a fixed middle share)", flag: "Mark them in a new column", remove: "Remove the rows", cap: "Pull them in to the nearest normal value", median: "Median (middle value)", mean: "Mean (average)", mode: "Most common value", ffill: "Value from the row above", bfill: "Value from the row below", first: "Keep the first copy", last: "Keep the last copy" };

const Effect = ({ r }: { r: any }) => (
  <>
    <p>{[r.rows_removed && `${num(r.rows_removed)} rows removed`, r.rows_changed && `${num(r.rows_changed)} rows changed`, r.columns_added.length && `new columns: ${r.columns_added.slice(0, 6).join(", ")}${r.columns_added.length > 6 ? ` and ${r.columns_added.length - 6} more` : ""}`, r.columns_removed.length && `removed columns: ${r.columns_removed.join(", ")}`].filter(Boolean).map((t: any) => t[0].toUpperCase() + t.slice(1) + ".").join(" ") || "This changes nothing in the current data."}</p>
    <div className="grid2">{r.charts.map((c: any) => <Chart key={c.title} spec={c} />)}</div>
    {r.sample.rows.length > 0 && <div><h3 style={{ marginBottom: 6 }}>{r.rows_changed || r.columns_added.length ? "Examples of changed rows" : "Rows that stay"}</h3><div className="data" style={{ maxHeight: 260 }}><table><thead><tr><th>Row</th>{r.sample.columns.map((c: string) => <th key={c}>{c}</th>)}</tr></thead><tbody>{r.sample.rows.map((x: any) => <tr key={x.row}><td className="muted">{x.row}</td>{x.cells.map((c: any, i: number) => <td key={i} className={c.changed ? "changed" : ""}>{c.changed && !r.columns_added.includes(r.sample.columns[i]) && <span className="was">{c.before === null ? "missing" : String(c.before) || "(empty)"}</span>}{c.after === null ? <span className="null">missing</span> : String(c.after)}</td>)}</tr>)}</tbody></table></div></div>}
    {r.removed_sample.rows.length > 0 && <div><h3 style={{ marginBottom: 6 }}>Examples of removed rows</h3><div className="data" style={{ maxHeight: 200 }}><table><thead><tr>{r.removed_sample.columns.map((c: string) => <th key={c}>{c}</th>)}</tr></thead><tbody>{r.removed_sample.rows.map((x: any[], i: number) => <tr key={i}>{x.map((v, j) => <td key={j}>{v === null ? <span className="null">missing</span> : String(v)}</td>)}</tr>)}</tbody></table></div></div>}
    <details><summary>Show the pandas code</summary><pre className="code">{r.code}</pre></details>
  </>
);

function Clean({ s, setState, ai, trend }: any) {
  const catalogue = useLoad(() => api("/filters")).data ?? [], recipes = useLoad(async () => (s.practice ? [] : api(`/projects/${s.project.id}/recipes`)), [s.project.id]);
  const [q, setQ] = useState(""), [on, setOn] = useState<any>(null), [params, setParams] = useState<any>({}), [preview, setPreview] = useState<any>(null), [detail, setDetail] = useState<any>(null), [tips, setTips] = useState<any[] | null>(null);
  const [busy, run] = useAction(), { toast } = useApp(), cols = s.profile.columns;
  const byId = Object.fromEntries(catalogue.map((f: any) => [f.id, f])), groups = [...new Set(catalogue.map((f: any) => f.group))] as string[];
  const choose = (id: string, given: any = {}) => {
    const f = byId[id];
    setOn(f); setPreview(null); setDetail(null);
    setParams({ ...Object.fromEntries(f.params.map((x: any) => [x.name, x.type === "columns" ? [] : x.default ?? ""])), ...given });
    if (Object.keys(given).length) look(id, given);
  };
  const look = (id: string, prm: any) => run(async () => setPreview(await post(`/sessions/${s.id}/filters/preview`, { filter: id, params: prm })));
  const apply = async (id = on.id, prm = params) => { if (await run(async () => setState(await post(`/sessions/${s.id}/filters/apply`, { filter: id, params: prm })), `${byId[id].name}: done`)) { setOn(null); setPreview(null); setTips(null); } };
  const goto = (n: number) => run(async () => { setState(await post(`/sessions/${s.id}/goto/${n}`)); setOn(null); setPreview(null); setDetail(null); });
  const show = (n: number) => run(async () => { setOn(null); setPreview(null); setDetail({ n, ...(await api(`/sessions/${s.id}/steps/${n}`)) }); });
  const set = (k: string, v: any) => { setParams({ ...params, [k]: v }); setPreview(null); };
  return (
    <div className="clean">
      <aside className="card" style={{ padding: 10 }}><input type="search" placeholder="Find a filter" aria-label="Find a filter" value={q} onChange={(e) => setQ(e.target.value)} />
        <div className="filters">{groups.map((g) => { const list = catalogue.filter((f: any) => f.group === g && (f.name + f.explain).toLowerCase().includes(q.toLowerCase())); return list.length > 0 && <div key={g} className="filters"><h3>{g}</h3>{list.map((f: any) => <button key={f.id} className={on?.id === f.id ? "on" : ""} onClick={() => choose(f.id)}>{f.name}</button>)}</div>; })}</div></aside>
      <div className="stack" style={{ minWidth: 0 }}>
        {on ? (
          <section className="card stack"><div className="row between"><h2>{on.name}</h2><button className="link" onClick={() => { setOn(null); setPreview(null); }}>Close</button></div>
            <p>{on.explain}</p>{on.example && <p className="muted">Example: {on.example}</p>}
            <Form onSubmit={() => look(on.id, params)}>
              {on.params.map((x: any) => {
                const fit = cols.filter((c: any) => !x.kind || c.kind === x.kind).map((c: any) => c.name);
                if (x.type === "columns" || x.type === "column") return <div key={x.name} className="stack" style={{ gap: 6 }}><b style={{ fontSize: 13 }}>{x.label}</b><Columns all={fit} single={x.type === "column"} value={x.type === "column" ? [params[x.name]] : params[x.name] ?? []} onChange={(v) => set(x.name, x.type === "column" ? v[0] : v)} /></div>;
                return <div key={x.name} style={{ maxWidth: 340 }}><Field label={x.label}>{x.type === "choice" ? <select value={params[x.name]} onChange={(e) => set(x.name, e.target.value)}>{x.options.map((o: string) => <option key={o} value={o}>{OPTION[o] ?? o[0].toUpperCase() + o.slice(1).replaceAll("_", " ")}</option>)}</select> : <input type={x.type === "number" ? "number" : "text"} step="any" min={x.min} max={x.max} required={x.required} value={params[x.name] ?? ""} onChange={(e) => set(x.name, e.target.value)} />}</Field></div>;
              })}
              <div className="row"><button className={"btn " + (preview ? "" : "primary")} disabled={busy}>Preview</button>{preview && <button type="button" className="btn primary" disabled={busy} onClick={() => apply()}>Apply</button>}</div>
            </Form>
            {preview && <Effect r={preview} />}
          </section>
        ) : detail ? (
          <section className="card stack"><div className="row between"><h2>Step {detail.n}: {detail.name}</h2><button className="link" onClick={() => setDetail(null)}>Close</button></div><Effect r={detail} /></section>
        ) : (
          <>
            {(s.profile.fixes.length > 0 || ai) && <section className="card"><div className="row between"><h2>Suggested fixes</h2>{ai && <button className="btn small" disabled={busy} onClick={() => run(async () => setTips((await post(`/sessions/${s.id}/ai/clean`)).suggestions))}>{busy ? "Working…" : "Ask Claude"}</button>}</div>
              {tips?.map((f, i) => <div key={"t" + i} className="fix"><div className="grow"><b>{f.name}</b><div className="muted">Claude: {f.why}</div></div><button className="btn small" onClick={() => choose(f.filter, byId[f.filter].params.some((x: any) => x.name === "columns") ? { columns: f.columns } : f.columns[0] ? { column: f.columns[0] } : {})}>Look</button></div>)}
              {s.profile.fixes.map((f: any, i: number) => <div key={i} className="fix"><div className="grow"><b>{byId[f.filter]?.name}</b><div className="muted">{f.why}</div></div><button className="btn small" disabled={busy || !byId[f.filter]} onClick={() => choose(f.filter, f.params)}>Look</button><button className="btn small primary" disabled={busy || !byId[f.filter]} onClick={() => apply(f.filter, f.params)}>Fix</button></div>)}</section>}
            <RuleChecks quality={s.quality} />
            <Health s={s} trend={trend} />
            <Grid s={s} />
          </>
        )}
      </div>
      <aside className="stack">
        <section className="card" style={{ padding: 14 }}><h2 style={{ marginBottom: 8 }}>Steps</h2><ol className="steps"><li className={s.current === 0 ? "on" : ""}><button disabled={busy} onClick={() => goto(0)}>Start<small>As received</small></button></li>
          {s.steps.map((x: any, i: number) => <li key={i} className={i + 1 === s.current ? "on" : i + 1 > s.current ? "later" : ""}><button disabled={busy} onClick={() => (i + 1 > s.current ? goto(i + 1) : show(i + 1))}>{x.name}<small>{num(x.measures.rows)} rows, quality {x.measures.score}</small></button></li>)}</ol>
          <div className="row" style={{ marginTop: 10 }}><button className="btn small" disabled={busy || !s.current} onClick={() => goto(s.current - 1)}>Undo</button><button className="btn small" disabled={busy || s.current >= s.steps.length} onClick={() => goto(s.current + 1)}>Redo</button></div></section>
        {!s.practice && <section className="card stack" style={{ padding: 14 }}><h2>Recipes</h2><p className="muted">Save these steps and use them on next month's file.</p>
          {(recipes.data ?? []).map((r: any) => <div key={r.id} className="row between"><div><b>{r.name}</b><div className="muted">{r.steps.length} steps, {r.by}</div></div><button className="btn small" disabled={busy} onClick={() => run(async () => { const r2 = await post(`/sessions/${s.id}/replay`, { recipe_id: r.id }); setState(r2); r2.skipped.length ? toast(`Skipped: ${r2.skipped.map((k: any) => `${k.name} (${k.why})`).join("; ")}`, "warn") : toast("All steps done"); })}>Use</button></div>)}
          <button className="btn small" disabled={busy || !s.current} onClick={() => { const name = prompt("Name this recipe"); if (name) run(() => post(`/sessions/${s.id}/recipes`, { name }), "Recipe saved").then(recipes.refresh); }}>Save steps as recipe</button></section>}
      </aside>
    </div>
  );
}

function Health({ s, trend }: any) {
  const gaps = s.profile.columns.filter((c: any) => c.missing + c.blanks > 0).sort((a: any, b: any) => b.missing + b.blanks - a.missing - a.blanks).slice(0, 10), pii = s.profile.columns.filter((c: any) => c.pii);
  const outliers = s.profile.columns.filter((c: any) => c.outliers).sort((a: any, b: any) => b.outliers - a.outliers).slice(0, 10);
  const steps = trend.slice(0, s.current);
  return (
    <>
      {pii.length > 0 && <div className="notice warn">These columns may hold personal details: {pii.map((c: any) => c.name).join(", ")}. Consider removing or masking them before you share the data.</div>}
      {(gaps.length > 0 || outliers.length > 0 || steps.length > 1) && <section className="card grid2">
        {steps.length > 1 && <Chart spec={{ type: "line", title: "Quality score after each step", categories: steps.map((_: any, i: number) => `Step ${i + 1}`), series: [{ name: "Quality score", values: steps.map((m: any) => m.score) }], min: Math.max(0, Math.floor(Math.min(...steps.map((m: any) => m.score)) / 5) * 5 - 5), max: 100 }} />}
        {gaps.length > 0 && <Chart spec={{ type: "bar", title: "Missing values by column", categories: gaps.map((c: any) => c.name), series: [{ name: "Missing", values: gaps.map((c: any) => c.missing + c.blanks) }] }} />}
        {outliers.length > 0 && <Chart spec={{ type: "bar", title: "Possible outliers by column", categories: outliers.map((c: any) => c.name), series: [{ name: "Values", values: outliers.map((c: any) => c.outliers) }] }} />}
      </section>}
    </>
  );
}

function Grid({ s }: any) {
  const [page, setPage] = useState(0), size = 100, { data, error } = useLoad(() => api(`/sessions/${s.id}/rows?offset=${page * size}&limit=${size}`), [s, page]);
  useEffect(() => setPage(0), [s.current]);
  if (!data) return <Loading error={error} />;
  const info = Object.fromEntries(s.profile.columns.map((c: any) => [c.name, c])), pages = Math.ceil(data.total / size);
  return (
    <section className="stack" style={{ gap: 8 }}><div className="data"><table><thead><tr>{data.columns.map((c: any) => { const i = info[c.name]; return <th key={c.name}>{c.name}<small>{c.kind}{i?.missing_pct ? `, ${i.missing_pct}% missing` : ""}</small>{i?.histogram ? <Spark counts={i.histogram.counts} /> : <small>{i ? `${num(i.unique)} different` : ""}</small>}</th>; })}</tr></thead>
      <tbody>{data.rows.map((r: any[], i: number) => <tr key={i}>{r.map((v, j) => <td key={j} className={typeof v === "number" ? "n" : ""}>{v === null ? <span className="null">missing</span> : typeof v === "number" ? v.toLocaleString(undefined, { maximumFractionDigits: 4, useGrouping: !/id$|year/i.test(data.columns[j].name) }) : String(v)}</td>)}</tr>)}</tbody></table></div>
      {pages > 1 && <div className="row"><button className="btn small" disabled={!page} onClick={() => setPage(page - 1)}>Previous</button><span className="muted">Page {page + 1} of {num(pages)}</span><button className="btn small" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Next</button></div>}</section>
  );
}

function Explore({ s }: any) {
  const cols = s.profile.columns, numbers = cols.filter((c: any) => c.kind === "number").sort((a: any, b: any) => +a.id - +b.id).map((c: any) => c.name), names = cols.map((c: any) => c.name);
  const cat = cols.find((c: any) => c.kind !== "number" && c.unique > 1 && c.unique < 40)?.name;
  const [f, setF] = useState<any>({ kind: "histogram", x: numbers[0] ?? names[0], y: numbers[1] ?? numbers[0] ?? "", agg: "count", bins: 24 }), [pinned, setPinned] = useState<any[]>([]);
  const body = { ...f, y: f.kind === "histogram" || (f.agg === "count" && ["bar", "line"].includes(f.kind)) ? null : f.y };
  const { data, error } = useLoad(() => post(`/sessions/${s.id}/chart`, body), [JSON.stringify(body), s.current]);
  const set = (k: string, v: any) => setF({ ...f, [k]: v });
  const kind = (k: string) => setF({ ...f, kind: k, x: ["bar", "box"].includes(k) ? cat ?? f.x : ["histogram", "scatter"].includes(k) && !numbers.includes(f.x) ? numbers[0] : f.x });
  const xs = ["histogram", "scatter"].includes(f.kind) ? numbers : names, needY = body.y !== null;
  const Sel = ({ label, k, opts }: any) => <Field label={label}><select value={f[k]} onChange={(e) => set(k, e.target.value)}>{opts.map((o: string) => <option key={o}>{o}</option>)}</select></Field>;
  return (
    <div className="stack" style={{ maxWidth: 1180, margin: "0 auto" }}>
      <section className="card stack"><div className="grid3" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))" }}>
        <Field label="Chart"><select value={f.kind} onChange={(e) => kind(e.target.value)}>{[["histogram", "Distribution"], ["bar", "Bars"], ["line", "Line"], ["scatter", "Scatter"], ["box", "Box plot"]].map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
        {Sel({ label: f.kind === "box" || f.kind === "bar" ? "Group by" : "Across", k: "x", opts: xs })}
        {["bar", "line"].includes(f.kind) && Sel({ label: "Show", k: "agg", opts: ["count", "sum", "mean", "median", "min", "max"] })}
        {needY && Sel({ label: "Of", k: "y", opts: numbers })}
        {f.kind === "histogram" && <Field label={`Bars: ${f.bins}`}><input type="range" min={5} max={80} value={f.bins} onChange={(e) => set("bins", +e.target.value)} /></Field>}</div>
        {error ? <div className="notice warn">{error}</div> : data ? <Chart spec={data} /> : <Loading />}
        <div><button className="btn small" disabled={!data || !!error} onClick={() => setPinned([data, ...pinned])}>Keep this chart below</button></div></section>
      {pinned.length > 0 && <div className="grid2">{pinned.map((c, i) => <section key={pinned.length - i} className="card stack"><Chart spec={c} /><div><button className="link" onClick={() => setPinned(pinned.filter((_, j) => j !== i))}>Remove</button></div></section>)}</div>}
    </div>
  );
}

function Features({ s, ai, onSave }: any) {
  const [method, setMethod] = useState("pearson"), o = useLoad(() => api(`/sessions/${s.id}/features?method=${method}`), [s.current, method]);
  const [f, setF] = useState<any>({ target: "", task: "linear", k: 5, scoring: "f_regression" }), [r, setR] = useState<any>(null), [say, setSay] = useState(""), [busy, run] = useAction();
  useEffect(() => { setR(null); setSay(""); }, [s.current]);
  if (!o.data) return <Loading error={o.error} />;
  const { correlation: c, targets, methods } = o.data;
  const task = (t: string, target = f.target) => setF({ ...f, task: t, target, scoring: methods[t][0] });
  return (
    <div className="stack" style={{ maxWidth: 1180, margin: "0 auto" }}>
      <div className="grid2">
        <section className="card stack"><h2>What do you want to predict?</h2>
          <div className="stack" style={{ gap: 6 }}>{targets.slice(0, 8).map((t: any) => <label key={t.column} className="row"><input type="radio" name="target" checked={f.target === t.column} onChange={() => task(t.task, t.column)} /><b>{t.column}</b><span className="muted">{t.why}, suits {t.task} regression</span></label>)}</div>
          <Form onSubmit={() => run(async () => { setSay(""); setR(await post(`/sessions/${s.id}/features/suggest`, f)); })}>
            <div className="grid2" style={{ gridTemplateColumns: "1fr 1fr" }}>
              <Field label="Target column"><select required value={f.target} onChange={(e) => task(targets.find((t: any) => t.column === e.target.value)?.task ?? f.task, e.target.value)}><option value="">Choose…</option>{s.profile.columns.map((x: any) => <option key={x.name}>{x.name}</option>)}</select></Field>
              <Field label="Type"><select value={f.task} onChange={(e) => task(e.target.value)}><option value="linear">Linear (predict a number)</option><option value="logistic">Logistic (predict a category)</option></select></Field>
              <Field label="Score columns with"><select value={f.scoring} onChange={(e) => setF({ ...f, scoring: e.target.value })}>{methods[f.task].map((m: string) => <option key={m}>{m}</option>)}</select></Field>
              <Field label="Columns to choose"><input type="number" min={1} max={20} value={f.k} onChange={(e) => setF({ ...f, k: +e.target.value })} /></Field></div>
            <div><button className="btn primary" disabled={busy || !f.target}>{busy ? "Working…" : "Suggest column sets"}</button></div></Form></section>
        <section className="card stack">{c ? <><Heatmap columns={c.columns} matrix={c.matrix} title="How number columns relate" /><div className="row"><span className="muted">Method</span><select aria-label="Correlation method" style={{ width: "auto" }} value={method} onChange={(e) => setMethod(e.target.value)}><option value="pearson">Pearson (straight-line links)</option><option value="spearman">Spearman (any steady rise or fall)</option></select></div></> : <p className="muted">At least two number columns are needed for a correlation map.</p>}</section>
      </div>
      {r && <>
        {r.leakage.map((l: any) => <div key={l.column} className="notice warn"><b>{l.column}</b> was left out: it is {l.why}.</div>)}{r.warning && <div className="notice warn">{r.warning}</div>}
        <div className="grid2" style={{ alignItems: "start" }}>{r.sets.map((x: any, i: number) => (
          <section key={x.name} className="card stack"><div className="row between"><h2>{x.name}</h2>{i === 0 && <span className="badge good">Best score</span>}</div><p className="muted">{x.how}{x.also.length > 0 && `. Same result from: ${x.also.join(", ")}`}</p>
            <div className="row">{x.columns.map((n: string) => <span key={n} className="badge">{n}</span>)}</div>
            <div className="row" style={{ gap: 26 }}><div><span className="muted">{x.metric}</span><div style={{ fontSize: 22, fontWeight: 700 }}>{x.score}</div></div>{x.error != null && <div><span className="muted">Average error</span><div style={{ fontSize: 22, fontWeight: 700 }}>{num(x.error)}</div></div>}{x.accuracy != null && <div><span className="muted">Accuracy</span><div style={{ fontSize: 22, fontWeight: 700 }}>{(100 * x.accuracy).toFixed(0)}%</div></div>}<div><span className="muted">Overlap</span><div style={{ fontSize: 22, fontWeight: 700 }}>{x.overlap[0].toUpperCase() + x.overlap.slice(1)}</div></div></div>
            {i === 0 && x.points && <Chart spec={{ type: "scatter", title: "Predicted against actual", x: "Actual", y: "Predicted", points: x.points, diagonal: true, note: "Closer to the dashed line is better." }} />}
            <div><button className="btn primary" disabled={!!s.handoff && s.handoff.status !== "accepted"} onClick={() => onSave({ columns: [...x.columns, r.target], tag: r.task === "linear" ? "Linear Regression" : "Logistic Regression" })}>Use this set</button></div></section>
        ))}</div>
        <div className="grid2"><section className="card stack"><Chart spec={{ type: "bar", title: `Strength of link with ${r.target} (${r.scoring}, best = 100)`, categories: r.scores.slice(0, 15).map((x: any) => x.column), series: [{ name: "Score", values: r.scores.slice(0, 15).map((x: any) => x.score) }] }} /></section>
          <section className="card stack">{r.scores.some((x: any) => x.vif) && <Chart spec={{ type: "bar", title: "Overlap with other columns (VIF)", note: "Above 5 means a column partly repeats others. Above 10 is a problem.", categories: r.scores.filter((x: any) => x.vif).slice(0, 15).map((x: any) => x.column), series: [{ name: "VIF", values: r.scores.filter((x: any) => x.vif).slice(0, 15).map((x: any) => x.vif) }] }} />}{r.balance && <Chart spec={{ type: "bar", title: `Rows in each ${r.target} category`, categories: r.balance.map((x: any) => x.label), series: [{ name: "Rows", values: r.balance.map((x: any) => x.value) }] }} />}</section></div>
        {r.skipped.length > 0 && <details><summary>{r.skipped.length} columns were not used</summary>{r.skipped.map((x: any) => <p key={x.column} className="muted">{x.column}: {x.why}</p>)}</details>}
        <p className="muted">{r.note}</p>
        {ai && <section className="card stack"><div className="row between"><h2>What does this mean?</h2><button className="btn small" disabled={busy} onClick={() => run(async () => setSay((await post(`/sessions/${s.id}/ai/features`, { result: { target: r.target, task: r.task, sets: r.sets.map(({ columns, score, metric, overlap }: any) => ({ columns, score, metric, overlap })) } })).text))}>Explain with Claude</button></div>{say && <p style={{ whiteSpace: "pre-wrap" }}>{say}</p>}</section>}
      </>}
    </div>
  );
}

function Chat({ s }: any) {
  const [turns, setTurns] = useState<{ role: string; content: string }[]>([]), [q, setQ] = useState(""), [busy, run] = useAction();
  return (
    <div className="chat"><p className="muted">Claude sees column names, types and statistics, but never your rows. Please do not type data into your question.</p>
      {turns.map((t, i) => <div key={i} className={"bubble" + (t.role === "user" ? " me" : "")}>{t.content}</div>)}
      <form className="row" onSubmit={(e) => { e.preventDefault(); run(async () => { const r = await post(`/sessions/${s.id}/ai/chat`, { question: q, history: turns.slice(-10) }); setTurns([...turns, { role: "user", content: q }, { role: "assistant", content: r.text }]); setQ(""); }); }}>
        <input className="grow" style={{ width: "auto" }} aria-label="Your question" placeholder="Which columns should I clean first?" required value={q} onChange={(e) => setQ(e.target.value)} /><button className="btn primary" disabled={busy}>{busy ? "Thinking…" : "Ask"}</button></form></div>
  );
}
