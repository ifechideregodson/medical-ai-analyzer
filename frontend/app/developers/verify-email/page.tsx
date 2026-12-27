"use client";

import { useEffect, useState } from "react";

const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export default function VerifyDeveloperEmailPage() {
  const [message, setMessage] = useState("Verifying your email…");
  const [busy, setBusy] = useState(true);

  useEffect(() => {
    const token = new URLSearchParams(window.location.search).get("token");
    if (!token) { setMessage("This verification link is invalid."); setBusy(false); return; }
    fetch(API_URL + "/api/v1/developers/auth/verify-email", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token }),
      cache: "no-store",
    }).then(async response => {
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || "Verification link is invalid or expired.");
      setMessage(data.message || "Email verified. You can now sign in.");
    }).catch(error => setMessage(error instanceof Error ? error.message : "Verification failed."))
      .finally(() => setBusy(false));
  }, []);

  return <main className="shell" style={{minHeight:"100vh",padding:32,background:"#07111f",color:"#e8eef8"}}>
    <section className="panel" style={{maxWidth:560,margin:"10vh auto",padding:32}}>
      <span className="eyebrow">MEDAI DEVELOPER PLATFORM</span>
      <h1>Email verification</h1>
      <p>{message}</p>
      {!busy && <a className="primary" href="/developers" style={{display:"inline-flex",textDecoration:"none",padding:"12px 18px",borderRadius:8}}>Return to developer sign in</a>}
    </section>
  </main>;
}
