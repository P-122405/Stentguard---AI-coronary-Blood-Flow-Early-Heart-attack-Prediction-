/**
 * Tests for the header theme toggle (`./ThemeToggle.tsx`): it cycles the
 * choice, applies it to <html>, remembers it, and keeps working when storage
 * is unavailable.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";

import { ThemeToggle } from "./ThemeToggle";
import { THEME_STORAGE_KEY } from "../theme";

describe("ThemeToggle", () => {
  beforeEach(() => {
    window.localStorage.clear();
    delete document.documentElement.dataset.theme;
  });
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    window.localStorage.clear();
    delete document.documentElement.dataset.theme;
  });

  it("starts on System when nothing is stored", () => {
    render(<ThemeToggle />);
    expect(screen.getByTestId("theme-toggle").textContent).toBe("Theme: System");
  });

  it("cycles the theme, applies it, and remembers it", () => {
    render(<ThemeToggle />);
    const button = screen.getByTestId("theme-toggle");

    fireEvent.click(button);
    expect(button.textContent).toBe("Theme: Light");
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("light");

    fireEvent.click(button);
    expect(button.textContent).toBe("Theme: Dark");
    expect(document.documentElement.dataset.theme).toBe("dark");

    fireEvent.click(button);
    expect(button.textContent).toBe("Theme: System");
    expect(document.documentElement.dataset.theme).toBeUndefined();
  });

  it("restores the stored choice on mount", () => {
    window.localStorage.setItem(THEME_STORAGE_KEY, "dark");
    render(<ThemeToggle />);
    expect(screen.getByTestId("theme-toggle").textContent).toBe("Theme: Dark");
    expect(document.documentElement.dataset.theme).toBe("dark");
  });

  it("still switches the theme when storage throws", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    render(<ThemeToggle />);
    const button = screen.getByTestId("theme-toggle");
    fireEvent.click(button);
    expect(button.textContent).toBe("Theme: Light");
    expect(document.documentElement.dataset.theme).toBe("light");
  });
});
