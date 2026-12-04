/**
 * Tests for pure utility functions in src/types.ts.
 * No browser APIs required — runs in jsdom.
 */
import { describe, it, expect } from "vitest";
import { makeWsUrl, parseTipMessage, tipWordCount } from "../src/types.js";

describe("makeWsUrl", () => {
  it("constructs a valid WebSocket URL", () => {
    const url = makeWsUrl("ws://localhost:8081", "call-123", "tok.en.here");
    expect(url).toContain("ws://localhost:8081/ws");
    expect(url).toContain("call_id=call-123");
    expect(url).toContain("token=tok.en.here");
    expect(url).toContain("last_id=0-0");
  });

  it("strips trailing slash from gatewayUrl", () => {
    const url = makeWsUrl("ws://localhost:8081/", "c1", "t");
    expect(url).not.toContain("//ws");
    expect(url).toContain("/ws?");
  });

  it("encodes special characters in call_id", () => {
    const url = makeWsUrl("ws://localhost:8081", "call with spaces", "tok");
    // encodeURIComponent encodes spaces as %20
    expect(url).toContain("call_id=call%20with%20spaces");
  });

  it("passes through custom last_id", () => {
    const url = makeWsUrl("ws://localhost:8081", "c1", "t", "1234567890-0");
    expect(url).toContain("last_id=1234567890-0");
  });

  it("works with wss:// scheme", () => {
    const url = makeWsUrl("wss://gateway.example.com", "c1", "t");
    expect(url.startsWith("wss://")).toBe(true);
  });
});

describe("parseTipMessage", () => {
  const validTip = JSON.stringify({
    id: "tip-1",
    call_id: "c1",
    tenant_id: "t1",
    tip: "Acknowledge the concern and show the ROI.",
    label: "objection_price",
    confidence: 0.92,
    model: "claude-sonnet-4-6",
    prompt_version: "coach_v1",
    published_at_ms: 1704067200000,
  });

  it("parses a valid tip JSON string", () => {
    const tip = parseTipMessage(validTip);
    expect(tip).not.toBeNull();
    expect(tip!.id).toBe("tip-1");
    expect(tip!.confidence).toBe(0.92);
  });

  it("returns null for empty string", () => {
    expect(parseTipMessage("")).toBeNull();
  });

  it("returns null for non-JSON input", () => {
    expect(parseTipMessage("not json")).toBeNull();
  });

  it("returns null when required fields are missing", () => {
    const noId = JSON.stringify({ tip: "hi", confidence: 0.9, published_at_ms: 1 });
    expect(parseTipMessage(noId)).toBeNull();
  });

  it("returns null when confidence is not a number", () => {
    const bad = JSON.stringify({ id: "t1", tip: "hi", confidence: "high", published_at_ms: 1 });
    expect(parseTipMessage(bad)).toBeNull();
  });
});

describe("tipWordCount", () => {
  it("counts words correctly", () => {
    expect(tipWordCount("Acknowledge the concern and show ROI")).toBe(6);
  });

  it("handles multiple spaces", () => {
    expect(tipWordCount("one   two   three")).toBe(3);
  });

  it("handles leading/trailing whitespace", () => {
    expect(tipWordCount("  hello world  ")).toBe(2);
  });

  it("returns 0 for empty string", () => {
    expect(tipWordCount("")).toBe(0);
  });

  it("returns 1 for a single word", () => {
    expect(tipWordCount("word")).toBe(1);
  });
});
