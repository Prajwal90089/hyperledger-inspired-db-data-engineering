import { useState } from "react";
import { api, post, when } from "../api";
import { Field, Form, Loading, Modal, useAction, useLoad } from "../ui";

const EVERY: [number, string][] = [[15, "Every 15 minutes"], [60, "Every hour"], [360, "Every 6 hours"], [1440, "Every day"]];
const Recipe = ({ recipes, value, onChange, label }: any) => <select aria-label={label} value={value ?? ""} onChange={(e) => onChange(e.target.value || null)}><option value="">No cleaning</option>{recipes.map((r: any) => <option key={r.id} value={r.id}>{r.name}</option>)}</select>;

/** Scheduled imports from S3, and what they brought in. Managers set them up. */
export function Imports({ p, manager }: any) {
  const { data, error, refresh } = useLoad(() => api(`/projects/${p.id}/imports`), [p.id], 5), [add, setAdd] = useState(false), [busy, run] = useAction();
  if (!data) return <Loading error={error} />;
  const edit = manager && p.status === "active";
  const change = (s: any, body: any, done: string) => run(() => api(`/imports/${s.id}`, { method: "PATCH", body }), done).then(refresh);
  return (
    <div className="stack">
      {edit && (p.connections.length ? <div><button className="btn primary" onClick={() => setAdd(true)}>New scheduled import</button></div> : <div className="notice">Connect a bucket on the S3 tab first. Then new files can be brought in automatically.</div>)}
      {data.schedules.map((s: any) => (
        <section key={s.id} className="card stack">
          <div className="row between"><div className="row"><h2>{s.name}</h2><span className={"badge " + (!s.active ? "" : s.error ? "bad" : "good")}>{!s.active ? "Paused" : s.error ? "Not working" : "On"}</span></div>
            {edit && <div className="row">{s.active && <button className="btn small" disabled={busy} onClick={() => run(() => post(`/imports/${s.id}/run`), "Checking for new files").then(refresh)}>Check now</button>}
              <button className="btn small" disabled={busy} onClick={() => change(s, { active: !s.active }, s.active ? "Paused" : "Turned on")}>{s.active ? "Pause" : "Turn on"}</button>
              <button className="btn small" disabled={busy} onClick={() => confirm(`Delete ${s.name}? Files that already came in stay.`) && run(() => api(`/imports/${s.id}`, { method: "DELETE" }), "Deleted").then(refresh)}>Delete</button></div>}</div>
          <p className="muted" style={{ overflowWrap: "anywhere" }}>{s.place}{s.name_contains && `, files with "${s.name_contains}" in the name`}</p>
          {s.error && <div className="notice bad">{s.error}</div>}
          {edit ? <div className="grid2"><Field label="How often"><select value={s.every_minutes} disabled={busy} onChange={(e) => change(s, { every_minutes: +e.target.value }, "Changed")}>{EVERY.map(([n, t]) => <option key={n} value={n}>{t}</option>)}</select></Field>
            <Field label="Clean with this recipe"><Recipe recipes={data.recipes} value={s.recipe_id} onChange={(recipe_id: any) => change(s, { recipe_id }, "Changed for files that come in from now on")} /></Field></div>
            : <p>{EVERY.find((e) => e[0] === s.every_minutes)?.[1]}. {s.recipe ? `Cleaned with ${s.recipe} when Silver unlocks a file.` : "Not cleaned automatically."}</p>}
          <p className="muted">{s.imported} {s.imported === 1 ? "file" : "files"} imported. {s.last_run_at ? `Last checked ${when(s.last_run_at)}.` : "Not checked yet."}{s.active && ` Next check ${when(s.next_run_at)}.`}</p>
        </section>
      ))}
      {!data.schedules.length && <div className="card"><p>There are no scheduled imports yet. They bring in new S3 files, encrypt them and mail the keys to Silver, without anyone having to do it.</p></div>}
      {data.files.length > 0 && <section className="card stack"><h2>Latest S3 imports</h2><div style={{ overflowX: "auto" }}><table><tbody>{data.files.map((f: any) => <tr key={f.id}><td>{f.file}{f.error && <div className="muted">{f.error}</div>}</td><td>{f.automatic ? "Automatic" : "By hand"}</td><td>{when(f.at)}</td><td><span className={"badge " + (f.status === "imported" ? "good" : "bad")}>{f.status === "imported" ? "Imported" : "Failed"}</span></td></tr>)}</tbody></table></div></section>}
      {add && <NewImport p={p} recipes={data.recipes} onClose={() => setAdd(false)} done={() => { setAdd(false); refresh(); }} />}
    </div>
  );
}

function NewImport({ p, recipes, onClose, done }: any) {
  const [f, setF] = useState<any>({ name: "", connection_id: p.connections[0].id, folder: "", name_contains: "", every_minutes: 60, recipe_id: null, include_existing: false }), [busy, run] = useAction();
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value }), c = p.connections.find((x: any) => x.id === f.connection_id);
  return (
    <Modal title="New scheduled import" onClose={onClose}>
      <Form onSubmit={async () => { if (await run(() => post(`/projects/${p.id}/imports`, f), "Scheduled. The folder can be read")) done(); }}>
        <Field label="Name"><input required maxLength={80} value={f.name} onChange={set("name")} placeholder="Daily sales" /></Field>
        <Field label="Bucket"><select value={f.connection_id} onChange={set("connection_id")}>{p.connections.map((x: any) => <option key={x.id} value={x.id}>{x.name} ({x.bucket})</option>)}</select></Field>
        <Field label="Folder" hint={c.prefix ? `Inside ${c.prefix}. Leave empty for all of it` : "Leave empty for the whole bucket"}><input value={f.folder} onChange={set("folder")} placeholder="sales/" /></Field>
        <Field label="Only files with this in the name" hint="Leave empty for every CSV and Excel file"><input value={f.name_contains} onChange={set("name_contains")} /></Field>
        <Field label="How often"><select value={f.every_minutes} onChange={(e) => setF({ ...f, every_minutes: +e.target.value })}>{EVERY.map(([n, t]) => <option key={n} value={n}>{t}</option>)}</select></Field>
        <Field label="Clean with this recipe" hint={recipes.length ? "Applied when Silver unlocks the file. Every step can be undone" : "The Silver team has not saved a recipe yet. You can choose one later"}><Recipe recipes={recipes} value={f.recipe_id} onChange={(recipe_id: any) => setF({ ...f, recipe_id })} /></Field>
        <label className="row"><input type="checkbox" checked={f.include_existing} onChange={(e) => setF({ ...f, include_existing: e.target.checked })} />Also bring in files that are already there</label>
        <button className="btn primary" disabled={busy}>{busy ? "Checking the folder…" : "Schedule"}</button>
      </Form>
    </Modal>
  );
}
