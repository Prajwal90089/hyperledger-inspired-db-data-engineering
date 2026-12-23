import "@fontsource-variable/manrope";
import { StrictMode, useCallback, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Link, Navigate, NavLink, Outlet, Route, Routes } from "react-router-dom";
import { api, post, User, when } from "./api";
import { forgetKeys } from "./keys";
import { Logo } from "./Logo";
import { AiSettings, Companies, People, ROLE } from "./pages/Admin";
import { FinishLogin, Login, SetPassword } from "./pages/Auth";
import { Home } from "./pages/Home";
import { Account, KeyProvider } from "./pages/Keys";
import { Practice } from "./pages/Practice";
import { Project } from "./pages/Project";
import { Projects } from "./pages/Projects";
import { Workspace } from "./pages/Workspace";
import "./styles.css";
import { AppProvider, useApp, useLoad } from "./ui";

const NAV: Record<string, [string, string][]> = {
  platform_admin: [["/", "Companies"]],
  company_admin: [["/", "Projects"], ["/people", "People"], ["/ai", "AI assistant"]],
  manager: [["/", "Projects"]],
  employee: [["/", "My projects"], ["/practice", "Practice"]],
};

function Shell() {
  const { user, reload } = useApp(), alerts = useLoad(() => api("/alerts"), [], 30), unread = alerts.data?.filter((a: any) => !a.read).length;
  return (
    <div className="shell">
      <nav className="side"><Logo height={38} />{NAV[user!.role].map(([to, label]) => <NavLink key={to} to={to} end>{label}</NavLink>)}<NavLink to="/alerts">Alerts{unread ? ` (${unread})` : ""}</NavLink><NavLink to="/account">My account</NavLink>
        <div className="foot"><div><b>{user!.name}</b>{ROLE[user!.role]}</div><button className="link" onClick={async () => { await post("/auth/logout"); forgetKeys(); await reload(); }}>Sign out</button></div></nav>
      <main className="main">{user!.read_only && <div className="notice warn page" style={{ marginBottom: 16 }}>Your company's subscription has ended. You can look at everything but not change it.</div>}<Outlet /></main>
    </div>
  );
}

function Alerts() {
  const { data } = useLoad(() => api("/alerts"));
  useEffect(() => { if (data?.some((a: any) => !a.read)) post("/alerts/read"); }, [data]);
  return <div className="page"><h1>Alerts</h1>{data?.map((a: any) => <div key={a.id} className="card row between"><div style={{ fontWeight: a.read ? 400 : 700 }}>{a.message}<p className="muted">{when(a.created_at)}</p></div>{a.link && <Link className="btn small" to={a.link}>Open</Link>}</div>)}{data && !data.length && <p className="muted">No alerts yet.</p>}</div>;
}

function App() {
  const [user, setUser] = useState<User | null | undefined>();
  const reload = useCallback(async () => { try { setUser(await api("/auth/me")); } catch { setUser(null); } }, []);
  useEffect(() => { reload(); const out = () => { forgetKeys(); setUser(null); }; window.addEventListener("signed-out", out); return () => window.removeEventListener("signed-out", out); }, [reload]);
  if (user === undefined) return null;
  return (
    <AppProvider user={user} reload={reload}>
      <BrowserRouter><Routes>
        <Route path="/set-password" element={<SetPassword />} />
        {!user ? <><Route path="/" element={<Home />} /><Route path="*" element={<Login />} /></> : user.next !== "ready" ? <Route path="*" element={<FinishLogin key={user.next} step={user.next} />} /> : (
          <Route element={<KeyProvider><Outlet /></KeyProvider>}>
            <Route path="/work/:id" element={<Workspace />} />
            <Route element={<Shell />}>
              <Route path="/" element={user.role === "platform_admin" ? <Companies /> : <Projects />} />
              {user.role === "company_admin" && <><Route path="/people" element={<People />} /><Route path="/ai" element={<AiSettings />} /></>}
              {user.role === "employee" && <Route path="/practice" element={<Practice />} />}
              {user.role !== "platform_admin" && <Route path="/projects/:id" element={<Project />} />}
              <Route path="/account" element={<Account />} /><Route path="/alerts" element={<Alerts />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Route>
        )}
      </Routes></BrowserRouter>
    </AppProvider>
  );
}

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
