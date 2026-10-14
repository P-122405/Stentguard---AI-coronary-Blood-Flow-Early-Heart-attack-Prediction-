/**
 * Tests for the theme choice helpers (`./theme.ts`). Storage failures must
 * never throw: a blocked or full localStorage only means the choice is not
 * remembered, the theme still applies for the page load.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { applyTheme, cssVar, nextTheme, readStoredTheme, storeTheme, THEME_STORAGE_KEY } from "./theme";

describe("theme storage", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });
  afterEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
  });

  it("defaults to system when nothing is stored", () => {
    expect(readStoredTheme()).toBe("system");
  });

  it("remembers light and dark and ignores unknown values", () => {
    storeTheme("dark");
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("dark");
    expect(readStoredTheme()).toBe("dark");
    window.localStorage.setItem(THEME_STORAGE_KEY, "sepia");
    expect(readStoredTheme()).toBe("system");
  });

  it("falls back to system when reading storage throws", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    expect(readStoredTheme()).toBe("system");
  });

  it("does not throw when writing storage fails", () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("quota");
    });
    expect(() => storeTheme("light")).not.toThrow();
  });
});

describe("theme cycle and application", () => {
  afterEach(() => {
    delete document.documentElement.dataset.theme;
  });

  it("cycles system -> light -> dark -> system", () => {
    expect(nextTheme("system")).toBe("light");
    expect(nextTheme("light")).toBe("dark");
    expect(nextTheme("dark")).toBe("system");
  });

  it("sets data-theme for light and dark and removes it for system", () => {
    applyTheme("dark");
    expect(document.documentElement.dataset.theme).toBe("dark");
    applyTheme("light");
    expect(document.documentElement.dataset.theme).toBe("light");
    applyTheme("system");
    expect(document.documentElement.dataset.theme).toBeUndefined();
  });

  it("returns the fallback when a token is not defined", () => {
    expect(cssVar("--token-that-does-not-exist", "#123456")).toBe("#123456");
  });
});
