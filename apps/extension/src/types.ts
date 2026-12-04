/** Tip payload sent from services/gateway over WebSocket. */
export interface Tip {
  id: string;
  call_id: string;
  tenant_id: string;
  tip: string;
  label: string;
  confidence: number;
  playbook_ref?: string | null;
  model: string;
  prompt_version: string;
  published_at_ms: number;
}

/** Messages sent from background service worker to side panel. */
export type ExtensionMessage =
  | { type: "tip"; payload: Tip }
  | { type: "connected"; call_id: string }
  | { type: "disconnected" }
  | { type: "error"; message: string };

/** Messages sent from side panel to background service worker. */
export type PanelMessage =
  | { type: "feedback"; tip_id: string; call_id: string; rating: "thumbs_up" | "thumbs_down" }
  | { type: "ready" };

/** Stored auth state (call-scoped). */
export interface AuthState {
  token: string;
  call_id: string;
  gateway_url: string;
  expires_at: number; // Unix ms
}

/** Build the WebSocket URL for a call. */
export function makeWsUrl(gatewayUrl: string, callId: string, token: string, lastId = "0-0"): string {
  const base = gatewayUrl.replace(/\/$/, "");
  return `${base}/ws?call_id=${encodeURIComponent(callId)}&token=${encodeURIComponent(token)}&last_id=${encodeURIComponent(lastId)}`;
}

/** Parse a raw WebSocket message string into a Tip, or return null for invalid input. */
export function parseTipMessage(raw: string): Tip | null {
  try {
    const data = JSON.parse(raw) as Record<string, unknown>;
    if (
      typeof data.id !== "string" ||
      typeof data.tip !== "string" ||
      typeof data.confidence !== "number" ||
      typeof data.published_at_ms !== "number"
    ) {
      return null;
    }
    return data as unknown as Tip;
  } catch {
    return null;
  }
}

/** Count words in a tip string. */
export function tipWordCount(tip: string): number {
  return tip.trim().split(/\s+/).filter(Boolean).length;
}
