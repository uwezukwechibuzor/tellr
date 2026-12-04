/**
 * Tellr background service worker (MV3).
 *
 * Responsibilities:
 * - Open the side panel when the action button is clicked.
 * - Manage the WebSocket connection to services/gateway.
 * - Forward tips to the side panel via chrome.runtime.sendMessage.
 * - Reconnect with exponential backoff on disconnect.
 *
 * The side panel sends a "ready" message when it loads; the background
 * responds by connecting (or re-sending the last tip if already connected).
 */

import { makeWsUrl, parseTipMessage, type ExtensionMessage, type AuthState } from "./types.js";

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

// When the side panel tells us it's ready, start the connection.
chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg?.type === "ready") {
    loadAuthAndConnect();
    sendResponse({ ok: true });
  }
  if (msg?.type === "feedback") {
    // Fire-and-forget: POST feedback to services/api
    submitFeedback(msg.tip_id, msg.call_id, msg.rating).catch(console.error);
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

function scheduleReconnect(auth: AuthState): void {
  if (reconnectTimer) clearTimeout(reconnectTimer);
  reconnectTimer = setTimeout(() => {
    if (currentAuth && Date.now() <= currentAuth.expires_at) {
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

async function submitFeedback(tipId: string, _callId: string, rating: "thumbs_up" | "thumbs_down"): Promise<void> {
  const stored = await chrome.storage.local.get("auth");
  if (!stored.auth) return;
  const auth = stored.auth as AuthState;
  // Replace gateway URL with api URL — simple convention: gateway:8081 → api:8080
  const apiBase = auth.gateway_url.replace(/:8081/, ":8080");
  await fetch(`${apiBase}/tips/${tipId}/feedback`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${auth.token}` },
    body: JSON.stringify({ rating }),
  });
}
