/**
 * Tests for `resolveStreamUrl` (Phase 6 Step 3, Section 6 of the step
 * brief: "correctly handle ws://, wss://, HTTP API base URLs that need
 * conversion to WebSocket schemes, a relative ws_url returned by the
 * backend").
 */
import { describe, expect, it } from "vitest";

import { resolveStreamUrl } from "./wsUrl";

describe("resolveStreamUrl", () => {
  it("resolves a relative backend ws_url against an http localhost base to ws://", () => {
    expect(resolveStreamUrl("/simulation/abc-123/stream", "http://localhost:8000")).toBe(
      "ws://localhost:8000/simulation/abc-123/stream"
    );
  });

  it("resolves a relative backend ws_url against an https base to wss://", () => {
    expect(resolveStreamUrl("/simulation/abc-123/stream", "https://api.example.com")).toBe(
      "wss://api.example.com/simulation/abc-123/stream"
    );
  });

  it("preserves an already-absolute ws:// URL unchanged", () => {
    expect(resolveStreamUrl("ws://other-host:1234/simulation/abc-123/stream", "http://localhost:8000")).toBe(
      "ws://other-host:1234/simulation/abc-123/stream"
    );
  });

  it("preserves an already-absolute wss:// URL unchanged", () => {
    expect(resolveStreamUrl("wss://other-host/simulation/abc-123/stream", "http://localhost:8000")).toBe(
      "wss://other-host/simulation/abc-123/stream"
    );
  });

  it("converts an absolute http:// ws_url to ws://", () => {
    expect(resolveStreamUrl("http://localhost:8000/simulation/abc-123/stream", "http://localhost:8000")).toBe(
      "ws://localhost:8000/simulation/abc-123/stream"
    );
  });

  it("converts an absolute https:// ws_url to wss://", () => {
    expect(resolveStreamUrl("https://api.example.com/simulation/abc-123/stream", "http://localhost:8000")).toBe(
      "wss://api.example.com/simulation/abc-123/stream"
    );
  });

  it("defaults to the configured API base URL when none is passed explicitly", () => {
    expect(resolveStreamUrl("/simulation/abc-123/stream")).toBe("ws://localhost:8000/simulation/abc-123/stream");
  });
});
