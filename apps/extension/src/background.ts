/**
 * Tellr background service worker (MV3).
 *
 * Responsibilities:
 * - Open the side panel when the action button is clicked.
 * - Handle tab audio capture: get a stream ID, create a call in the API,
 *   then tell the side panel to open both the coach audio WS and the
 *   gateway tip WS.  The side panel owns both WebSocket connections so
 *   that Chrome's MV3 service-worker restrictions don't block them.
 */

import { deriveApiUrl, deriveCoachWsUrl, makeWsUrl, type ExtensionMessage, type AuthState } from "./types.js";

let currentAuth: AuthState | null = null;

// Open the side panel when the user clicks the extension action.
chrome.action.onClicked.addListener((tab) => {
  if (tab.id == null) return;
  chrome.sidePanel.open({ tabId: tab.id }).catch(console.error);
});

// Message router.
chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg?.type === "ready") {
    loadAuth().catch(console.error);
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

async function loadAuth(): Promise<void> {
  const stored = await chrome.storage.local.get("auth");
  if (stored.auth) {
    currentAuth = stored.auth as AuthState;
  }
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

  // Always create a fresh call — never reuse a stale call_id from a previous session.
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
  const callId = data.id;
  currentAuth.call_id = callId;
  await chrome.storage.local.set({ auth: currentAuth });

  // Build URLs and tell the side panel to start both WebSocket connections.
  // The side panel (an extension page) is not subject to the service-worker
  // localhost WS restriction, so both WS connections live there.
  const coachBase = deriveCoachWsUrl(currentAuth);
  const coachWsUrl = `${coachBase}/ws/audio/${callId}`;
  const gatewayWsUrl = makeWsUrl(currentAuth.gateway_url, callId, currentAuth.token);
  broadcast({ type: "capture_ready", streamId, callId, coachWsUrl, gatewayWsUrl, token: currentAuth.token });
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
