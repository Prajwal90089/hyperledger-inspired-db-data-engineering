import { QRCodeSVG } from "qrcode.react";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { post } from "../api";
import { Logo } from "../Logo";
import { Field, Form, useAction, useApp } from "../ui";

const Shell = ({ title, text, children }: any) => (
  <div className="auth"><div className="card stack"><div className="logo"><Link to="/" aria-label="EnhanceX home"><Logo height={64} /></Link></div><div><h1>{title}</h1>{text && <p className="muted">{text}</p>}</div>{children}</div></div>
);

export function Login() {
  const { reload } = useApp();
  const [email, setEmail] = useState(""), [password, setPassword] = useState(""), [forgot, setForgot] = useState(false), [sent, setSent] = useState("");
  const [busy, run] = useAction();
  if (forgot)
    return (
      <Shell title="Reset your password" text="We will email you a link that works for one hour.">
        {sent ? <div className="notice good">{sent}</div> : (
          <Form onSubmit={() => run(async () => setSent((await post("/auth/forgot-password", { email })).message))}>
            <Field label="Email"><input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
            <button className="btn primary" disabled={busy}>Send link</button>
          </Form>
        )}
        <button className="link" onClick={() => setForgot(false)}>Back to sign in</button>
      </Shell>
    );
  return (
    <Shell title="Sign in" text="Admins, managers and employees all sign in here.">
      <Form onSubmit={() => run(async () => { await post("/auth/login", { email, password }); await reload(); })}>
        <Field label="Email"><input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
        <Field label="Password"><input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        <button className="btn primary" disabled={busy}>Sign in</button>
      </Form>
      <button className="link" onClick={() => setForgot(true)}>Forgot your password?</button>
    </Shell>
  );
}

export function SetPassword() {
  const [token] = useState(location.hash.slice(1)), [a, setA] = useState(""), [b, setB] = useState("");
  const [busy, run] = useAction(), go = useNavigate();
  useEffect(() => history.replaceState(null, "", location.pathname), []);
  if (!token) return <Shell title="This link is incomplete" text="Open the link from your email again."><Link to="/sign-in">Go to sign in</Link></Shell>;
  return (
    <Shell title="Choose your password" text="Use at least 12 characters. A few random words work well.">
      <Form onSubmit={() => run(async () => { if (a !== b) throw new Error("The passwords are different"); await post("/auth/reset-password", { token, password: a }); go("/sign-in"); }, "Password saved. You can sign in now")}>
        <Field label="New password"><input type="password" autoComplete="new-password" minLength={12} required value={a} onChange={(e) => setA(e.target.value)} /></Field>
        <Field label="Repeat password"><input type="password" autoComplete="new-password" required value={b} onChange={(e) => setB(e.target.value)} /></Field>
        <button className="btn primary" disabled={busy}>Save password</button>
      </Form>
    </Shell>
  );
}

export function FinishLogin({ step }: { step: string }) {
  const { reload } = useApp();
  const [current, setCurrent] = useState(""), [next, setNext] = useState(""), [code, setCode] = useState(""), [mfa, setMfa] = useState<{ secret: string; uri: string } | null>(null);
  const [busy, run] = useAction();
  const out = <button className="link" onClick={() => run(async () => { await post("/auth/logout"); await reload(); })}>Sign out</button>;
  const codeForm = (
    <Form onSubmit={() => run(async () => { await post("/auth/mfa/verify", { code }); setCode(""); await reload(); })}>
      <Field label="6-digit code"><input inputMode="numeric" autoComplete="one-time-code" pattern="\d{6}" maxLength={6} required value={code} onChange={(e) => setCode(e.target.value)} /></Field>
      <button className="btn primary" disabled={busy}>Continue</button>
    </Form>
  );
  if (step === "change_password")
    return (
      <Shell title="Choose your own password" text="Your temporary password only works once.">
        <Form onSubmit={() => run(async () => { await post("/auth/change-password", { current, new: next }); await reload(); })}>
          <Field label="Temporary password"><input type="password" required value={current} onChange={(e) => setCurrent(e.target.value)} /></Field>
          <Field label="New password" hint="At least 12 characters"><input type="password" autoComplete="new-password" minLength={12} required value={next} onChange={(e) => setNext(e.target.value)} /></Field>
          <button className="btn primary" disabled={busy}>Save password</button>
        </Form>{out}
      </Shell>
    );
  if (step === "mfa_verify") return <Shell title="Enter your sign-in code" text="Open your authenticator app.">{codeForm}{out}</Shell>;
  return (
    <Shell title="Set up sign-in codes" text="Admins and managers need a code from an authenticator app each time they sign in.">
      {mfa ? (
        <>
          <div style={{ background: "#fff", padding: 14, borderRadius: 10, justifySelf: "center" }}><QRCodeSVG value={mfa.uri} size={176} /></div>
          <p className="muted">Scan this with your authenticator app, or type in this key: <span className="mono">{mfa.secret}</span></p>
          {codeForm}
        </>
      ) : <button className="btn primary" disabled={busy} onClick={() => run(async () => setMfa(await post("/auth/mfa/setup")))}>Show the QR code</button>}
      {out}
    </Shell>
  );
}
