import { useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, LAYERS, post, size, when } from "../api";
import { openKeyFile, saveFile, sign } from "../keys";
import { Field, Form, Layer, Loading, Modal, Status, Tabs, useAction, useApp, useLoad } from "../ui";
import { useKeys } from "./Keys";
import { Flow } from "./Projects";
import { Imports } from "./Imports";
import { Rules } from "./Rules";

const CATEGORY: Record<string, string> = { raw: "Raw data", business_ready: "Business Ready", gold_layer: "For Gold", final: "Final" };

export async function decideHandoff(h: { id: string }, sha: string, accept: boolean, reason = "") {
  const signature = await sign(`enhancex:v1:handoff:${h.id}:${accept ? "accept" : "reject"}:${sha}:${reason}`);
  await post(`/handoffs/${h.id}/decide`, { accept, reason, signature });
}

export function Project() {
  const { id } = useParams(), { user } = useApp();
  const p = useLoad(() => api(`/projects/${id}`), [id], 15), ds = useLoad(() => api(`/projects/${id}/datasets`), [id], 15);
  const [tab, setTab] = useState("data");
  if (!p.data || !ds.data) return <Loading error={p.error || ds.error} />;
  const refresh = () => { p.refresh(); ds.refresh(); }, manager = user!.role === "manager";
  const tabs: [string, string][] = [["data", "Datasets"], ...(manager ? [["approve", "Approvals"]] : user!.role === "employee" ? [["exports", "My exports"]] : []) as [string, string][], ["teams", "Teams"], ["rules", "Quality rules"], ["imports", "Imports"], ["trace", "Data trail"], ["ledger", "Blockchain"], ...(manager ? [["s3", "S3"]] : []) as [string, string][]];
  return (
    <div className="page">
      <div className="row between"><div><h1>{p.data.name}</h1><p className="muted">{p.data.purpose || `Managed by ${p.data.manager}`}</p></div><div className="row">{p.data.my_layer && <Layer n={p.data.my_layer} />}{p.data.status === "completed" && <Status value="completed" />}</div></div>
      <Flow progress={p.data.progress} />
      <Tabs items={tabs} value={tab} onChange={setTab} />
      {tab === "data" && <Datasets p={p.data} list={ds.data} refresh={refresh} />}
      {tab === "approve" && <Approvals id={id!} list={ds.data} refresh={refresh} p={p.data} />}
      {tab === "exports" && <Exports id={id!} />}
      {tab === "teams" && <Teams p={p.data} manager={manager} refresh={refresh} />}
      {tab === "rules" && <Rules p={p.data} manager={manager} refresh={refresh} />}
      {tab === "imports" && <Imports p={p.data} manager={manager} />}
      {tab === "trace" && <Trail list={ds.data} />}
      {tab === "ledger" && <Ledger id={id!} />}
      {tab === "s3" && <Connections p={p.data} refresh={refresh} />}
    </div>
  );
}

function Datasets({ p, list, refresh }: any) {
  const { user, toast } = useApp(), needKeys = useKeys(), go = useNavigate();
  const [unlock, setUnlock] = useState<any>(null), [report, setReport] = useState<any>(null), [kind, setKind] = useState("lost"), [reason, setReason] = useState(""), [out, setOut] = useState<any>(null), [bring, setBring] = useState(false);
  const [busy, run] = useAction(), my = p.my_layer, active = p.status === "active";
  const canOpen = (d: any) => active && user!.role === "employee" && d.key.mine && (d.handoff ? d.handoff.to_layer === my && d.handoff.status !== "rejected" : d.own);
  const pick = async (f?: File) => {
    if (!f) return;
    const text = await f.text();
    run(async () => { const r = await post(`/datasets/${unlock.id}/unlock`, { key: await openKeyFile(text, unlock.id) }); if (r.recipe) r.skipped.length ? toast(`${r.recipe} was applied, except: ${r.skipped.map((k: any) => `${k.name} (${k.why})`).join("; ")}`, "warn") : toast(`${r.recipe} was applied. You can undo any step`); go(`/work/${r.session_id}`); });
  };
  return (
    <div className="stack">
      {my === 1 && active && <div><button className="btn primary" onClick={() => setBring(true)}>Bring in raw data</button></div>}
      {list.map((d: any) => (
        <section key={d.id} className="card row between">
          <div className="grow"><div className="row"><Layer n={d.layer} /><b>{d.name}</b><span className="badge">{d.tag || CATEGORY[d.category]}</span>{d.summary?.rules_passed > 0 && <span className="badge good">Quality rules met</span>}{d.version === "previous" && <span className="badge">Previous version</span>}{d.handoff && <span className="muted">{LAYERS[d.handoff.to_layer]} team:</span>}{d.handoff && <Status value={d.handoff.status} />}</div>
            <p className="muted">{d.automatic ? "Automatic import" : d.created_by}, {when(d.created_at)}, {size(d.size)}{d.summary && `, ${d.summary.rows.toLocaleString()} rows, quality ${d.summary.score}`}</p>{d.handoff?.status === "rejected" && <p>Sent back by {d.handoff.by}: {d.handoff.reason}</p>}</div>
          <div className="row">
            {canOpen(d) && <button className="btn primary" onClick={async () => { if (await needKeys()) setUnlock(d); }}>Unlock</button>}
            {canOpen(d) && <button className="btn" onClick={() => setReport(d)}>Key problem</button>}
            {active && my === d.layer && ["business_ready", "final"].includes(d.category) && <button className="btn" onClick={() => setOut({ d, destination: p.connections.length ? "s3" : "download", connection_id: p.connections[0]?.id, format: "csv" })}>Export</button>}
          </div>
        </section>
      ))}
      {!list.length && <div className="card"><p>{my === 1 ? "Bring in the first raw file to start the project." : "Nothing here yet. The Bronze team brings in the first file."}</p></div>}
      {bring && <Bring p={p} onClose={() => setBring(false)} done={() => { setBring(false); refresh(); }} />}
      {unlock && <Modal title={`Unlock ${unlock.name}`} onClose={() => setUnlock(null)}>
        <p>Choose the key file that was mailed to you. It is opened on this device with your own security key.</p>
        <Field label="Key file" hint={`Its name ends in ${unlock.id.slice(0, 8)}.json`}><input type="file" accept=".json" disabled={busy} onChange={(e) => pick(e.target.files?.[0])} /></Field>
        {busy && <p className="muted">Unlocking…</p>}{!unlock.key.sent && <div className="notice warn">Your key file is still on its way.</div>}
      </Modal>}
      {report && <Modal title="Report a key problem" onClose={() => setReport(null)}>
        <Form onSubmit={async () => { if (await run(() => post(`/datasets/${report.id}/recovery-requests`, { kind, reason }), "Your manager has been told")) setReport(null); }}>
          <label className="row"><input type="radio" checked={kind === "lost"} onChange={() => setKind("lost")} />I lost it. Send me a new key file</label>
          <label className="row"><input type="radio" checked={kind === "stolen"} onChange={() => setKind("stolen")} />Someone else may have it. Replace the key for everyone</label>
          <Field label="What happened?"><textarea value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
          <button className="btn primary" disabled={busy}>Send to manager</button>
        </Form></Modal>}
      {out && <Modal title={`Export ${out.d.name}`} onClose={() => setOut(null)}>
        <Form onSubmit={async () => { if (await run(() => post(`/datasets/${out.d.id}/exports`, { destination: out.destination, connection_id: out.destination === "s3" ? out.connection_id : null, format: out.format }), "Sent to your manager for approval")) setOut(null); }}>
          <Field label="Where to"><select value={out.destination} onChange={(e) => setOut({ ...out, destination: e.target.value })}>{p.connections.length > 0 && <option value="s3">AWS S3</option>}<option value="download">Download to this computer</option></select></Field>
          {out.destination === "s3" && <Field label="Connection"><select value={out.connection_id} onChange={(e) => setOut({ ...out, connection_id: e.target.value })}>{p.connections.map((c: any) => <option key={c.id} value={c.id}>{c.name} ({c.bucket})</option>)}</select></Field>}
          <Field label="File type"><select value={out.format} onChange={(e) => setOut({ ...out, format: e.target.value })}><option value="csv">CSV</option><option value="xlsx">Excel</option><option value="parquet">Parquet</option></select></Field>
          <p className="muted">The exported file is no longer encrypted by EnhanceX, so your manager must approve it.</p>
          <button className="btn primary" disabled={busy}>Ask for approval</button>
        </Form></Modal>}
    </div>
  );
}

function Bring({ p, onClose, done }: any) {
  const [conn, setConn] = useState(p.connections[0]?.id ?? ""), [pct, setPct] = useState<number | null>(null), input = useRef<HTMLInputElement>(null);
  const files = useLoad(() => (conn ? api(`/s3-connections/${conn}/files`) : Promise.resolve(null)), [conn]);
  const [busy, run] = useAction(), said = "Encrypted, and the key files are on their way to the Silver team";
  const upload = (f?: File) => f && run(() => new Promise<void>((ok, fail) => {
    const x = new XMLHttpRequest(); // fetch cannot report upload progress
    x.open("POST", `/api/v1/projects/${p.id}/datasets/upload?filename=${encodeURIComponent(f.name)}`);
    x.setRequestHeader("X-EnhanceX", "1");
    x.upload.onprogress = (e) => setPct(Math.round((100 * e.loaded) / e.total));
    x.onload = () => { if (x.status === 201) ok(); else { let m = `The upload failed (${x.status})`; try { m = JSON.parse(x.responseText).detail; } catch { /* keep the default */ } fail(new Error(m)); } };
    x.onerror = () => fail(new Error("The upload was interrupted"));
    x.send(f);
  }), said).then((good) => (good ? done() : (setPct(null), input.current && (input.current.value = ""))));
  return (
    <Modal title="Bring in raw data" onClose={onClose} wide>
      <Field label="Upload a CSV or Excel file" hint="It is encrypted as it arrives."><input ref={input} type="file" accept=".csv,.xlsx" disabled={busy} onChange={(e) => upload(e.target.files?.[0])} /></Field>
      {pct != null && <div><div className="meter" style={{ width: "100%" }}><i style={{ width: pct + "%" }} /></div><p className="muted">{pct < 100 ? `${pct}% uploaded` : "Encrypting and sending keys…"}</p></div>}
      <h3>Or choose a file from S3</h3>
      {p.connections.length ? (
        <>
          <select aria-label="S3 connection" value={conn} onChange={(e) => setConn(e.target.value)}>{p.connections.map((c: any) => <option key={c.id} value={c.id}>{c.name} ({c.bucket}/{c.prefix})</option>)}</select>
          {!files.data ? <Loading error={files.error} /> : <div className="scroll" style={{ maxHeight: 280 }}><table><tbody>{files.data.files.map((f: any) => <tr key={f.key}><td>{f.key}</td><td>{size(f.size)}</td><td><button className="btn small" disabled={busy} onClick={async () => { if (await run(() => post(`/projects/${p.id}/datasets/import`, { connection_id: conn, key: f.key }), said)) done(); }}>Import</button></td></tr>)}</tbody></table>{!files.data.files.length && <p className="muted">There are no CSV or Excel files here.</p>}</div>}
        </>
      ) : <p className="muted">Your manager has not connected S3 to this project yet.</p>}
    </Modal>
  );
}

function Approvals({ id, list, refresh, p }: any) {
  const { data, error, refresh: again } = useLoad(() => api(`/projects/${id}/approvals`), [id]);
  const needKeys = useKeys(), [busy, run] = useAction(), [ai, setAi] = useState("");
  const settings = useLoad(() => api("/ai-settings"));
  if (!data) return <Loading error={error} />;
  const after = () => { again(); refresh(); };
  const decide = async (e: any, accept: boolean) => {
    if (!(await needKeys())) return;
    const reason = accept ? "" : prompt("Why are you refusing this export?") ?? "";
    if (!accept && !reason) return;
    const sha = list.find((d: any) => d.id === e.dataset_id)?.sha256;
    await run(async () => {
      const r = await post(`/exports/${e.id}/decide`, { accept, reason, signature: await sign(`enhancex:v1:export:${e.id}:${accept ? "accept" : "reject"}:${sha}:${reason}`) });
      if (r.status === "failed") throw new Error(r.error);
    }, accept ? "Approved" : "Refused");
    after();
  };
  const recover = (r: any, approve: boolean) => run(() => post(`/recovery-requests/${r.id}/decide`, { approve }), approve ? "Done. New key files are on their way" : "Refused").then(after);
  const waiting = data.exports.filter((e: any) => ["pending", "failed"].includes(e.status)).length + data.recoveries.filter((r: any) => r.status === "pending").length;
  return (
    <div className="stack">
      {settings.data?.enabled && <section className="card stack"><div className="row between"><h2>Progress summary</h2><button className="btn small" disabled={busy} onClick={() => run(async () => setAi((await post(`/projects/${id}/ai/summary`)).text))}>Ask Claude</button></div>{ai && <p style={{ whiteSpace: "pre-wrap" }}>{ai}</p>}</section>}
      {!waiting && <div className="notice good">Nothing is waiting for you.</div>}
      <section className="card stack"><h2>Exports</h2>{data.exports.map((e: any) => (
        <div key={e.id} className="row between"><div><b>{e.dataset}</b> <Layer n={e.layer} /><p className="muted">{e.by} wants to {e.destination === "s3" ? "send it to S3" : "download it"} as {e.file_name}, {when(e.created_at)}</p>{e.error && <p>{e.error}</p>}</div>
          {["pending", "failed"].includes(e.status) ? <div className="row">{e.status === "failed" && <Status value="failed" />}<button className="btn primary small" disabled={busy} onClick={() => decide(e, true)}>{e.status === "failed" ? "Try again" : "Approve"}</button>{e.status === "pending" && <button className="btn small" disabled={busy} onClick={() => decide(e, false)}>Refuse</button>}</div> : <Status value={e.status} />}</div>
      ))}{!data.exports.length && <p className="muted">No export requests.</p>}</section>
      <section className="card stack"><h2>Key problems</h2>{data.recoveries.map((r: any) => (
        <div key={r.id} className="row between"><div><b>{r.dataset}</b><p className="muted">{r.by} reported a {r.kind} key file, {when(r.created_at)}{r.reason && `: ${r.reason}`}</p></div>
          {r.status === "pending" ? <div className="row"><button className="btn primary small" disabled={busy} onClick={() => recover(r, true)}>{r.kind === "stolen" ? "Replace key" : "Send new key file"}</button><button className="btn small" disabled={busy} onClick={() => recover(r, false)}>Refuse</button></div> : <Status value={r.status} />}</div>
      ))}{!data.recoveries.length && <p className="muted">No key problems.</p>}</section>
      {p.status === "active" && <div><button className="btn" disabled={busy} onClick={() => confirm("Complete this project? Nobody will be able to change its data afterwards.") && run(() => post(`/projects/${id}/complete`), "Project completed").then(after)}>Complete project</button></div>}
    </div>
  );
}

function Exports({ id }: { id: string }) {
  const { data, error, refresh } = useLoad(() => api(`/projects/${id}/exports`), [id], 15);
  const [busy, run] = useAction();
  if (!data) return <Loading error={error} />;
  const get = (e: any) => run(async () => {
    const r = await fetch(`/api/v1/exports/${e.id}/download`);
    if (!r.ok) throw new Error((await r.json()).detail);
    saveFile(e.file_name, await r.blob(), "application/octet-stream");
  }).then(refresh);
  return <section className="card stack">{data.map((e: any) => <div key={e.id} className="row between"><div><b>{e.file_name}</b><p className="muted">{e.destination === "s3" ? "To S3" : "Download"}, {when(e.created_at)}{(e.reason || e.error) && `: ${e.reason || e.error}`}</p></div><div className="row"><Status value={e.status} />{e.destination === "download" && ["approved", "completed"].includes(e.status) && <button className="btn small primary" disabled={busy} onClick={() => get(e)}>Download</button>}</div></div>)}{!data.length && <p className="muted">You have not asked for any exports.</p>}</section>;
}

function Teams({ p, manager, refresh }: any) {
  const people = useLoad(() => (manager ? api("/users") : Promise.resolve([])), [manager]);
  const [busy, run] = useAction(), taken = new Set(p.teams.flatMap((t: any) => t.members.map((m: any) => m.id)));
  const free = (people.data ?? []).filter((u: any) => !taken.has(u.id));
  return (
    <div className="grid3">{p.teams.map((t: any) => (
      <section key={t.id} className="card stack"><Layer n={t.layer} />{t.members.map((m: any) => (
        <div key={m.id} className="row between"><div>{m.name}{!m.has_keys && <p className="muted">No security keys yet</p>}</div>{manager && t.members.length > 1 && <button className="link" disabled={busy} onClick={() => confirm(`Remove ${m.name}? Keys they could use will be replaced.`) && run(() => api(`/teams/${t.id}/members/${m.id}`, { method: "DELETE" }), "Removed, and their keys were replaced").then(refresh)}>Remove</button>}</div>
      ))}{manager && free.length > 0 && p.status === "active" && <select aria-label={`Add to the ${t.name}`} value="" disabled={busy} onChange={(e) => run(() => post(`/teams/${t.id}/members`, { user_id: e.target.value }), "Added").then(refresh)}><option value="">Add a person…</option>{free.map((u: any) => <option key={u.id} value={u.id}>{u.name}</option>)}</select>}</section>
    ))}</div>
  );
}

/** Where every dataset came from, drawn as three layers. */
function Trail({ list }: { list: any[] }) {
  if (!list.length) return <p className="muted">The trail appears once data comes in.</p>;
  const W = 230, H = 54, GAP = 100, cols = [1, 2, 3].map((l) => list.filter((d) => d.layer === l).reverse());
  const pos = Object.fromEntries(cols.flatMap((c, i) => c.map((d, j) => [d.id, { x: i * (W + GAP), y: 34 + j * (H + 16) }])));
  return (
    <section className="card lineage"><svg width={3 * W + 2 * GAP} height={50 + Math.max(...cols.map((c) => c.length)) * (H + 16)} style={{ font: "inherit" }}>
      {cols.map((_, i) => <text key={i} x={i * (W + GAP)} y={16} fill="var(--muted)" fontWeight={600}>{LAYERS[i + 1]}</text>)}
      {list.filter((d) => d.parent_id && pos[d.parent_id]).map((d) => { const a = pos[d.parent_id], b = pos[d.id], x = a.x + W, m = (x + b.x) / 2; return <path key={d.id} d={`M${x} ${a.y + H / 2}C${m} ${a.y + H / 2} ${m} ${b.y + H / 2} ${b.x} ${b.y + H / 2}`} fill="none" stroke="var(--quiet-mark)" strokeWidth={2} />; })}
      {list.map((d) => { const { x, y } = pos[d.id]; return (
        <g key={d.id}><title>{`${d.name}\n${d.created_by}, ${when(d.created_at)}\n${d.summary?.steps?.length ? "Steps: " + d.summary.steps.join(", ") : "No processing"}\nSHA-256 ${d.sha256}`}</title>
          <rect x={x} y={y} width={W} height={H} rx={9} fill="var(--card)" stroke="var(--line)" /><rect x={x} y={y + 9} width={4} height={H - 18} rx={2} fill={`var(--${["", "bronze", "silver", "gold"][d.layer]})`} />
          <text x={x + 15} y={y + 22} fill="var(--ink)" fontWeight={600}>{d.name.length > 25 ? d.name.slice(0, 24) + "…" : d.name}</text>
          <text x={x + 15} y={y + 41} fill="var(--muted)" fontSize={12}>{d.tag || CATEGORY[d.category]}{d.summary ? `, ${d.summary.steps.length} steps` : ""}</text></g>
      ); })}
    </svg></section>
  );
}

const EVENT: Record<string, string> = { GENESIS: "Project created", QUALITY_RULES_SET: "Quality rules changed", IMPORT_SCHEDULE_CHANGED: "Scheduled import changed", AUTO_IMPORTED: "File imported automatically", TEAM_ASSIGNED: "Team assigned", TEAM_CHANGED: "Team changed", DATASET_SAVED: "Dataset saved", KEY_ISSUED: "Key issued", KEY_USED: "Dataset unlocked", KEY_REISSUED: "Key sent again", KEY_ROTATED: "Key replaced", HANDED_OVER: "Handed to next team", HANDOFF_ACCEPTED: "Handoff accepted", HANDOFF_REJECTED: "Handoff rejected", RECOVERY_REQUESTED: "Key problem reported", RECOVERY_APPROVED: "Key request approved", RECOVERY_REJECTED: "Key request refused", EXPORT_REQUESTED: "Export requested", EXPORT_APPROVED: "Export approved", EXPORT_REJECTED: "Export refused", EXPORTED: "Data exported", PROJECT_COMPLETED: "Project completed" };

function Ledger({ id }: { id: string }) {
  const { data, error, refresh } = useLoad(() => api(`/projects/${id}/ledger`), [id]);
  const [check, setCheck] = useState<any>(null), [busy, run] = useAction();
  if (!data) return <Loading error={error} />;
  return (
    <div className="stack">
      <section className="card stack"><div className="row between"><div><h2>Check for changes</h2><p className="muted">Compares the database, the encrypted files and the blockchain.</p></div><button className="btn primary" disabled={busy} onClick={() => run(async () => { setCheck(await post(`/projects/${id}/ledger/verify`)); refresh(); })}>{busy ? "Checking…" : "Check now"}</button></div>
        {check && (check.ok ? <div className="notice good">No changes found in {check.blocks} records and {check.files} files.{check.on_chain != null && ` ${check.on_chain} records are confirmed on the blockchain.`}{check.waiting > 0 && ` ${check.waiting} more are on their way.`}</div> : <div className="notice bad"><b>Something does not match</b>{check.problems.map((x: string) => <div key={x}>{x}</div>)}</div>)}
        {check?.contract_address && <p className="mono muted">Contract {check.contract_address}</p>}</section>
      <div className="chain">{[...data].reverse().map((b: any) => (
        <details key={b.index} className="block"><summary style={{ color: "var(--ink)" }}><span className="row" style={{ display: "inline-flex", width: "calc(100% - 20px)", verticalAlign: "middle" }}><span className="muted">#{b.index}</span><span className="grow">{EVENT[b.event] ?? b.event}<span className="muted"> by {b.actor ?? "the system"}, {when(b.occurred_at)}</span></span><span className={"badge " + (b.tx_hash ? "good" : "warn")}>{b.tx_hash ? "On blockchain" : "Waiting"}</span></span></summary>
          <div className="mono stack" style={{ gap: 4, marginTop: 8 }}><div>Block {b.block_hash}</div><div>Previous {b.previous_hash}</div>{b.tx_hash && <div>Transaction {b.tx_hash}</div>}<pre className="code">{JSON.stringify(b.payload, null, 2)}</pre></div></details>
      ))}</div>
    </div>
  );
}

const NO_BUCKET = { name: "", bucket: "", prefix: "", region: "us-east-1", role_arn: "" };

function BucketForm({ start, button, onSave }: { start: typeof NO_BUCKET; button: string; onSave: (f: typeof NO_BUCKET) => Promise<unknown> }) {
  const { user } = useApp(), [f, setF] = useState(start), [busy, run] = useAction();
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value.trim() });
  return (
    <Form onSubmit={() => run(async () => { await onSave(f); setF(start); })}>
      <Field label="Name"><input required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
      <div className="grid2"><Field label="Bucket"><input required value={f.bucket} onChange={set("bucket")} /></Field><Field label="Region"><input required value={f.region} onChange={set("region")} /></Field></div>
      <Field label="Folder" hint="Only files inside this folder can be used"><input value={f.prefix} onChange={set("prefix")} placeholder="incoming/" /></Field>
      <Field label="AWS role" hint={`The role must trust EnhanceX with this external ID: ${user!.company_id}`}><input value={f.role_arn} onChange={set("role_arn")} placeholder="arn:aws:iam::123456789012:role/enhancex" /></Field>
      <div><button className="btn primary" disabled={busy}>{button}</button></div>
    </Form>
  );
}

function Connections({ p, refresh }: any) {
  const { toast } = useApp(), [edit, setEdit] = useState<any>(null), [busy, run] = useAction();
  const remove = (c: any) => confirm(`Delete the connection ${c.name}? Files that already came in stay, and nothing is deleted in AWS.`) && run(() => api(`/s3-connections/${c.id}`, { method: "DELETE" }), "Deleted").then((ok) => ok && refresh());
  return (
    <div className="grid2">
      <section className="card stack"><h2>Connected buckets</h2>
        {p.connections.map((c: any) => (
          <div key={c.id} className="stack" style={{ gap: 6 }}><div><b>{c.name}</b><p className="muted" style={{ overflowWrap: "anywhere" }}>{c.bucket}/{c.prefix} ({c.region})</p></div>
            <div className="row"><button className="btn small" disabled={busy} onClick={() => run(async () => { await api(`/s3-connections/${c.id}/files`); }, "The connection works")}>Test</button>
              <button className="btn small" disabled={busy} onClick={() => setEdit(c)}>Edit</button>
              <button className="btn small danger" disabled={busy} onClick={() => remove(c)}>Delete</button></div></div>
        ))}
        {!p.connections.length && <p className="muted">None yet.</p>}</section>
      <section className="card stack"><h2>Connect a bucket</h2>
        <BucketForm start={NO_BUCKET} button="Connect" onSave={async (f) => { await post(`/projects/${p.id}/s3-connections`, f); toast("Connected"); refresh(); }} /></section>
      {edit && <Modal title={`Edit ${edit.name}`} onClose={() => setEdit(null)}>
        <BucketForm start={{ name: edit.name, bucket: edit.bucket, prefix: edit.prefix, region: edit.region, role_arn: edit.role_arn ?? "" }} button="Save changes"
          onSave={async (f) => { await api(`/s3-connections/${edit.id}`, { method: "PUT", body: f }); toast("Saved. Test it to check that AWS accepts it"); setEdit(null); refresh(); }} />
      </Modal>}
    </div>
  );
}
