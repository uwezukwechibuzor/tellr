/**
 * Tellr side-panel UI.
 *
 * Owns two WebSocket connections (both opened from the extension-page context
 * to avoid MV3 service-worker localhost restrictions):
 *  1. Coach audio WS  — sends 16 kHz PCM to services/coach for STT + tips.
 *  2. Gateway tips WS — receives coaching tips from services/gateway.
 *
 * Also manages a settings form and the capture-start/stop button.
 */

import type { ExtensionMessage, PanelMessage, Tip, AuthState } from "./types.js";
import { parseTipMessage } from "./types.js";

// Tips stay until dismissed manually (thumbs up/down) or pushed out by MAX_VISIBLE_TIPS.
// Auto-dismiss removed — a tip disappearing mid-call is worse than it staying too long.
const MAX_VISIBLE_TIPS = 3;
const TARGET_SAMPLE_RATE = 16_000;

// ── DOM refs ──────────────────────────────────────────────────────────────────

const statusEl        = document.getElementById("status")!;
const container       = document.getElementById("tip-container")!;
const settingsDetails = document.getElementById("settings-details") as HTMLDetailsElement;
const gatewayInput    = document.getElementById("gateway-input") as HTMLInputElement;
const tokenInput      = document.getElementById("token-input") as HTMLInputElement;
const saveBtn         = document.getElementById("save-settings") as HTMLButtonElement;
const settingsStatus  = document.getElementById("settings-status")!;
const startCaptureBtn = document.getElementById("start-capture") as HTMLButtonElement;
const captureStatus   = document.getElementById("capture-status")!;

// ── WebSocket state ───────────────────────────────────────────────────────────

let captureStream: MediaStream | null = null;
let micStream: MediaStream | null = null;   // user's own mic (optional)
let captureCtx: AudioContext | null = null;
// eslint-disable-next-line @typescript-eslint/no-explicit-any
let captureProcessor: any = null;
let captureWs: WebSocket | null = null;   // coach audio WS
let tipsWs: WebSocket | null = null;      // gateway tip WS
let capturing = false;

// ── Status indicator ──────────────────────────────────────────────────────────

function setStatus(state: "connected" | "disconnected" | "error"): void {
  statusEl.className = `status status--${state}`;
  statusEl.title = state;
}

// ── Tip rendering ─────────────────────────────────────────────────────────────

function removePlaceholder(): void {
  container.querySelector(".placeholder")?.remove();
}

export function createTipElement(tip: Tip): HTMLElement {
  const card = document.createElement("div");
  card.className = "tip-card";
  card.dataset.tipId = tip.id;

  const labelEl = document.createElement("span");
  labelEl.className = "tip-label";
  labelEl.textContent = tip.label.replace(/_/g, " ");

  const textEl = document.createElement("p");
  textEl.className = "tip-text";
  textEl.textContent = tip.tip;

  const footer = document.createElement("div");
  footer.className = "tip-footer";

  const conf = document.createElement("span");
  conf.className = "tip-confidence";
  conf.textContent = `${Math.round(tip.confidence * 100)}% confident`;

  const actions = document.createElement("div");
  actions.className = "tip-actions";

  for (const rating of ["thumbs_up", "thumbs_down"] as const) {
    const btn = document.createElement("button");
    btn.className = "btn-feedback";
    btn.dataset.rating = rating;
    btn.title = rating === "thumbs_up" ? "Good tip" : "Not helpful";
    btn.textContent = rating === "thumbs_up" ? "👍" : "👎";
    btn.addEventListener("click", () => {
      sendToBackground({ type: "feedback", tip_id: tip.id, call_id: tip.call_id, rating });
      dismissCard(card);
    });
    actions.appendChild(btn);
  }

  footer.appendChild(conf);
  footer.appendChild(actions);
  card.appendChild(labelEl);
  card.appendChild(textEl);
  card.appendChild(footer);
  return card;
}

function dismissCard(card: HTMLElement): void {
  card.classList.add("tip-card--dismissing");
  card.addEventListener("animationend", () => card.remove(), { once: true });
}

function showTip(tip: Tip): void {
  removePlaceholder();
  const existing = container.querySelectorAll(".tip-card");
  if (existing.length >= MAX_VISIBLE_TIPS) {
    dismissCard(existing[0] as HTMLElement);
  }
  const card = createTipElement(tip);
  container.prepend(card);
}

// ── Messaging ─────────────────────────────────────────────────────────────────

function sendToBackground(msg: PanelMessage): void {
  chrome.runtime.sendMessage(msg).catch(console.error);
}

// ── Settings form ─────────────────────────────────────────────────────────────

async function loadSettings(): Promise<void> {
  const stored = await chrome.storage.local.get("auth");
  if (stored.auth) {
    const auth = stored.auth as AuthState;
    gatewayInput.value = auth.gateway_url || "ws://localhost:8081";
    tokenInput.value = auth.token || "";
    settingsDetails.open = !auth.token;
  } else {
    settingsDetails.open = true;
  }
}

saveBtn.addEventListener("click", async () => {
  const token = tokenInput.value.trim();
  const gatewayUrl = gatewayInput.value.trim() || "ws://localhost:8081";
  if (!token) {
    settingsStatus.textContent = "Token is required.";
    settingsStatus.style.color = "var(--danger)";
    return;
  }
  const auth: AuthState = {
    token,
    gateway_url: gatewayUrl,
    call_id: "",
    expires_at: Date.now() + 24 * 60 * 60 * 1_000,
  };
  await chrome.storage.local.set({ auth });
  settingsStatus.textContent = "Saved.";
  settingsStatus.style.color = "var(--success)";
  settingsDetails.open = false;
});

// ── Capture controls ──────────────────────────────────────────────────────────

startCaptureBtn.addEventListener("click", () => {
  if (capturing) {
    sendToBackground({ type: "stop_capture" });
    stopAllConnections();
    return;
  }

  captureStatus.textContent = "Starting…";
  startCaptureBtn.textContent = "⏳ Starting…";
  startCaptureBtn.disabled = true;

  // Request mic access from the user-gesture context (required by Chrome).
  // This must happen here — getUserMedia is blocked in message listeners.
  navigator.mediaDevices.getUserMedia({ audio: true, video: false })
    .then((stream) => {
      micStream = stream;
      captureStatus.textContent = "Mic ready, connecting…";
    })
    .catch((err) => {
      console.warn("[Tellr] mic not available:", err.name, err.message);
      captureStatus.textContent = "No mic — tab audio only";
    })
    .finally(() => {
      sendToBackground({ type: "start_capture" });
    });
});

function stopAllConnections(): void {
  capturing = false;

  if (captureProcessor) {
    // eslint-disable-next-line @typescript-eslint/no-unsafe-call
    captureProcessor.disconnect();
    captureProcessor = null;
  }
  if (captureCtx) {
    captureCtx.close().catch(console.error);
    captureCtx = null;
  }
  if (captureStream) {
    captureStream.getTracks().forEach((t) => t.stop());
    captureStream = null;
  }
  if (micStream) {
    micStream.getTracks().forEach((t) => t.stop());
    micStream = null;
  }
  if (captureWs) {
    captureWs.close();
    captureWs = null;
  }
  if (tipsWs) {
    tipsWs.close();
    tipsWs = null;
  }

  startCaptureBtn.textContent = "▶ Start Coaching";
  startCaptureBtn.classList.remove("btn-capture--active");
  startCaptureBtn.disabled = false;
  captureStatus.textContent = "";
  setStatus("disconnected");
}

// ── Gateway tips WebSocket ────────────────────────────────────────────────────
// Lives in the side-panel page context (not the service worker) so Chrome's
// MV3 service-worker localhost-WS restriction does not apply.

function connectGatewayWs(gatewayWsUrl: string, callId: string): void {
  if (tipsWs) { tipsWs.close(); tipsWs = null; }

  tipsWs = new WebSocket(gatewayWsUrl);

  tipsWs.addEventListener("open", () => {
    setStatus("connected");
    console.log("[Tellr] gateway tips WS connected, call", callId);
  });

  tipsWs.addEventListener("close", (ev) => {
    console.log("[Tellr] gateway tips WS closed", ev.code, ev.reason);
    if (capturing) setStatus("disconnected");
  });

  tipsWs.addEventListener("error", (ev) => {
    console.error("[Tellr] gateway tips WS error", ev);
    setStatus("error");
  });

  tipsWs.addEventListener("message", (event: MessageEvent<string>) => {
    console.log("[Tellr] gateway message received", event.data);
    const tip = parseTipMessage(event.data);
    if (tip) {
      console.log("[Tellr] showing tip", tip.tip);
      showTip(tip);
    } else {
      console.warn("[Tellr] parseTipMessage returned null for:", event.data);
    }
  });
}

// ── Coach audio WebSocket ─────────────────────────────────────────────────────

async function startAudioCapture(streamId: string, callId: string, coachWsUrl: string): Promise<void> {
  startCaptureBtn.disabled = false;

  try {
    captureStream = await navigator.mediaDevices.getUserMedia({
      audio: {
        // @ts-expect-error Chrome-specific constraint not in the standard TS types.
        mandatory: {
          chromeMediaSource: "tab",
          chromeMediaSourceId: streamId,
        },
      },
      video: false,
    });
  } catch (err) {
    captureStatus.textContent = `Capture failed: ${String(err)}`;
    startCaptureBtn.textContent = "▶ Start Coaching";
    startCaptureBtn.disabled = false;
    return;
  }

  captureWs = new WebSocket(`${coachWsUrl}?call_id=${encodeURIComponent(callId)}`);
  captureWs.binaryType = "arraybuffer";

  captureWs.addEventListener("open", () => {
    capturing = true;
    captureStatus.textContent = `Capturing — call ${callId.slice(0, 8)}…`;
    startCaptureBtn.textContent = "■ Stop Coaching";
    startCaptureBtn.classList.add("btn-capture--active");
    console.log("[Tellr] coach audio WS connected, call", callId);
  });

  captureWs.addEventListener("close", () => {
    if (capturing) captureStatus.textContent = "Coach disconnected.";
  });

  captureWs.addEventListener("error", (ev) => {
    captureStatus.textContent = "Coach WebSocket error.";
    console.error("[Tellr] coach audio WS error", ev);
  });

  const nativeSampleRate = captureStream.getAudioTracks()[0]?.getSettings().sampleRate ?? 44_100;
  captureCtx = new AudioContext({ sampleRate: nativeSampleRate });
  // AudioContext created outside a user-gesture may start suspended; resume it.
  if (captureCtx.state === "suspended") {
    await captureCtx.resume();
  }

  const mixNode = captureCtx.createGain();
  mixNode.gain.value = 1.0;
  // Tab audio — other participants on the call.
  captureCtx.createMediaStreamSource(captureStream).connect(mixNode);
  // Mic audio — the rep's own voice (if permission was granted in the click handler).
  if (micStream) {
    captureCtx.createMediaStreamSource(micStream).connect(mixNode);
    console.log("[Tellr] mic mixed into audio stream");
  }

  const bufferSize = 4096;
  // eslint-disable-next-line @typescript-eslint/no-deprecated
  captureProcessor = captureCtx.createScriptProcessor(bufferSize, 1, 1);

  const ratio = nativeSampleRate / TARGET_SAMPLE_RATE;

  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  captureProcessor.onaudioprocess = (event: AudioProcessingEvent) => {
    if (!captureWs || captureWs.readyState !== WebSocket.OPEN) return;
    const input = event.inputBuffer.getChannelData(0);
    const outputLen = Math.floor(input.length / ratio);
    const out = new Int16Array(outputLen);
    for (let i = 0; i < outputLen; i++) {
      const v = Math.max(-1, Math.min(1, input[Math.floor(i * ratio)]));
      out[i] = v < 0 ? v * 32768 : v * 32767;
    }
    captureWs.send(out.buffer);
  };

  mixNode.connect(captureProcessor);
  captureProcessor.connect(captureCtx.destination);
}

// ── Background message listener ───────────────────────────────────────────────

chrome.runtime.onMessage.addListener((msg: ExtensionMessage) => {
  switch (msg.type) {
    case "disconnected":
      setStatus("disconnected");
      break;
    case "error":
      setStatus("error");
      break;
    case "tip":
      // Legacy path — tips now arrive directly via tipsWs, but handle just in case.
      showTip(msg.payload);
      break;
    case "capture_ready":
      // Start both connections from the side-panel page context.
      connectGatewayWs(msg.gatewayWsUrl, msg.callId);
      startAudioCapture(msg.streamId, msg.callId, msg.coachWsUrl).catch((err) => {
        captureStatus.textContent = String(err);
        startCaptureBtn.textContent = "▶ Start Coaching";
        startCaptureBtn.disabled = false;
      });
      break;
    case "capture_error":
      captureStatus.textContent = msg.message;
      startCaptureBtn.textContent = "▶ Start Coaching";
      startCaptureBtn.disabled = false;
      break;
  }
});

// ── Init ──────────────────────────────────────────────────────────────────────

loadSettings().catch(console.error);
sendToBackground({ type: "ready" });
