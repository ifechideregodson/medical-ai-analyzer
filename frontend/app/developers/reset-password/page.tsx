"use client";

import { FormEvent, useEffect, useState } from "react";

const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export default function ResetDeveloperPasswordPage() {
  const [token, setToken] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setToken(new URLSearchParams(window.location.search).get("token") || "");
  }, []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    try {
      const response = await fetch(API_URL + "/api/v1/developers/auth/reset-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token, new_password: password }),
        cache: "no-store",
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || "Password reset link is invalid or expired.");
      setMessage(data.message || "Password updated. You can now sign in.");
      setPassword("");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Password reset failed.");
    } finally { setBusy(false); }
  }

  return <main className="shell" style={{minHeight:"100vh",padding:32,background:"#07111f",color:"#e8eef8"}}>
    <section className="panel" style={{maxWidth:560,margin:"10vh auto",padding:32}}>
      <span className="eyebrow">MEDAI DEVELOPER PLATFORM</span>
      <h1>Reset your password</h1>
      {token ? <form onSubmit={submit}>
        <label className="docText">New password</label>
        <input className="textInput" type="password" minLength={10} maxLength={128} required autoComplete="new-password" value={password} onChange={e=>setPassword(e.target.value)}/>
        <button className="primary full" disabled={busy}>{busy ? "Updating…" : "Update password"}</button>
      </form> : <p>Checking your reset link…</p>}
      {message && <p className="notice">{message}</p>}
      <a href="/developers" style={{display:"inline-block",marginTop:16}}>Return to developer sign in</a>
    </section>
  </main>;
}
