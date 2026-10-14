/**
 * Theme choice (system / light / dark) and the helpers that let canvas code
 * read the design tokens from index.css.
 *
 * The choice is stored in localStorage under STORAGE_KEY. Every storage access
 * is wrapped in try/catch: when storage is blocked (private windows, disabled
 * site data) the choice still applies for the current page load, it just is
 * not remembered.
 */
import { useEffect, useState } from "react";

export type ThemeChoice = "system" | "light" | "dark";

export const THEME_STORAGE_KEY = "stentguard.theme";
const THEME_CHANGE_EVENT = "stentguard:themechange";
const DARK_QUERY = "(prefers-color-scheme: dark)";

export function readStoredTheme(): ThemeChoice {
  try {
    const value = window.localStorage.getItem(THEME_STORAGE_KEY);
    return value === "light" || value === "dark" ? value : "system";
  } catch {
    return "system";
  }
}

export function storeTheme(choice: ThemeChoice): void {
  try {
    window.localStorage.setItem(THEME_STORAGE_KEY, choice);
  } catch {
    // Storage unavailable: the choice still applies for this page load.
  }
}

/** Applies a choice to <html>. "system" removes the attribute so the media query decides. */
export function applyTheme(choice: ThemeChoice): void {
  const root = document.documentElement;
  if (choice === "system") {
    delete root.dataset.theme;
  } else {
    root.dataset.theme = choice;
  }
  window.dispatchEvent(new Event(THEME_CHANGE_EVENT));
}

/** The next choice in the toggle cycle: system -> light -> dark -> system. */
export function nextTheme(choice: ThemeChoice): ThemeChoice {
  if (choice === "system") return "light";
  if (choice === "light") return "dark";
  return "system";
}

/**
 * Reads a design token from the document at call time. Canvas drawing needs
 * resolved colour strings, so it cannot use var() directly. Falls back to the
 * given value when the token is missing or the style lookup is unavailable.
 */
export function cssVar(name: string, fallback: string): string {
  try {
    const value = window.getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    return value || fallback;
  } catch {
    return fallback;
  }
}

/**
 * Changes whenever the effective theme may have changed (header toggle, or the
 * system setting). Components that draw with canvas list it in their effect
 * dependencies so they repaint with the new token values.
 */
export function useThemeVersion(): number {
  const [version, setVersion] = useState(0);
  useEffect(() => {
    const bump = () => setVersion((v) => v + 1);
    window.addEventListener(THEME_CHANGE_EVENT, bump);
    let media: MediaQueryList | null = null;
    try {
      media = window.matchMedia(DARK_QUERY);
      media.addEventListener("change", bump);
    } catch {
      media = null;
    }
    return () => {
      window.removeEventListener(THEME_CHANGE_EVENT, bump);
      media?.removeEventListener("change", bump);
    };
  }, []);
  return version;
}
