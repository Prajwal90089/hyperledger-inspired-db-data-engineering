import { useState } from "react";
import { api, num, post, when } from "../api";
import { Chart } from "../charts";
import { Field, Form, Loading, Modal, useAction, useApp, useLoad } from "../ui";

export const ROLE: Record<string, string> = { platform_admin: "Platform admin", company_admin: "Company admin", manager: "Manager", employee: "Employee" };

export function Companies() {
  const { data, error, refresh } = useLoad(() => api("/companies"));
  const [add, setAdd] = useState(false), [renew, setRenew] = useState<any>(null);
  const [f, setF] = useState({ name: "", admin_name: "", admin_email: "", subscription_type: "standard", allotted_days: 365 }), [sub, setSub] = useState({ type: "standard", allotted_days: 365 });
  const [busy, run] = useAction();
  if (!data) return <Loading error={error} />;
  return (
    <div className="page">
      <div className="row between"><div><h1>Companies</h1><p className="muted">You manage companies and subscriptions. Company data stays private to each company.</p></div><button className="btn primary" onClick={() => setAdd(true)}>Add company</button></div>
      <div className="card scroll">
        <table><thead><tr><th>Company</th><th>Users</th><th>Projects</th><th>Subscription</th><th>Ends</th><th /></tr></thead>
          <tbody>{data.map((c: any) => (
            <tr key={c.id}><td><b>{c.name}</b></td><td>{c.users}</td><td>{c.projects}</td><td><span className={"badge " + (c.active ? "good" : "bad")}>{c.active ? c.subscriptions.find((s: any) => s.active).type : "Ended (read-only)"}</span></td><td>{c.subscriptions[0] ? when(c.subscriptions[0].end_date) : "–"}</td><td><button className="btn small" onClick={() => setRenew(c)}>Add subscription</button></td></tr>
          ))}</tbody></table>
        {!data.length && <p className="muted">No companies yet. Add the first one to get started.</p>}
      </div>
      {add && <Modal title="Add a company" onClose={() => setAdd(false)}>
        <Form onSubmit={async () => { if (await run(() => post("/companies", f), "Company added. Its admin has been invited by email")) { setAdd(false); refresh(); } }}>
          <Field label="Company name"><input required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
          <Field label="Company admin's name"><input required value={f.admin_name} onChange={(e) => setF({ ...f, admin_name: e.target.value })} /></Field>
          <Field label="Company admin's email"><input type="email" required value={f.admin_email} onChange={(e) => setF({ ...f, admin_email: e.target.value })} /></Field>
          <div className="grid2"><Field label="Subscription type"><input required value={f.subscription_type} onChange={(e) => setF({ ...f, subscription_type: e.target.value })} /></Field><Field label="Allotted days"><input type="number" min={1} required value={f.allotted_days} onChange={(e) => setF({ ...f, allotted_days: +e.target.value })} /></Field></div>
          <button className="btn primary" disabled={busy}>Add company</button>
        </Form></Modal>}
      {renew && <Modal title={`Add a subscription for ${renew.name}`} onClose={() => setRenew(null)}>
        <Form onSubmit={async () => { if (await run(() => post(`/companies/${renew.id}/subscriptions`, sub), "Subscription added")) { setRenew(null); refresh(); } }}>
          <p className="muted">It starts today. Earlier subscriptions stay in the history.</p>
          <Field label="Type"><input required value={sub.type} onChange={(e) => setSub({ ...sub, type: e.target.value })} /></Field>
          <Field label="Allotted days"><input type="number" min={1} required value={sub.allotted_days} onChange={(e) => setSub({ ...sub, allotted_days: +e.target.value })} /></Field>
          <button className="btn primary" disabled={busy}>Add subscription</button>
        </Form></Modal>}
    </div>
  );
}

export function People() {
  const { user } = useApp();
  const { data, error, refresh } = useLoad(() => api("/users"));
  const [add, setAdd] = useState(false), [f, setF] = useState({ name: "", email: "", role: "employee" });
  const [busy, run] = useAction();
  if (!data) return <Loading error={error} />;
  const change = (id: string, body: any, done: string) => run(() => api(`/users/${id}`, { method: "PATCH", body }), done).then(refresh);
  return (
    <div className="page">
      <div className="row between"><div><h1>People</h1><p className="muted">Choose who manages projects. Managers then pick employees for each team.</p></div><button className="btn primary" onClick={() => setAdd(true)}>Invite person</button></div>
      <div className="card scroll"><table><thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th /></tr></thead>
        <tbody>{data.map((u: any) => (
          <tr key={u.id}><td><b>{u.name}</b></td><td>{u.email}</td>
            <td>{u.id === user!.id ? ROLE[u.role] : <select aria-label={`Role of ${u.name}`} style={{ width: 160 }} value={u.role} disabled={busy} onChange={(e) => change(u.id, { role: e.target.value }, "Role changed")}>{["employee", "manager", "company_admin"].map((r) => <option key={r} value={r}>{ROLE[r]}</option>)}</select>}</td>
            <td><span className={"badge " + (!u.active ? "bad" : u.joined ? "good" : "warn")}>{!u.active ? "Disabled" : u.joined ? "Active" : "Invited"}</span></td>
            <td><div className="row">{!u.joined && u.active && <button className="btn small" disabled={busy} onClick={() => run(() => post(`/users/${u.id}/invite`), "Invitation sent again")}>Invite again</button>}{u.id !== user!.id && <button className="btn small" disabled={busy} onClick={() => change(u.id, { active: !u.active }, u.active ? "Account disabled" : "Account enabled")}>{u.active ? "Disable" : "Enable"}</button>}</div></td></tr>
        ))}</tbody></table></div>
      {add && <Modal title="Invite a person" onClose={() => setAdd(false)}>
        <Form onSubmit={async () => { if (await run(() => post("/users", f), "Invitation sent")) { setAdd(false); setF({ name: "", email: "", role: "employee" }); refresh(); } }}>
          <Field label="Name"><input required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
          <Field label="Email"><input type="email" required value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
          <Field label="Role"><select value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}>{["employee", "manager", "company_admin"].map((r) => <option key={r} value={r}>{ROLE[r]}</option>)}</select></Field>
          <button className="btn primary" disabled={busy}>Send invitation</button>
        </Form></Modal>}
    </div>
  );
}

export function AiSettings() {
  const { data, error, setData } = useLoad(() => api("/ai-settings"));
  const [busy, run] = useAction();
  if (!data) return <Loading error={error} />;
  return (
    <div className="page"><div><h1>AI assistant</h1><p className="muted">Claude can suggest cleaning steps, help with notebook code and explain results.</p></div>
      {!data.configured && <div className="notice warn">This server does not have a Claude API key yet, so the assistant cannot answer until one is added.</div>}
      <div className="grid2">
        <section className="card stack"><h2>Settings</h2>
          <Form onSubmit={() => run(async () => setData(await api("/ai-settings", { method: "PUT", body: { enabled: data.enabled, monthly_token_limit: data.monthly_token_limit, blocked_columns: data.blocked_columns } })), "Settings saved")}>
            <label className="row"><input type="checkbox" checked={data.enabled} onChange={(e) => setData({ ...data, enabled: e.target.checked })} /> Turn on the assistant for this company</label>
            <Field label="Monthly limit (tokens)" hint={`${num(data.used)} used this month`}><input type="number" min={0} required value={data.monthly_token_limit} onChange={(e) => setData({ ...data, monthly_token_limit: +e.target.value })} /></Field>
            <Field label="Columns never mentioned to Claude" hint="One name per line"><textarea value={data.blocked_columns.join("\n")} onChange={(e) => setData({ ...data, blocked_columns: e.target.value.split("\n") })} /></Field>
            <div><button className="btn primary" disabled={busy}>Save</button></div>
          </Form>
        </section>
        <section className="card stack"><h2>What leaves EnhanceX</h2>
          <p>Only column names, data types and summary statistics. Rows, text values, notebook results, keys and passwords are never sent.</p>
          <p className="muted">People can still type data into a question themselves, so ask your teams not to.</p>
          {data.features.length > 0 && <Chart spec={{ type: "bar", title: "Tokens used by feature", categories: data.features.map((x: any) => x.label), series: [{ name: "Tokens", values: data.features.map((x: any) => x.value) }] }} />}
        </section>
      </div>
    </div>
  );
}
