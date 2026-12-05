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
  | { type: "error"; message: string }
  | { type: "capture_ready"; streamId: string; callId: string; coachWsUrl: string; gatewayWsUrl: string; token: string }
  | { type: "capture_error"; message: string };

/** Messages sent from side panel to background service worker. */
export type PanelMessage =
  | { type: "feedback"; tip_id: string; call_id: string; rating: "thumbs_up" | "thumbs_down" }
  | { type: "ready" }
  | { type: "start_capture" }
  | { type: "stop_capture" };

/** Stored auth state (call-scoped). */
export interface AuthState {
  token: string;
  call_id: string;
  gateway_url: string;
  expires_at: number; // Unix ms
  api_url?: string;   // e.g. http://localhost:8080  (derived from gateway_url if unset)
  coach_url?: string; // e.g. ws://localhost:8000    (derived from gateway_url if unset)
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

/** Derive HTTP API base URL from the stored gateway WebSocket URL. */
export function deriveApiUrl(auth: AuthState): string {
  if (auth.api_url) return auth.api_url;
  return auth.gateway_url
    .replace(/^wss:\/\//, "https://")
    .replace(/^ws:\/\//, "http://")
    .replace(/:8081\b/, ":8080");
}

/** Derive coach WebSocket base URL from the stored gateway WebSocket URL. */
export function deriveCoachWsUrl(auth: AuthState): string {
  if (auth.coach_url) return auth.coach_url;
  return auth.gateway_url.replace(/:8081\b/, ":8000");
}
