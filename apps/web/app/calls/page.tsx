"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8080";

export default function NewCall() {
  const router = useRouter();
  const [url, setUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError("");
    const token = localStorage.getItem("tellr_token") ?? "";
    try {
      const r = await fetch(`${API}/api/v1/calls`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ meeting_url: url }),
      });
      const data = await r.json();
      if (!r.ok) {
        setError(data.error ?? `${r.status} ${r.statusText}`);
        return;
      }
      router.push(`/?started=${data.id}`);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }

  return (
    <main style={{ maxWidth: 560, margin: "60px auto", padding: "0 20px" }}>
      <Link href="/" style={{ color: "#64748b", fontSize: 14 }}>← Back to Dashboard</Link>
      <h1 style={{ fontSize: 26, fontWeight: 700, margin: "24px 0 8px", color: "#f1f5f9" }}>
        Start a New Call
      </h1>
      <p style={{ color: "#64748b", marginBottom: 28, lineHeight: 1.6 }}>
        Paste a Zoom, Google Meet, or Teams link. Tellr will join as a silent observer
        and send real-time tips to your Chrome extension.
      </p>

      <form onSubmit={submit}
        style={{ background: "#1e293b", border: "1px solid #334155",
                 borderRadius: 12, padding: 28 }}>
        <label style={{ display: "block", marginBottom: 8, fontWeight: 600, fontSize: 15 }}>
          Meeting URL
        </label>
        <input
          type="url"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          required
          placeholder="https://zoom.us/j/123456789 or https://meet.google.com/abc-defg-hij"
          style={{ width: "100%", background: "#0f172a", border: "1px solid #334155",
                   borderRadius: 8, padding: "12px 14px", color: "#e2e8f0",
                   fontSize: 15, marginBottom: 20, outline: "none" }}
        />

        {error && (
          <p style={{ color: "#f87171", marginBottom: 16, fontSize: 14,
                      background: "#f8717120", padding: "10px 14px", borderRadius: 6 }}>
            {error}
          </p>
        )}

        <button type="submit" disabled={loading}
          style={{ width: "100%", background: loading ? "#1d4ed8" : "#2563eb",
                   color: "#fff", border: "none", cursor: loading ? "wait" : "pointer",
                   padding: "14px", borderRadius: 8, fontWeight: 700, fontSize: 16 }}>
          {loading ? "Dispatching bot…" : "Start Call →"}
        </button>
      </form>

      <div style={{ marginTop: 24, background: "#1e293b", border: "1px solid #1e3a5f",
                    borderRadius: 10, padding: 20 }}>
        <p style={{ fontWeight: 600, marginBottom: 8, color: "#60a5fa", fontSize: 14 }}>
          Before you start
        </p>
        <ul style={{ color: "#94a3b8", fontSize: 13, lineHeight: 1.8, paddingLeft: 18 }}>
          <li>Load the Tellr extension in Chrome (see LIVESTREAM_SETUP.md)</li>
          <li>Make sure <code>RECALL_API_KEY</code>, <code>DEEPGRAM_API_KEY</code>,
              and <code>ANTHROPIC_API_KEY</code> are set in <code>.env</code></li>
          <li>Set <code>COACH_PUBLIC_WS_URL</code> to your ngrok URL for Recall.ai to reach coach</li>
        </ul>
      </div>
    </main>
  );
}
