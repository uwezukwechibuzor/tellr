/**
 * Tellr side-panel UI.
 *
 * Receives tips from the background service worker, renders them in a card
 * layout, auto-dismisses them after TIP_LIFETIME_MS, and collects thumbs
 * up/down feedback.
 */

import type { ExtensionMessage, PanelMessage, Tip } from "./types.js";

const TIP_LIFETIME_MS = 8_000;
const MAX_VISIBLE_TIPS = 3;

const statusEl = document.getElementById("status")!;
const container = document.getElementById("tip-container")!;

function setStatus(state: "connected" | "disconnected" | "error"): void {
  statusEl.className = `status status--${state}`;
  statusEl.title = state;
}

function removePlaceholder(): void {
  container.querySelector(".placeholder")?.remove();
}

/** Create a tip card DOM element for the given tip. */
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

  // Remove oldest tips if over the limit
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

function sendToBackground(msg: PanelMessage): void {
  chrome.runtime.sendMessage(msg).catch(console.error);
}

// Listen for messages from the background service worker.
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
  }
});

// Tell the background we're ready so it starts (or resumes) the WS connection.
sendToBackground({ type: "ready" });
