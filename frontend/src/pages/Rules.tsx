import { useState } from "react";
import { api } from "../api";
import { Field, Form, useAction } from "../ui";

const KINDS: [string, string][] = [["business_ready", "Business Ready"], ["gold_layer", "Handoff to Gold"], ["final", "Final data"]];
const EMPTY = { applies_to: KINDS.map((k) => k[0]), min_score: null, max_missing_pct: null, min_rows: null, no_duplicates: false, no_personal_details: false, required_columns: [] };

/** The rules of a project. The manager edits them, everyone else reads them. */
export function Rules({ p, manager, refresh }: any) {
  const saved = { ...EMPTY, ...p.quality_rules }, [f, setF] = useState<any>({ ...saved, required_columns: saved.required_columns.join(", ") }), [busy, run] = useAction();
  const edit = manager && p.status === "active", on = Object.keys(p.quality_rules).length > 0;
  const number = (k: string) => ({ type: "number", value: f[k] ?? "", disabled: !edit, onChange: (e: any) => setF({ ...f, [k]: e.target.value === "" ? null : +e.target.value }) });
  const tick = (k: string, label: string) => <label className="row"><input type="checkbox" checked={f[k]} disabled={!edit} onChange={(e) => setF({ ...f, [k]: e.target.checked })} />{label}</label>;
  const send = (body: any, done: string) => run(async () => { await api(`/projects/${p.id}/quality-rules`, { method: "PUT", body }); refresh(); }, done);
  if (!on && !edit) return <div className="card"><p>This project has no quality rules.</p></div>;
  return (
    <section className="card stack" style={{ maxWidth: 720 }}>
      <div className="row between"><h2>Quality rules</h2><span className={"badge " + (on ? "good" : "")}>{on ? "On" : "Off"}</span></div>
      <p className="muted">Results that break a rule cannot be saved, so they never reach the next team or an export. Leave a field empty to skip that rule.</p>
      <Form onSubmit={() => send({ ...f, required_columns: f.required_columns.split(",") }, "Rules saved. The teams have been told")}>
        <div className="grid2">
          <Field label="Lowest quality score" hint="From 0 to 100"><input {...number("min_score")} min={0} max={100} step="any" /></Field>
          <Field label="Most missing values in a column (%)" hint="0 means no gaps at all"><input {...number("max_missing_pct")} min={0} max={100} step="any" /></Field>
          <Field label="Fewest rows" hint="Catches files that lost data"><input {...number("min_rows")} min={1} step={1} /></Field>
          <Field label="Columns that must be there" hint="Names separated by commas"><input value={f.required_columns} disabled={!edit} onChange={(e) => setF({ ...f, required_columns: e.target.value })} /></Field>
        </div>
        {tick("no_duplicates", "No duplicate rows")}
        {tick("no_personal_details", "No columns that look like personal details, unless masked")}
        <div className="stack" style={{ gap: 8 }}><b style={{ fontSize: 13 }}>Check these results</b><div className="row">{KINDS.map(([k, name]) => <label key={k} className="row"><input type="checkbox" checked={f.applies_to.includes(k)} disabled={!edit} onChange={(e) => setF({ ...f, applies_to: e.target.checked ? [...f.applies_to, k] : f.applies_to.filter((x: string) => x !== k) })} />{name}</label>)}</div></div>
        {edit && <div className="row"><button className="btn primary" disabled={busy}>Save rules</button>{on && <button type="button" className="btn" disabled={busy} onClick={() => send({}, "Rules turned off").then((ok) => ok && setF({ ...EMPTY, required_columns: "" }))}>Turn off</button>}</div>}
      </Form>
    </section>
  );
}

/** How the open data does against the rules, updated after every step. */
export function RuleChecks({ quality }: any) {
  if (!quality) return null;
  const met = quality.checks.filter((c: any) => c.ok).length, all = met === quality.checks.length;
  return (
    <section className="card stack rules"><div className="row between"><h2>Project quality rules</h2><span className={"badge " + (all ? "good" : "warn")}>{met} of {quality.checks.length} met</span></div>
      <p className="muted">Needed for: {KINDS.filter((k) => quality.applies_to.includes(k[0])).map((k) => k[1]).join(", ")}</p>
      {quality.checks.map((c: any) => <div key={c.rule} className="row between"><span className="grow">{c.rule}<br /><span className="muted">{c.now}</span></span><span className={"badge " + (c.ok ? "good" : "bad")}>{c.ok ? "✓ Met" : "✕ Not met"}</span></div>)}
    </section>
  );
}
