/**
 * Header control for the colour theme. Cycles system -> light -> dark and
 * remembers the choice (see `theme.ts`). It is always visible, so the user can
 * pick the theme from any view.
 */
import { useEffect, useState } from "react";

import { applyTheme, nextTheme, readStoredTheme, storeTheme, type ThemeChoice } from "../theme";

const LABELS: Record<ThemeChoice, string> = {
  system: "System",
  light: "Light",
  dark: "Dark",
};

export function ThemeToggle() {
  const [choice, setChoice] = useState<ThemeChoice>(() => readStoredTheme());

  useEffect(() => {
    applyTheme(choice);
  }, [choice]);

  const handleClick = () => {
    const next = nextTheme(choice);
    storeTheme(next);
    setChoice(next);
  };

  return (
    <button
      type="button"
      className="btn theme-toggle"
      onClick={handleClick}
      data-testid="theme-toggle"
      data-theme-choice={choice}
      aria-label={`Colour theme: ${LABELS[choice]}. Activate to switch to ${LABELS[nextTheme(choice)]}.`}
    >
      Theme: {LABELS[choice]}
    </button>
  );
}
