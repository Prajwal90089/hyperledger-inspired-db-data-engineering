import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, LAYERS, post } from "../api";
import { Field, Form, Layer, Loading, Modal, Status, useAction, useApp, useLoad } from "../ui";

export const Flow = ({ progress }: { progress: any[] }) => (
  <div className="flow">{progress.map((l) => <div key={l.layer} className={"l" + l.layer}><div className="row between"><b>{l.name}</b><Status value={l.state} /></div><p className="muted">{l.datasets} dataset{l.datasets === 1 ? "" : "s"}{l.waiting ? `, ${l.waiting} waiting` : ""}{l.rejected ? `, ${l.rejected} sent back` : ""}</p></div>)}</div>
);

export function Projects() {
  const { user } = useApp();
  const { data, error } = useLoad(() => api("/projects"), [], 15);
  const [add, setAdd] = useState(false);
  if (!data) return <Loading error={error} />;
  return (
    <div className="page">
      <div className="row between"><h1>{user!.role === "employee" ? "My projects" : "Projects"}</h1>{user!.role === "manager" && <button className="btn primary" onClick={() => setAdd(true)}>New project</button>}</div>
      {user!.role !== "company_admin" && !user!.has_keys && <div className="notice warn">Create your security keys before you start. You need them to {user!.role === "manager" ? "approve exports" : "open data"}. <Link to="/account">Create keys</Link></div>}
      {data.map((p: any) => (
        <section key={p.id} className="card stack">
          <div className="row between"><div><h2><Link to={`/projects/${p.id}`}>{p.name}</Link></h2><p className="muted">{p.purpose || `Managed by ${p.manager}`}</p></div><div className="row">{p.my_layer && <Layer n={p.my_layer} />}{p.status === "completed" && <Status value="completed" />}</div></div>
          <Flow progress={p.progress} />
        </section>
      ))}
      {!data.length && <div className="card"><p>{user!.role === "manager" ? "You have no projects yet. Create one and choose the people for each team." : "There are no projects here yet."}</p></div>}
      {add && <NewProject onClose={() => setAdd(false)} />}
    </div>
  );
}

function NewProject({ onClose }: { onClose: () => void }) {
  const { data: people, error } = useLoad(() => api("/users"));
  const [name, setName] = useState(""), [purpose, setPurpose] = useState(""), [team, setTeam] = useState<Record<string, number>>({});
  const [busy, run] = useAction(), go = useNavigate();
  const ids = (n: number) => Object.keys(team).filter((k) => team[k] === n);
  const missing = [1, 2, 3].filter((n) => !ids(n).length);
  return (
    <Modal title="New project" onClose={onClose} wide>
      <Form onSubmit={() => run(async () => { const r = await post("/projects", { name, purpose, bronze: ids(1), silver: ids(2), gold: ids(3) }); go(`/projects/${r.id}`); }, "Project created. Everyone in the teams has been told")}>
        <div className="grid2"><Field label="Project name"><input required minLength={2} value={name} onChange={(e) => setName(e.target.value)} /></Field><Field label="Purpose"><input value={purpose} onChange={(e) => setPurpose(e.target.value)} /></Field></div>
        <h3>Choose a team for each person</h3>
        {!people ? <Loading error={error} /> : (
          <div className="scroll" style={{ maxHeight: 320 }}><table><tbody>{people.map((u: any) => (
            <tr key={u.id}><td><b>{u.name}</b><div className="muted">{u.email}</div></td><td><div className="row">{[0, 1, 2, 3].map((n) => <label key={n} className="row" style={{ gap: 5 }}><input type="radio" name={u.id} checked={(team[u.id] ?? 0) === n} onChange={() => setTeam({ ...team, [u.id]: n })} />{n ? LAYERS[n] : "Not included"}</label>)}</div></td></tr>
          ))}</tbody></table>{!people.length && <p className="muted">Ask your company admin to invite employees first.</p>}</div>
        )}
        <div className="row"><button className="btn primary" disabled={busy || missing.length > 0}>Create project</button>{missing.length > 0 && <span className="muted">Still needs: {missing.map((n) => LAYERS[n]).join(", ")}</span>}</div>
      </Form>
    </Modal>
  );
}
