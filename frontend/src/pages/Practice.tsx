import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, LAYERS, post } from "../api";
import { saveFile } from "../keys";
import { Layer, Loading, useAction, useApp, useLoad } from "../ui";

const WHAT = ["", "Check raw files and spot what is wrong", "Clean data and learn which method fits", "Choose columns and try models"];
const key = (user: string, sample: string) => `practice:${user}:${sample}`;
const read = (user: string, sample: string): string[] => { try { return JSON.parse(localStorage.getItem(key(user, sample)) ?? "[]"); } catch { return []; } };

export async function downloadExample(x: { id: string; name: string }) {
  const r = await fetch(`/api/v1/practice/${x.id}/file`);
  if (!r.ok) throw new Error("The file could not be downloaded");
  saveFile(x.name, await r.blob(), "application/octet-stream");
}

export function Practice() {
  const { user } = useApp(), go = useNavigate(), [busy, run] = useAction();
  const { data, error } = useLoad(() => api("/practice"));
  if (!data) return <Loading error={error} />;
  const start = (x: any) => run(async () => { const r = await post(`/practice/${x.id}/start`); go(`/work/${r.session_id}`); });
  return (
    <div className="page">
      <div><h1>Practice</h1><p className="muted">Made-up data to learn with, for every layer. Nothing here reaches a project, a customer or the blockchain, so try anything.</p></div>
      {[1, 2, 3].map((n) => (
        <section key={n} className="stack"><div className="row"><Layer n={n} /><h2>{WHAT[n]}</h2></div>
          <div className="grid2">{data.filter((x: any) => x.layer === n).map((x: any) => {
            const done = read(user!.id, x.id).filter((d) => x.experiments.some((e: any) => e.id === d)).length, all = x.experiments.length;
            return (
              <article key={x.id} className="card stack" aria-label={`${x.title}, ${LAYERS[n]} example`}><h3>{x.title}</h3><p>{x.about}</p>
                <div><span className="muted">{done} of {all} experiments done</span><div className="meter"><i style={{ width: `${(100 * done) / all}%` }} /></div></div>
                <div className="row">{x.session_id ? <><button className="btn primary" onClick={() => go(`/work/${x.session_id}`)}>Continue</button><button className="btn" disabled={busy} onClick={() => start(x)}>Start again</button></> : <button className="btn primary" disabled={busy} onClick={() => start(x)}>Start</button>}
                  <button className="btn" disabled={busy} onClick={() => run(() => downloadExample(x))}>Download file</button></div>
              </article>
            );
          })}</div></section>
      ))}
    </div>
  );
}

const PLACE: Record<string, string> = { clean: "Clean", explore: "Explore", notebook: "Notebook", features: "Choose features" };

/** The list of experiments inside a practice workspace. */
export function Experiments({ s, setState, open }: { s: any; setState: (s: any) => void; open: (tab: string) => void }) {
  const { user } = useApp(), [busy, run] = useAction(), x = s.practice, [mine, setMine] = useState(() => read(user!.id, x.id)), [answers, setAnswers] = useState<string[]>([]);
  const done = [...new Set([...mine, ...x.finished])];
  const save = (ids: string[]) => { setMine(ids); localStorage.setItem(key(user!.id, x.id), JSON.stringify(ids)); };
  useEffect(() => { if (done.length > mine.length) save(done); }, [done.length, mine.length]); // eslint-disable-line
  const name = (t: string) => (t === "clean" && s.layer === 3 ? "Prepare" : PLACE[t]);
  // Ready-made code expects the problems to still be there, so it starts from the original data.
  const go = (e: any) => (e.code && s.current ? run(async () => { setState(await post(`/sessions/${s.id}/goto/0`)); open(e.tab); }, "This experiment uses the original data. Redo brings your steps back") : open(e.tab));
  return (
    <div className="stack" style={{ maxWidth: 860, margin: "0 auto" }}>
      <section className="card stack"><h2>{x.title}</h2><p>{x.about}</p>
        <div><span className="muted">{done.length} of {x.experiments.length} experiments done</span><div className="meter"><i style={{ width: `${(100 * done.length) / x.experiments.length}%` }} /></div></div>
        <p className="muted">Do them in any order. Undo a step, or go back to the original data, whenever you want to try something else.</p>
        <div className="row"><button className="btn" disabled={busy || !s.current} onClick={() => run(async () => setState(await post(`/sessions/${s.id}/goto/0`)), "Back to the original data")}>Back to the original data</button></div></section>
      {x.experiments.map((e: any, i: number) => {
        const ok = done.includes(e.id), shown = ok || answers.includes(e.id);
        return (
          <section key={e.id} className="card stack" aria-label={e.title}>
            <div className="row between"><h3>{i + 1}. {e.title}</h3>{ok && <span className="badge good">✓ Done</span>}</div>
            <p>{e.do}</p>
            {shown && <div className="notice"><b>What it teaches: </b>{e.learn}</div>}
            <div className="row">{e.tab && <button className="btn" disabled={busy} onClick={() => go(e)}>Open {name(e.tab)}</button>}
              {e.filter && <button className="btn" disabled={busy} onClick={() => run(async () => { setState(await post(`/sessions/${s.id}/filters/apply`, { filter: e.filter, params: e.params })); open("clean"); }, "Done for you. Choose the step on the right to see before and after")}>Do it for me</button>}
              {!e.filter && !ok && <button className="btn" onClick={() => save([...done, e.id])}>Mark as done</button>}
              {!shown && <button className="link" onClick={() => setAnswers([...answers, e.id])}>What does it teach?</button>}</div>
          </section>
        );
      })}
    </div>
  );
}
