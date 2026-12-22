import { createContext, FormEvent, ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";
import { LAYERS, User } from "./api";

type Toast = { id: number; text: string; kind: string };
const Ctx = createContext<{ toast: (text: string, kind?: string) => void; user: User | null; reload: () => Promise<void>; dark: boolean; setDark: (d: boolean) => void }>(null!);
export const useApp = () => useContext(Ctx);

export function AppProvider({ user, reload, children }: { user: User | null; reload: () => Promise<void>; children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [dark, setDark] = useState(() => (localStorage.getItem("theme") ?? (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light")) === "dark");
  useEffect(() => { document.documentElement.dataset.theme = dark ? "dark" : "light"; localStorage.setItem("theme", dark ? "dark" : "light"); }, [dark]);
  const toast = useCallback((text: string, kind = "good") => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t.filter((x) => x.kind === "bad" && x.text !== text).slice(-2), { id, text, kind }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), kind === "bad" ? 8000 : 4000);
  }, []);
  return (
    <Ctx.Provider value={{ toast, user, reload, dark, setDark }}>
      {children}
      <div className="toasts" role="status">{toasts.map((t) => <div key={t.id} className={"notice " + t.kind}>{t.text}</div>)}</div>
    </Ctx.Provider>
  );
}

/** Runs an action once at a time and shows any error. */
export function useAction() {
  const { toast } = useApp();
  const [busy, setBusy] = useState(false);
  const run = async (fn: () => Promise<unknown>, done?: string) => {
    setBusy(true);
    try {
      await fn();
      if (done) toast(done);
      return true;
    } catch (e) {
      toast((e as Error).message, "bad");
      return false;
    } finally {
      setBusy(false);
    }
  };
  return [busy, run] as const;
}

/** Loads data, and again every `every` seconds while the page is visible. */
export function useLoad<T = any>(load: () => Promise<T>, deps: unknown[] = [], every = 0) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const turn = useRef(0);
  const refresh = useCallback(async () => {
    const mine = ++turn.current;
    try {
      const d = await load();
      if (mine === turn.current) { setData(d); setError(""); }
    } catch (e) {
      if (mine === turn.current) setError((e as Error).message);
    }
  }, deps); // eslint-disable-line
  useEffect(() => {
    refresh();
    if (!every) return;
    const t = setInterval(() => document.visibilityState === "visible" && refresh(), every * 1000);
    return () => clearInterval(t);
  }, [refresh, every]);
  return { data, error, refresh, setData };
}

export function Modal({ title, onClose, wide, children }: { title: string; onClose: () => void; wide?: boolean; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { if (!ref.current!.open) ref.current!.showModal(); }, []);
  return (
    <dialog ref={ref} className={wide ? "wide" : ""} onCancel={(e) => { e.preventDefault(); onClose(); }}>
      <div className="stack">
        <div className="row between"><h2>{title}</h2><button className="link" onClick={onClose}>Close</button></div>
        {children}
      </div>
    </dialog>
  );
}

export const Field = ({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) => <label className="field">{label}{children}{hint && <small>{hint}</small>}</label>;
export const Form = ({ onSubmit, children }: { onSubmit: () => void; children: ReactNode }) => <form className="stack" onSubmit={(e: FormEvent) => { e.preventDefault(); onSubmit(); }}>{children}</form>;
export const Layer = ({ n }: { n: number }) => <span className={`badge layer l${n}`}>{LAYERS[n]}</span>;
export const Loading = ({ error }: { error?: string }) => (error ? <div className="notice bad">{error}</div> : <p className="muted">Loading…</p>);
const GOOD = ["accepted", "approved", "completed", "done", "active"], BAD = ["rejected", "failed", "needs_rework", "revoked"];
export const Status = ({ value }: { value: string }) => <span className={"badge " + (GOOD.includes(value) ? "good" : BAD.includes(value) ? "bad" : value === "pending" || value === "in_progress" ? "warn" : "")}>{(value[0].toUpperCase() + value.slice(1)).replaceAll("_", " ")}</span>;
export const Tabs = ({ items, value, onChange }: { items: [string, string][]; value: string; onChange: (v: string) => void }) => (
  <div className="tabs" role="tablist">{items.map(([k, label]) => <button key={k} role="tab" aria-selected={k === value} className={k === value ? "on" : ""} onClick={() => onChange(k)}>{label}</button>)}</div>
);

/** Column picker made of chips. */
export function Columns({ all, value, onChange, single }: { all: string[]; value: string[]; onChange: (v: string[]) => void; single?: boolean }) {
  return (
    <div className="stack" style={{ gap: 6 }}>
      {!single && all.length > 3 && <div className="row"><button type="button" className="link" onClick={() => onChange(all)}>Select all</button><button type="button" className="link" onClick={() => onChange([])}>Clear</button></div>}
      <div className="chips">
        {all.map((c) => <label key={c}><input type="checkbox" checked={value.includes(c)} onChange={(e) => onChange(single ? [c] : e.target.checked ? [...value, c] : value.filter((x) => x !== c))} />{c}</label>)}
        {!all.length && <span className="muted">No suitable columns</span>}
      </div>
    </div>
  );
}
