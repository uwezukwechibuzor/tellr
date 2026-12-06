"use client";
import { useEffect, useState } from "react";
import Link from "next/link";

interface Call {
  id: string;
  meeting_url: string;
  bot_id: string;
  state: string;
  created_at: string;
}

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8080";

function getToken(): string {
  return typeof window !== "undefined" ? (localStorage.getItem("tellr_token") ?? "") : "";
}

export default function Dashboard() {
  const [calls, setCalls] = useState<Call[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function loadCalls() {
    const token = getToken();
    if (!token) { setLoading(false); return; }
    try {
      const r = await fetch(`${API}/api/v1/calls`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (r.ok) setCalls(await r.json());
      else setError(`${r.status} ${r.statusText}`);
    } catch (e) {
      setError(String(e));
    }
    setLoading(false);
  }

  useEffect(() => { loadCalls(); }, []);

  async function stopCall(id: string) {
    const token = getToken();
    await fetch(`${API}/api/v1/calls/${id}/stop`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
    });
    loadCalls();
  }

  return (
    <main style={{ maxWidth: 800, margin: "40px auto", padding: "0 20px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 32 }}>
        <h1 style={{ fontSize: 28, fontWeight: 700, color: "#f1f5f9" }}>
          <span style={{ color: "#60a5fa" }}>Tellr</span> Dashboard
        </h1>
        <div style={{ display: "flex", gap: 10 }}>
          <Link href="/playbooks"
            style={{ background: "#1e293b", color: "#94a3b8", padding: "10px 18px",
                     borderRadius: 8, fontWeight: 600, fontSize: 14, border: "1px solid #334155" }}>
            Playbooks
          </Link>
          <Link href="/calls/new"
            style={{ background: "#2563eb", color: "#fff", padding: "10px 20px",
                     borderRadius: 8, fontWeight: 600, fontSize: 15 }}>
            + Start Call
          </Link>
        </div>
      </div>

      <TokenSetup onSave={loadCalls} />

      <section>
        <h2 style={{ fontSize: 18, fontWeight: 600, marginBottom: 16, color: "#94a3b8" }}>Recent Calls</h2>
        {loading && <p style={{ color: "#64748b" }}>Loading…</p>}
        {error && <p style={{ color: "#f87171" }}>Error: {error}</p>}
        {!loading && calls.length === 0 && (
          <p style={{ color: "#64748b" }}>No calls yet. <Link href="/calls/new">Start one →</Link></p>
        )}
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {calls.map((c) => (
            <CallCard key={c.id} call={c} onStop={() => stopCall(c.id)} />
          ))}
        </div>
      </section>
    </main>
  );
}

function CallCard({ call, onStop }: { call: Call; onStop: () => void }) {
  const stateColor: Record<string, string> = {
    pending: "#fbbf24", bot_dispatched: "#60a5fa", live: "#34d399",
    ended: "#6b7280", error: "#f87171", recording: "#34d399",
  };
  const color = stateColor[call.state] ?? "#94a3b8";
  const isActive = ["pending", "bot_dispatched", "live", "recording"].includes(call.state);

  return (
    <div style={{ background: "#1e293b", borderRadius: 10, padding: "16px 20px",
                  border: "1px solid #334155", display: "flex", justifyContent: "space-between",
                  alignItems: "center" }}>
      <div>
        <p style={{ fontWeight: 600, fontSize: 15, marginBottom: 4, color: "#e2e8f0" }}>
          {call.meeting_url || "(no URL)"}
        </p>
        <p style={{ color: "#64748b", fontSize: 13 }}>
          ID: {call.id.slice(0, 8)}…
          {call.bot_id && ` · Bot: ${call.bot_id.slice(0, 8)}…`}
          {" · "}{new Date(call.created_at).toLocaleString()}
        </p>
      </div>
      <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
        <span style={{ color, fontWeight: 600, fontSize: 13,
                       background: color + "20", padding: "4px 10px", borderRadius: 20 }}>
          {call.state}
        </span>
        {isActive && (
          <button onClick={onStop}
            style={{ background: "#ef4444", color: "#fff", border: "none", cursor: "pointer",
                     padding: "6px 14px", borderRadius: 6, fontWeight: 600, fontSize: 13 }}>
            Stop
          </button>
        )}
      </div>
    </div>
  );
}

function TokenSetup({ onSave }: { onSave: () => void }) {
  const [token, setToken] = useState("");
  const [saved, setSaved] = useState(() =>
    typeof window !== "undefined" ? !!localStorage.getItem("tellr_token") : false
  );

  if (saved) return null;

  function save() {
    if (!token.trim()) return;
    localStorage.setItem("tellr_token", token.trim());
    setSaved(true);
    onSave();
  }

  return (
    <div style={{ background: "#1e293b", border: "1px solid #f59e0b", borderRadius: 10,
                  padding: 20, marginBottom: 24 }}>
      <p style={{ fontWeight: 600, marginBottom: 8, color: "#fbbf24" }}>Set your API token</p>
      <p style={{ color: "#94a3b8", fontSize: 13, marginBottom: 12 }}>
        Get a token from: <code style={{ color: "#60a5fa" }}>POST {API}/auth/token</code>
      </p>
      <div style={{ display: "flex", gap: 8 }}>
        <input
          value={token}
          onChange={(e) => setToken(e.target.value)}
          placeholder="eyJ..."
          style={{ flex: 1, background: "#0f172a", border: "1px solid #334155",
                   borderRadius: 6, padding: "8px 12px", color: "#e2e8f0", fontSize: 14 }}
        />
        <button onClick={save}
          style={{ background: "#2563eb", color: "#fff", border: "none", cursor: "pointer",
                   padding: "8px 16px", borderRadius: 6, fontWeight: 600 }}>
          {saved ? "Saved ✓" : "Save"}
        </button>
      </div>
    </div>
  );
}
