/**
 * Tellr background service worker (MV3).
 *
 * Responsibilities:
 * - Open the side panel when the action button is clicked.
 * - Manage the WebSocket connection to services/gateway (tip fan-out).
 * - Handle tab audio capture: get a stream ID and create a call, then tell
 *   the side panel to open the coach audio WebSocket.
 * - Reconnect with exponential backoff on disconnect.
 */

import { makeWsUrl, parseTipMessage, deriveApiUrl, deriveCoachWsUrl, type ExtensionMessage, type AuthState } from "./types.js";

const RECONNECT_BASE_MS = 1_000;
const RECONNECT_MAX_MS = 30_000;
const RECONNECT_MULTIPLIER = 2;

let ws: WebSocket | null = null;
let reconnectDelay = RECONNECT_BASE_MS;
let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
let currentAuth: AuthState | null = null;
let lastStreamId = "0-0";

// Open the side panel when the user clicks the extension action.
chrome.action.onClicked.addListener((tab) => {
  if (tab.id == null) return;
  chrome.sidePanel.open({ tabId: tab.id }).catch(console.error);
});

// Message router.
chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg?.type === "ready") {
    loadAuthAndConnect();
    sendResponse({ ok: true });
  }
  if (msg?.type === "feedback") {
    submitFeedback(msg.tip_id, msg.call_id, msg.rating).catch(console.error);
    sendResponse({ ok: true });
  }
  if (msg?.type === "start_capture") {
    handleStartCapture().catch((err: unknown) => {
      broadcast({ type: "capture_error", message: String(err) });
    });
    sendResponse({ ok: true });
  }
  if (msg?.type === "stop_capture") {
    handleStopCapture().catch(console.error);
    sendResponse({ ok: true });
  }
  return true; // keep message channel open for async response
});

async function loadAuthAndConnect(): Promise<void> {
  const stored = await chrome.storage.local.get("auth");
  if (!stored.auth) {
    broadcast({ type: "disconnected" });
    return;
  }
  currentAuth = stored.auth as AuthState;
  if (Date.now() > currentAuth.expires_at) {
    broadcast({ type: "error", message: "Session expired — please sign in again." });
    return;
  }
  // Don't auto-connect if no call_id — user must start a call first.
  if (!currentAuth.call_id) {
    broadcast({ type: "disconnected" });
    return;
  }
  connect(currentAuth);
}

function connect(auth: AuthState): void {
  if (ws && (ws.readyState === WebSocket.CONNECTING || ws.readyState === WebSocket.OPEN)) {
    return;
  }

  const url = makeWsUrl(auth.gateway_url, auth.call_id, auth.token, lastStreamId);
  ws = new WebSocket(url);

  ws.addEventListener("open", () => {
    reconnectDelay = RECONNECT_BASE_MS;
    broadcast({ type: "connected", call_id: auth.call_id });
  });

  ws.addEventListener("message", (event: MessageEvent<string>) => {
    const tip = parseTipMessage(event.data);
    if (tip) {
      lastStreamId = String(tip.published_at_ms) + "-0";
      broadcast({ type: "tip", payload: tip });
    }
  });

  ws.addEventListener("close", () => {
    scheduleReconnect(auth);
  });

  ws.addEventListener("error", () => {
    broadcast({ type: "error", message: "WebSocket error — reconnecting…" });
  });
}

function disconnect(): void {
  if (reconnectTimer) {
    clearTimeout(reconnectTimer);
    reconnectTimer = null;
  }
  if (ws) {
    ws.close();
    ws = null;
  }
}

function scheduleReconnect(auth: AuthState): void {
  if (reconnectTimer) clearTimeout(reconnectTimer);
  reconnectTimer = setTimeout(() => {
    if (currentAuth && Date.now() <= currentAuth.expires_at && currentAuth.call_id) {
      connect(auth);
    }
  }, reconnectDelay);
  reconnectDelay = Math.min(reconnectDelay * RECONNECT_MULTIPLIER, RECONNECT_MAX_MS);
}

function broadcast(msg: ExtensionMessage): void {
  chrome.runtime.sendMessage(msg).catch(() => {
    // Side panel may not be open yet — ignore.
  });
}

// ── Tab audio capture ────────────────────────────────────────────────────────

async function handleStartCapture(): Promise<void> {
  const stored = await chrome.storage.local.get("auth");
  if (!stored.auth) {
    broadcast({ type: "capture_error", message: "No auth saved. Fill in the Setup form first." });
    return;
  }
  currentAuth = stored.auth as AuthState;

  // Get the active tab (the meeting tab the user is on).
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab.id) {
    broadcast({ type: "capture_error", message: "No active tab found." });
    return;
  }

  // Get a tab-capture stream ID; the side panel will call getUserMedia with it.
  const streamId = await new Promise<string>((resolve, reject) => {
    chrome.tabCapture.getMediaStreamId({ targetTabId: tab.id! }, (id) => {
      if (chrome.runtime.lastError) {
        reject(new Error(chrome.runtime.lastError.message ?? "tabCapture error"));
      } else {
        resolve(id);
      }
    });
  });

  // Create a call in the API if we don't already have one.
  let callId = currentAuth.call_id;
  if (!callId) {
    const apiBase = deriveApiUrl(currentAuth);
    const resp = await fetch(`${apiBase}/api/v1/calls`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${currentAuth.token}`,
      },
      body: JSON.stringify({ meeting_url: tab.url ?? "tab://capture" }),
    });
    if (!resp.ok) {
      const text = await resp.text().catch(() => resp.status.toString());
      broadcast({ type: "capture_error", message: `Failed to create call: ${text}` });
      return;
    }
    const data = (await resp.json()) as { id: string };
    callId = data.id;
    currentAuth.call_id = callId;
    await chrome.storage.local.set({ auth: currentAuth });
  }

  // Connect to the gateway WebSocket so the side panel receives tips.
  connect(currentAuth);

  // Build coach audio WebSocket URL and tell the side panel to start capture.
  const coachBase = deriveCoachWsUrl(currentAuth);
  const coachWsUrl = `${coachBase}/ws/audio/${callId}`;
  broadcast({ type: "capture_ready", streamId, callId, coachWsUrl });
}

async function handleStopCapture(): Promise<void> {
  if (currentAuth?.call_id) {
    const apiBase = deriveApiUrl(currentAuth);
    await fetch(`${apiBase}/api/v1/calls/${currentAuth.call_id}/stop`, {
      method: "POST",
      headers: { Authorization: `Bearer ${currentAuth.token}` },
    }).catch(console.error);
    currentAuth.call_id = "";
    await chrome.storage.local.set({ auth: currentAuth });
  }
  disconnect();
  broadcast({ type: "disconnected" });
}

async function submitFeedback(tipId: string, _callId: string, rating: "thumbs_up" | "thumbs_down"): Promise<void> {
  const stored = await chrome.storage.local.get("auth");
  if (!stored.auth) return;
  const auth = stored.auth as AuthState;
  const apiBase = deriveApiUrl(auth);
  await fetch(`${apiBase}/tips/${tipId}/feedback`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${auth.token}` },
    body: JSON.stringify({ rating }),
  });
}
