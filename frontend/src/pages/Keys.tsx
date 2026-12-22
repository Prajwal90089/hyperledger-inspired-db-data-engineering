import { createContext, ReactNode, useContext, useRef, useState } from "react";
import { api } from "../api";
import { backupText, createKeys, keysHere, keysOpen, openKeys, restoreKeys, saveFile } from "../keys";
import { Field, Form, Modal, useAction, useApp } from "../ui";

const Ctx = createContext<() => Promise<boolean>>(null!);
/** Resolves once the person's security keys are open. Asks for the passphrase only when needed. */
export const useKeys = () => useContext(Ctx);

export function KeyProvider({ children }: { children: ReactNode }) {
  const { user } = useApp();
  const [open, setOpen] = useState(false), done = useRef<(v: boolean) => void>(undefined);
  const need = () => {
    if (user && keysOpen(user.id)) return Promise.resolve(true);
    setOpen(true);
    return new Promise<boolean>((r) => { done.current = r; });
  };
  const finish = (ok: boolean) => { setOpen(false); done.current?.(ok); };
  return <Ctx.Provider value={need}>{children}{open && <Modal title="Your security keys" onClose={() => finish(false)}><KeyPanel onReady={() => finish(true)} /></Modal>}</Ctx.Provider>;
}

export function KeyPanel({ onReady }: { onReady?: () => void }) {
  const { user, reload, toast } = useApp();
  const [pass, setPass] = useState(""), [again, setAgain] = useState(""), [password, setPassword] = useState(""), [replace, setReplace] = useState(false), [, redraw] = useState(0);
  const [busy, run] = useAction(), u = user!;
  const here = keysHere(u.id, u.encryption_public_key);
  const backup = () => saveFile("enhancex-security-keys-backup.json", backupText(u.id)!);
  if (!u.has_keys || replace)
    return (
      <Form onSubmit={() => run(async () => {
        if (pass !== again) throw new Error("The passphrases are different");
        await createKeys(u.id, pass, password);
        backup();
        await reload();
        toast("Keys created. A backup file was downloaded. Keep it somewhere safe");
        setReplace(false);
        onReady?.();
      })}>
        <p className="muted">These keys open your key files and sign your decisions. They are made on this device, and EnhanceX never sees the private part.</p>
        {replace && <div className="notice warn">Your current key files will stop working. You will need to ask your manager for a new key file for each dataset.</div>}
        <Field label="Choose a passphrase" hint="At least 10 characters. Nobody can recover it for you."><input type="password" autoComplete="off" minLength={10} required value={pass} onChange={(e) => setPass(e.target.value)} /></Field>
        <Field label="Repeat the passphrase"><input type="password" autoComplete="off" required value={again} onChange={(e) => setAgain(e.target.value)} /></Field>
        <Field label="Your EnhanceX password" hint="To confirm it is you"><input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        <div className="row"><button className="btn primary" disabled={busy}>{busy ? "Creating keys…" : "Create my keys"}</button>{replace && <button type="button" className="btn" onClick={() => setReplace(false)}>Cancel</button>}</div>
      </Form>
    );
  if (!here)
    return (
      <div className="stack">
        <p>Your security keys are not on this device. Load the backup file you downloaded when you created them.</p>
        <Field label="Backup file"><input type="file" accept=".json" onChange={async (e) => { const f = e.target.files?.[0]; if (f) { const t = await f.text(); run(async () => { restoreKeys(u.id, u.encryption_public_key, t); redraw((n) => n + 1); }); } }} /></Field>
        <button className="link" onClick={() => setReplace(true)}>I lost my backup. Create new keys</button>
      </div>
    );
  if (keysOpen(u.id))
    return <div className="stack"><div className="notice good">Your keys are open on this page.</div><div className="row"><button className="btn" onClick={backup}>Download backup</button><button className="btn danger" onClick={() => setReplace(true)}>Replace keys</button></div></div>;
  return (
    <Form onSubmit={() => run(async () => { await openKeys(u.id, pass); setPass(""); redraw((n) => n + 1); onReady?.(); })}>
      <Field label="Passphrase"><input type="password" autoComplete="off" required autoFocus value={pass} onChange={(e) => setPass(e.target.value)} /></Field>
      <div className="row between"><button className="btn primary" disabled={busy}>{busy ? "Opening…" : "Open my keys"}</button><button type="button" className="link" onClick={() => setReplace(true)}>Forgot your passphrase?</button></div>
    </Form>
  );
}

export function Account() {
  const { user, reload, dark, setDark } = useApp();
  const [current, setCurrent] = useState(""), [next, setNext] = useState("");
  const [busy, run] = useAction();
  return (
    <div className="page"><h1>My account</h1>
      <div className="grid2">
        {user!.role !== "platform_admin" && user!.role !== "company_admin" && <section className="card stack"><h2>Security keys</h2><KeyPanel /></section>}
        <section className="card stack"><h2>Password</h2>
          <Form onSubmit={() => run(async () => { await api("/auth/change-password", { body: { current, new: next } }); setCurrent(""); setNext(""); await reload(); }, "Password changed. Other devices were signed out")}>
            <Field label="Current password"><input type="password" autoComplete="current-password" required value={current} onChange={(e) => setCurrent(e.target.value)} /></Field>
            <Field label="New password" hint="At least 12 characters"><input type="password" autoComplete="new-password" minLength={12} required value={next} onChange={(e) => setNext(e.target.value)} /></Field>
            <div><button className="btn primary" disabled={busy}>Change password</button></div>
          </Form>
        </section>
        <section className="card stack"><h2>Appearance</h2><label className="row"><input type="checkbox" checked={dark} onChange={(e) => setDark(e.target.checked)} /> Dark mode</label></section>
      </div>
    </div>
  );
}
