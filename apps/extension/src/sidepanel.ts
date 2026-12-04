/**
 * Tellr side-panel UI.
 *
 * Receives tips from the background service worker, renders them, and manages
 * two additional flows:
 *  1. Settings form — save gateway URL + API token to chrome.storage.local.
 *  2. Tab audio capture — getUserMedia(streamId) → AudioContext → 16 kHz PCM
 *     → binary WebSocket to coach service (free, no Recall.ai required).
 */

import type { ExtensionMessage, PanelMessage, Tip, AuthState } from "./types.js";

const TIP_LIFETIME_MS = 8_000;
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

// ── Capture state ─────────────────────────────────────────────────────────────

let captureStream: MediaStream | null = null;
let captureCtx: AudioContext | null = null;
// eslint-disable-next-line @typescript-eslint/no-explicit-any
let captureProcessor: any = null; // ScriptProcessorNode — deprecated but reliable in extension contexts
let captureWs: WebSocket | null = null;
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

/** Create a tip card DOM element. */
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
  setTimeout(() => {
    if (card.isConnected) dismissCard(card);
  }, TIP_LIFETIME_MS);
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
    // Collapse the settings panel if auth is already configured.
    settingsDetails.open = !auth.token;
  } else {
    settingsDetails.open = true; // Open by default when not configured.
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
  const stored = await chrome.storage.local.get("auth");
  const existing = (stored.auth as AuthState | undefined) ?? {} as AuthState;
  const auth: AuthState = {
    ...existing,
    token,
    gateway_url: gatewayUrl,
    // Keep existing call_id if any; reset expiry to 24 h from now.
    call_id: existing.call_id ?? "",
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
    stopLocalCapture();
  } else {
    sendToBackground({ type: "start_capture" });
    captureStatus.textContent = "Starting…";
    startCaptureBtn.textContent = "⏳ Starting…";
    startCaptureBtn.disabled = true;
  }
});

function stopLocalCapture(): void {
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
  if (captureWs) {
    captureWs.close();
    captureWs = null;
  }
  startCaptureBtn.textContent = "▶ Start Coaching";
  startCaptureBtn.classList.remove("btn-capture--active");
  startCaptureBtn.disabled = false;
  captureStatus.textContent = "";
  setStatus("disconnected");
}

async function startAudioCapture(streamId: string, callId: string, coachWsUrl: string): Promise<void> {
  startCaptureBtn.disabled = false;

  // Open MediaStream for the tab.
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

  // Open binary WebSocket to coach audio endpoint.
  captureWs = new WebSocket(`${coachWsUrl}?call_id=${encodeURIComponent(callId)}`);
  captureWs.binaryType = "arraybuffer";

  captureWs.addEventListener("open", () => {
    capturing = true;
    captureStatus.textContent = `Capturing — call ${callId.slice(0, 8)}…`;
    startCaptureBtn.textContent = "■ Stop Coaching";
    startCaptureBtn.classList.add("btn-capture--active");
  });

  captureWs.addEventListener("close", () => {
    if (capturing) captureStatus.textContent = "Coach disconnected.";
  });

  captureWs.addEventListener("error", () => {
    captureStatus.textContent = "Coach WebSocket error.";
  });

  // Build an AudioContext at the stream's native sample rate then downsample.
  const nativeSampleRate = captureStream.getAudioTracks()[0]?.getSettings().sampleRate ?? 44_100;
  captureCtx = new AudioContext({ sampleRate: nativeSampleRate });
  const source = captureCtx.createMediaStreamSource(captureStream);

  // ScriptProcessorNode is deprecated but remains the most reliable option
  // in Chrome extension side panels (AudioWorklet requires a separate .js file).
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

  source.connect(captureProcessor);
  // Connect processor to destination to keep the graph alive (Chrome requirement).
  captureProcessor.connect(captureCtx.destination);
}

// ── Background message listener ───────────────────────────────────────────────

chrome.runtime.onMessage.addListener((msg: ExtensionMessage) => {
  switch (msg.type) {
    case "connected":
      setStatus("connected");
      break;
    case "disconnected":
      setStatus("disconnected");
      break;
    case "error":
      setStatus("error");
      break;
    case "tip":
      showTip(msg.payload);
      break;
    case "capture_ready":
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
// Tell background we're ready so it resumes any active WS connection.
sendToBackground({ type: "ready" });
