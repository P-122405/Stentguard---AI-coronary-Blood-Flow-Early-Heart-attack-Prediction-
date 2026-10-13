import { describe, expect, it } from "vitest";

import { resolveApiBaseUrl } from "./client";

describe("resolveApiBaseUrl (single-origin build)", () => {
  it("uses the page's own origin in a production build, ignoring any configured value", () => {
    expect(resolveApiBaseUrl(undefined, true, "http://127.0.0.1:8000")).toBe("http://127.0.0.1:8000");
    expect(resolveApiBaseUrl("http://localhost:8000", true, "http://127.0.0.1:8000")).toBe("http://127.0.0.1:8000");
  });

  it("never falls back to localhost:8000 in a production build", () => {
    expect(resolveApiBaseUrl(undefined, true, "http://127.0.0.1:8000")).not.toContain("localhost");
  });

  it("keeps the development default when no value is configured", () => {
    expect(resolveApiBaseUrl(undefined, false, "http://localhost:5173")).toBe("http://localhost:8000");
    expect(resolveApiBaseUrl("", false, "http://localhost:5173")).toBe("http://localhost:8000");
  });

  it("uses the configured value in development", () => {
    expect(resolveApiBaseUrl("http://127.0.0.1:9000", false, "http://localhost:5173")).toBe("http://127.0.0.1:9000");
  });
});
