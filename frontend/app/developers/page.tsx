"use client";

import { FormEvent, useEffect, useState } from "react";
import { Activity, BookOpen, Copy, KeyRound, LogOut, Plus, RefreshCw, ShieldCheck, Terminal, Trash2 } from "lucide-react";

const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");
const TOKEN_KEY = "medai_developer_access_token";

type Developer = {
  id: number;
  email: string;
  full_name: string;
  workspace: { id: number; name: string };
  created_at: string;
};

type Usage = {
  month_to_date_requests: number;
  last_30_days_requests: number;
  monthly_request_limit: number | null;
  remaining_requests: number | null;
};

type APIKey = {
  id: number;
  name: string;
  scopes: string[];
  key_prefix: string;
  created_at: string;
  last_used_at: string | null;
  revoked_at: string | null;
  is_active: boolean;
};

export default function DeveloperPortal() {
  const [mode, setMode] = useState<"login" | "register">("register");
  const [developer, setDeveloper] = useState<Developer | null>(null);
  const [workspaceName, setWorkspaceName] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [keys, setKeys] = useState<APIKey[]>([]);
  const [usage, setUsage] = useState<Usage | null>(null);
  const [keyName, setKeyName] = useState("");
  const [newKey, setNewKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [copied, setCopied] = useState(false);
  const [showForgot, setShowForgot] = useState(false);

  async function request(path: string, init: RequestInit = {}) {
    const token = typeof window !== "undefined" ? sessionStorage.getItem(TOKEN_KEY) : null;
    const headers = new Headers(init.headers);
    if (init.body) headers.set("Content-Type", "application/json");
    if (token) headers.set("Authorization", `Bearer ${token}`);
    const response = await fetch(API_URL + path, { ...init, headers, cache: "no-store" });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail ?? "Developer API request failed");
    return data;
  }

  async function refresh() {
    const identity = await request("/api/v1/developers/me");
    const listed = await request("/api/v1/developers/api-keys");
    const usageSummary = await request("/api/v1/developers/usage");
    setDeveloper(identity);
    setKeys(listed);
    setUsage(usageSummary);
  }

  useEffect(() => {
    if (!sessionStorage.getItem(TOKEN_KEY)) return;
    refresh().catch((error) => {
      sessionStorage.removeItem(TOKEN_KEY);
      setMessage(error instanceof Error ? error.message : "Please sign in again.");
    });
  }, []);

  async function authenticate(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    try {
      const path = mode === "register" ? "/api/v1/developers/auth/register" : "/api/v1/developers/auth/login";
      const body = mode === "register"
        ? { workspace_name: workspaceName, full_name: fullName, email, password }
        : { email, password };
      const data = await request(path, { method: "POST", body: JSON.stringify(body) });
      setPassword("");
      if (mode === "register") {
        setMessage(data.message || "Check your inbox for an email verification link before signing in.");
        setMode("login");
      } else {
        sessionStorage.setItem(TOKEN_KEY, data.access_token);
        await refresh();
      }
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Authentication failed");
    } finally {
      setBusy(false);
    }
  }

  async function sendPasswordReset() {
    setBusy(true);
    setMessage("");
    try {
      const data = await request("/api/v1/developers/auth/forgot-password", {
        method: "POST", body: JSON.stringify({ email }),
      });
      setMessage(data.message || "If an eligible account exists, password reset instructions will be sent.");
      setShowForgot(false);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not request password reset");
    } finally { setBusy(false); }
  }

  async function resendVerification() {
    setBusy(true);
    setMessage("");
    try {
      const data = await request("/api/v1/developers/auth/resend-verification", {
        method: "POST", body: JSON.stringify({ email }),
      });
      setMessage(data.message || "If the account needs verification, an email will be sent.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not resend verification");
    } finally { setBusy(false); }
  }

  async function createKey(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    setNewKey("");
    try {
      const data = await request("/api/v1/developers/api-keys", {
        method: "POST",
        body: JSON.stringify({ name: keyName }),
      });
      setNewKey(data.api_key);
      setKeyName("");
      await refresh();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not create API key");
    } finally {
      setBusy(false);
    }
  }

  async function revokeKey(id: number) {
    if (!window.confirm("Revoke this API key? Applications using it will immediately lose access.")) return;
    setBusy(true);
    setMessage("");
    try {
      await request(`/api/v1/developers/api-keys/${id}`, { method: "DELETE" });
      await refresh();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not revoke API key");
    } finally {
      setBusy(false);
    }
  }

  function signOut() {
    sessionStorage.removeItem(TOKEN_KEY);
    setDeveloper(null);
    setKeys([]);
    setUsage(null);
    setNewKey("");
    setMessage("");
  }

  async function copyKey() {
    await navigator.clipboard.writeText(newKey);
    setCopied(true);
  }

  return (
    <main className="shell" style={{ minHeight: "100vh", background: "#07111f", color: "#e8eef8" }}>
      <section className="content" style={{ width: "100%", maxWidth: 1120, margin: "0 auto", padding: "36px 24px" }}>
        <header className="topbar" style={{ marginBottom: 28 }}>
          <div>
            <span className="eyebrow">MEDAI PLATFORM / DEVELOPERS</span>
            <h1>Developer Portal</h1>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <a className="secondary" href={API_URL + "/docs"} style={{ textDecoration: "none" }}><BookOpen size={16}/> API Reference</a>
            {developer && <button className="secondary" onClick={signOut}><LogOut size={16}/> Sign out</button>}
          </div>
        </header>

        <div className="hero" style={{ border: "1px solid #20334c", background: "linear-gradient(120deg,#10243a,#0b1728)" }}>
          <div>
            <span className="pill">BUILD WITH MEDICAL AI</span>
            <h2>One API. Your application. Your rules.</h2>
            <p>Create a developer workspace, issue secure API keys, and connect your own software to the MedAI inference API. Keep secrets on your server — never in browser code.</p>
          </div>
          <Terminal size={64}/>
        </div>

        {!developer ? (
          <div className="panel" style={{ maxWidth: 620, margin: "28px auto", border: "1px solid #20334c" }}>
            <div className="keyTabs">
              <button className={mode === "register" ? "selected" : ""} onClick={() => { setMode("register"); setMessage(""); }}>Create developer account</button>
              <button className={mode === "login" ? "selected" : ""} onClick={() => { setMode("login"); setMessage(""); }}>Sign in</button>
            </div>
            <form onSubmit={authenticate}>
              {mode === "register" && <>
                <label className="docText">Workspace name</label>
                <input className="textInput" required minLength={2} maxLength={180} placeholder="e.g. Acme Health Technologies" value={workspaceName} onChange={e => setWorkspaceName(e.target.value)}/>
                <label className="docText">Your name</label>
                <input className="textInput" required minLength={2} placeholder="Full name" value={fullName} onChange={e => setFullName(e.target.value)}/>
              </>}
              <label className="docText">Email address</label>
              <input className="textInput" required type="email" autoComplete="email" value={email} onChange={e => setEmail(e.target.value)}/>
              {!showForgot && <>
                <label className="docText">Password</label>
                <input className="textInput" required type="password" minLength={mode === "register" ? 10 : 1} autoComplete={mode === "register" ? "new-password" : "current-password"} value={password} onChange={e => setPassword(e.target.value)} />
                <button className="primary full" type="submit" disabled={busy}>{busy ? "Please wait…" : mode === "register" ? "Create developer workspace" : "Sign in"} <Activity size={17}/></button>
              </>}
              {mode === "login" && <div style={{display:"flex",gap:12,flexWrap:"wrap",marginTop:14}}>
                <button type="button" className="secondary" onClick={() => setShowForgot(!showForgot)}> {showForgot ? "Back to sign in" : "Forgot password?"}</button>
                <button type="button" className="secondary" onClick={resendVerification} disabled={busy || !email}>Resend verification email</button>
              </div>}
              {showForgot && <div style={{marginTop:12}}>
                <p className="docText">We’ll send a one-time password reset link if this email belongs to an eligible account.</p>
                <button type="button" className="primary full" disabled={busy || !email} onClick={sendPasswordReset}>Send password reset link</button>
              </div>}
            </form>
            {message && <div className="error">{message}</div>}
            <p className="notice"><ShieldCheck size={16}/> Developer accounts are separate from hospital and clinical organization accounts.</p>
          </div>
        ) : (
          <>
            <div className="stats">
              <div className="stat"><KeyRound size={20}/><span>API keys</span><b>{keys.length}</b><small>Workspace credentials</small></div>
              <div className="stat"><ShieldCheck size={20}/><span>Workspace</span><b style={{fontSize:18}}>{developer.workspace.name}</b><small>{developer.email}</small></div>
              <div className="stat"><Activity size={20}/><span>Requests this month</span><b>{usage?.month_to_date_requests ?? 0}{usage?.monthly_request_limit ? ` / ${usage.monthly_request_limit}` : ""}</b><small>{usage?.remaining_requests == null ? "No monthly quota configured" : `${usage.remaining_requests} requests remaining`}</small></div>
            </div>

            <div className="analysisGrid" style={{ marginTop: 24 }}>
              <div className="panel">
                <div className="panelHead"><div><b>Create an API key</b><span>Generate a credential for one application or environment.</span></div><Plus size={20}/></div>
                <form onSubmit={createKey}>
                  <label className="docText">Key name</label>
                  <input className="textInput" required minLength={2} maxLength={120} placeholder="e.g. Production backend" value={keyName} onChange={e => setKeyName(e.target.value)}/>
                  <button className="primary full" type="submit" disabled={busy || keyName.trim().length < 2}>{busy ? "Working…" : "Generate API key"}</button>
                </form>
                {newKey && <div className="gatewaySecret" style={{ overflowWrap: "anywhere" }}>
                  <b>Copy this key now — it will not be shown again.</b>
                  <code>{newKey}</code>
                  <button className="secondary full" onClick={copyKey}><Copy size={16}/>{copied ? "Copied" : "Copy API key"}</button>
                  <small>Send this key only from your server using the X-API-Key header.</small>
                </div>}
              </div>

              <div className="panel">
                <div className="panelHead"><div><b>Your API keys</b><span>Only key prefixes are displayed after creation.</span></div><button className="secondary" onClick={() => refresh().catch(e => setMessage(e.message))} disabled={busy}><RefreshCw size={16}/> Refresh</button></div>
                {keys.length === 0 ? <div className="empty"><KeyRound size={34}/><b>No API keys yet</b><span>Create your first key to connect an application.</span></div> : keys.map(key => (
                  <div className="step" key={key.id}>
                    <span>{key.is_active ? "✓" : "×"}</span>
                    <div style={{ minWidth: 0, flex: 1 }}>
                      <b>{key.name}</b>
                      <small>{key.key_prefix} · {key.is_active ? "Active" : "Revoked"} · Scope: {key.scopes.join(", ")} · Created {new Date(key.created_at).toLocaleDateString()}</small>
                    </div>
                    {key.is_active && <button className="secondary" disabled={busy} onClick={() => revokeKey(key.id)} aria-label={`Revoke ${key.name}`}><Trash2 size={16}/> Revoke</button>}
                  </div>
                ))}
              </div>
            </div>

            <div className="panel" style={{ marginTop: 24 }}>
              <div className="panelHead"><div><b>Quick start</b><span>Call the inference API from your backend.</span></div><Terminal size={20}/></div>
              <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere", background: "#07111f", padding: 18, borderRadius: 12, color: "#c9dcf2" }}>{`curl -X POST "${API_URL}/api/v1/predict?image_type=xray" \\\n  -H "X-API-Key: $MEDAI_API_KEY" \\\n  -F "file=@scan.png"`}</pre>
              <p className="notice">The current analyzer models are research-only and not clinically validated for diagnosis or treatment decisions. A qualified clinician must independently review outputs.</p>
            </div>
            {message && <div className="error">{message}</div>}
          </>
        )}
      </section>
    </main>
  );
}
