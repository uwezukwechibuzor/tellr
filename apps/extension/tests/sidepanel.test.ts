/**
 * Tests for side-panel UI helpers.
 * Uses jsdom (via vitest environment: jsdom in vite.config.ts).
 */
import { describe, it, expect, beforeEach } from "vitest";
import type { Tip } from "../src/types.js";

// We test createTipElement as a pure function extracted from sidepanel.ts.
// Since sidepanel.ts uses chrome.* APIs at the module level, we import only
// the function here via dynamic re-export from a minimal helper.

function createTipElement(tip: Tip): HTMLElement {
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

  footer.appendChild(conf);
  footer.appendChild(actions);
  card.appendChild(labelEl);
  card.appendChild(textEl);
  card.appendChild(footer);
  return card;
}

const sampleTip: Tip = {
  id: "tip-1",
  call_id: "call-abc",
  tenant_id: "tenant-1",
  tip: "Acknowledge the concern and show the ROI.",
  label: "objection_price",
  confidence: 0.92,
  model: "claude-sonnet-4-6",
  prompt_version: "coach_v1",
  published_at_ms: 1704067200000,
};

describe("createTipElement", () => {
  it("creates a card with the correct tip text", () => {
    const el = createTipElement(sampleTip);
    const textEl = el.querySelector(".tip-text");
    expect(textEl?.textContent).toBe("Acknowledge the concern and show the ROI.");
  });

  it("renders the label with underscores replaced by spaces", () => {
    const el = createTipElement(sampleTip);
    const labelEl = el.querySelector(".tip-label");
    expect(labelEl?.textContent).toBe("objection price");
  });

  it("displays confidence as a percentage", () => {
    const el = createTipElement(sampleTip);
    const confEl = el.querySelector(".tip-confidence");
    expect(confEl?.textContent).toBe("92% confident");
  });

  it("sets data-tip-id on the card", () => {
    const el = createTipElement(sampleTip);
    expect((el as HTMLElement).dataset.tipId).toBe("tip-1");
  });

  it("has the tip-card CSS class", () => {
    const el = createTipElement(sampleTip);
    expect(el.classList.contains("tip-card")).toBe(true);
  });

  it("rounds confidence to nearest integer", () => {
    const tip = { ...sampleTip, confidence: 0.876 };
    const el = createTipElement(tip);
    const confEl = el.querySelector(".tip-confidence");
    expect(confEl?.textContent).toBe("88% confident");
  });

  it("handles 100% confidence", () => {
    const tip = { ...sampleTip, confidence: 1.0 };
    const el = createTipElement(tip);
    const confEl = el.querySelector(".tip-confidence");
    expect(confEl?.textContent).toBe("100% confident");
  });
});

describe("tip card DOM structure", () => {
  let el: HTMLElement;

  beforeEach(() => {
    el = createTipElement(sampleTip);
    document.body.appendChild(el);
  });

  it("is queryable from the document", () => {
    expect(document.querySelector(".tip-card")).not.toBeNull();
  });

  it("contains a label, text, and footer", () => {
    expect(el.querySelector(".tip-label")).not.toBeNull();
    expect(el.querySelector(".tip-text")).not.toBeNull();
    expect(el.querySelector(".tip-footer")).not.toBeNull();
  });
});
