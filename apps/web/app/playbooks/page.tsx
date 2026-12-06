"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";

interface Playbook {
  id: string;
  name: string;
  version: number;
  active: boolean;
  content: string;
  created_at: string;
  updated_at: string;
}

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8080";

function getToken(): string {
  return typeof window !== "undefined" ? (localStorage.getItem("tellr_token") ?? "") : "";
}

async function apiFetch(path: string, opts?: RequestInit) {
  return fetch(`${API}${path}`, {
    ...opts,
    headers: { Authorization: `Bearer ${getToken()}`, "Content-Type": "application/json", ...opts?.headers },
  });
}

function clearToken() {
  if (typeof window !== "undefined") localStorage.removeItem("tellr_token");
}

export default function PlaybooksPage() {
  const [playbooks, setPlaybooks] = useState<Playbook[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState<Playbook | null>(null);
  const [creating, setCreating] = useState(false);

  async function load() {
    if (!getToken()) { setError("No API token set — go to the Dashboard to save your token."); setLoading(false); return; }
    setLoading(true);
    try {
      const r = await apiFetch("/api/v1/playbooks");
      if (r.ok) { setPlaybooks(await r.json()); setError(""); }
      else if (r.status === 401) { clearToken(); setError("Token expired — go to the Dashboard to get a new token."); }
      else setError(`${r.status} ${r.statusText}`);
    } catch (e) { setError(String(e)); }
    setLoading(false);
  }

  useEffect(() => { load(); }, []);

  async function activate(id: string) {
    await apiFetch(`/api/v1/playbooks/${id}/activate`, { method: "POST" });
    load();
  }

  async function del(id: string) {
    if (!confirm("Delete this playbook?")) return;
    await apiFetch(`/api/v1/playbooks/${id}`, { method: "DELETE" });
    load();
  }

  return (
    <main style={{ maxWidth: 860, margin: "40px auto", padding: "0 20px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 24 }}>
        <div>
          <Link href="/" style={{ color: "#64748b", fontSize: 13 }}>← Dashboard</Link>
          <h1 style={{ fontSize: 26, fontWeight: 700, color: "#f1f5f9", marginTop: 8 }}>
            <span style={{ color: "#60a5fa" }}>Tellr</span> Playbooks
          </h1>
          <p style={{ color: "#64748b", fontSize: 13, marginTop: 4 }}>
            Upload your sales methodology so tips are specific to your product and objections.
          </p>
        </div>
        <button onClick={() => { setCreating(true); setEditing(null); }}
          style={{ background: "#2563eb", color: "#fff", border: "none", cursor: "pointer",
                   padding: "10px 20px", borderRadius: 8, fontWeight: 600, fontSize: 14 }}>
          + New Playbook
        </button>
      </div>

      {error && <p style={{ color: "#f87171", marginBottom: 16 }}>Error: {error}</p>}

      {(creating || editing) && (
        <PlaybookEditor
          initial={editing ?? undefined}
          onSave={async (name, content) => {
            if (editing) {
              await apiFetch(`/api/v1/playbooks/${editing.id}`, {
                method: "PUT",
                body: JSON.stringify({ name, content }),
              });
            } else {
              await apiFetch("/api/v1/playbooks", {
                method: "POST",
                body: JSON.stringify({ name, content }),
              });
            }
            setEditing(null);
            setCreating(false);
            load();
          }}
          onCancel={() => { setEditing(null); setCreating(false); }}
        />
      )}

      {loading && <p style={{ color: "#64748b" }}>Loading…</p>}

      {!loading && playbooks.length === 0 && !creating && (
        <div style={{ background: "#1e293b", border: "1px dashed #334155", borderRadius: 10,
                      padding: 32, textAlign: "center" }}>
          <p style={{ color: "#64748b", marginBottom: 12 }}>No playbooks yet.</p>
          <p style={{ color: "#94a3b8", fontSize: 13, lineHeight: 1.7 }}>
            Upload your sales playbook — objection responses, product positioning, ROI proof points.
            The LLM will use it to generate precise, company-specific coaching tips instead of generic advice.
          </p>
        </div>
      )}

      <div style={{ display: "flex", flexDirection: "column", gap: 12, marginTop: 8 }}>
        {playbooks.map((p) => (
          <PlaybookCard
            key={p.id}
            playbook={p}
            onEdit={() => { setEditing(p); setCreating(false); }}
            onActivate={() => activate(p.id)}
            onDelete={() => del(p.id)}
          />
        ))}
      </div>
    </main>
  );
}

function PlaybookCard({ playbook: p, onEdit, onActivate, onDelete }: {
  playbook: Playbook;
  onEdit: () => void;
  onActivate: () => void;
  onDelete: () => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const preview = p.content.slice(0, 200) + (p.content.length > 200 ? "…" : "");

  return (
    <div style={{ background: "#1e293b", borderRadius: 10, padding: "16px 20px",
                  border: p.active ? "1px solid #2563eb" : "1px solid #334155" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
        <div style={{ flex: 1 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 4 }}>
            <span style={{ fontWeight: 700, fontSize: 15, color: "#e2e8f0" }}>{p.name}</span>
            {p.active && (
              <span style={{ background: "#1d4ed8", color: "#93c5fd", fontSize: 11,
                             padding: "2px 8px", borderRadius: 10, fontWeight: 600 }}>
                ACTIVE
              </span>
            )}
            <span style={{ color: "#475569", fontSize: 12 }}>v{p.version}</span>
          </div>
          <p style={{ color: "#64748b", fontSize: 13, marginBottom: expanded ? 0 : 8 }}>
            {expanded ? p.content : preview}
          </p>
          {p.content.length > 200 && (
            <button onClick={() => setExpanded(!expanded)}
              style={{ background: "none", border: "none", color: "#60a5fa", cursor: "pointer",
                       fontSize: 12, padding: 0, marginBottom: 8 }}>
              {expanded ? "Show less ▲" : "Show more ▼"}
            </button>
          )}
          <p style={{ color: "#334155", fontSize: 11 }}>
            Updated {new Date(p.updated_at).toLocaleString()} · {p.content.split(/\s+/).length} words
          </p>
        </div>
        <div style={{ display: "flex", gap: 8, marginLeft: 16, flexShrink: 0 }}>
          {!p.active && (
            <button onClick={onActivate}
              style={{ background: "#1d4ed820", color: "#60a5fa", border: "1px solid #2563eb",
                       cursor: "pointer", padding: "6px 12px", borderRadius: 6, fontSize: 13, fontWeight: 600 }}>
              Activate
            </button>
          )}
          <button onClick={onEdit}
            style={{ background: "#1e293b", color: "#94a3b8", border: "1px solid #334155",
                     cursor: "pointer", padding: "6px 12px", borderRadius: 6, fontSize: 13 }}>
            Edit
          </button>
          <button onClick={onDelete}
            style={{ background: "none", color: "#ef4444", border: "1px solid #ef444440",
                     cursor: "pointer", padding: "6px 12px", borderRadius: 6, fontSize: 13 }}>
            Delete
          </button>
        </div>
      </div>
    </div>
  );
}

function PlaybookEditor({ initial, onSave, onCancel }: {
  initial?: Playbook;
  onSave: (name: string, content: string) => Promise<void>;
  onCancel: () => void;
}) {
  const [name, setName] = useState(initial?.name ?? "");
  const [content, setContent] = useState(initial?.content ?? "");
  const [saving, setSaving] = useState(false);
  const [fileErr, setFileErr] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  async function handleFile(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setFileErr("");
    if (file.size > 500_000) { setFileErr("File too large (max 500 KB)"); return; }
    const text = await file.text();
    setContent(text);
    if (!name) setName(file.name.replace(/\.[^.]+$/, ""));
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim() || !content.trim()) return;
    setSaving(true);
    await onSave(name.trim(), content.trim());
    setSaving(false);
  }

  return (
    <div style={{ background: "#0f172a", border: "1px solid #2563eb", borderRadius: 12,
                  padding: 24, marginBottom: 24 }}>
      <h2 style={{ fontSize: 17, fontWeight: 700, color: "#e2e8f0", marginBottom: 20 }}>
        {initial ? "Edit Playbook" : "New Playbook"}
      </h2>
      <form onSubmit={submit}>
        <label style={{ display: "block", marginBottom: 16 }}>
          <span style={{ color: "#94a3b8", fontSize: 13, fontWeight: 600 }}>Name</span>
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
            placeholder="e.g. Acme Sales Playbook Q1 2026"
            style={{ display: "block", width: "100%", marginTop: 6, background: "#1e293b",
                     border: "1px solid #334155", borderRadius: 6, padding: "10px 12px",
                     color: "#e2e8f0", fontSize: 14, outline: "none", boxSizing: "border-box" }}
          />
        </label>

        <label style={{ display: "block", marginBottom: 8 }}>
          <span style={{ color: "#94a3b8", fontSize: 13, fontWeight: 600 }}>
            Content
            <span style={{ color: "#475569", fontWeight: 400, marginLeft: 8 }}>
              (markdown, plain text — or upload a file below)
            </span>
          </span>
          <textarea
            value={content}
            onChange={(e) => setContent(e.target.value)}
            required
            rows={12}
            placeholder={`## Pricing Objections\nWhen a prospect says "it's too expensive":\n- Acknowledge: "I understand cost is a factor."\n- Pivot to ROI: "What does [problem] cost you today?"\n- Proof: "Acme customers typically see 3x ROI in 90 days."\n\n## Competitors\nIf they mention [Competitor]:\n- Don't badmouth. Ask: "What specifically do you like about them?"\n- Differentiate on [your_key_advantage].\n\n## Pricing\nStarter: $X/seat/month\nGrowth: $Y/seat/month (most popular)\nEnterprise: custom`}
            style={{ display: "block", width: "100%", marginTop: 6, background: "#1e293b",
                     border: "1px solid #334155", borderRadius: 6, padding: "12px",
                     color: "#e2e8f0", fontSize: 13, fontFamily: "monospace", outline: "none",
                     resize: "vertical", lineHeight: 1.6, boxSizing: "border-box" }}
          />
        </label>

        <div style={{ marginBottom: 20 }}>
          <span style={{ color: "#64748b", fontSize: 12 }}>Or upload a .txt / .md file: </span>
          <input ref={fileRef} type="file" accept=".txt,.md,.markdown"
            onChange={handleFile}
            style={{ color: "#94a3b8", fontSize: 12 }} />
          {fileErr && <span style={{ color: "#f87171", fontSize: 12, marginLeft: 8 }}>{fileErr}</span>}
        </div>

        {content && (
          <p style={{ color: "#475569", fontSize: 12, marginBottom: 16 }}>
            {content.split(/\s+/).filter(Boolean).length} words
          </p>
        )}

        <div style={{ display: "flex", gap: 10 }}>
          <button type="submit" disabled={saving || !name.trim() || !content.trim()}
            style={{ background: saving ? "#1d4ed8" : "#2563eb", color: "#fff", border: "none",
                     cursor: saving ? "wait" : "pointer", padding: "10px 24px",
                     borderRadius: 7, fontWeight: 700, fontSize: 14 }}>
            {saving ? "Saving…" : initial ? "Save Changes" : "Create Playbook"}
          </button>
          <button type="button" onClick={onCancel}
            style={{ background: "none", color: "#64748b", border: "1px solid #334155",
                     cursor: "pointer", padding: "10px 20px", borderRadius: 7, fontSize: 14 }}>
            Cancel
          </button>
        </div>
      </form>
    </div>
  );
}
