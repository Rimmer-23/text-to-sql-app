import { prefersReducedMotion } from "./motion";

export type Theme = "light" | "dark";

// The initial theme is set by the inline script in index.html, before the first paint.
const STORAGE_KEY = "textToSql.theme";

export function currentTheme(): Theme {
  return document.documentElement.dataset.theme === "dark" ? "dark" : "light";
}

/** Switches the theme; where supported, the new one spreads as a circle from `origin`. */
export function switchTheme(theme: Theme, origin: Element): void {
  try {
    localStorage.setItem(STORAGE_KEY, theme);
  } catch {
    // Storage is blocked: the choice lasts until the page is reloaded.
  }
  const apply = () => {
    document.documentElement.dataset.theme = theme;
  };
  if (!document.startViewTransition || prefersReducedMotion()) {
    apply();
    return;
  }

  const box = origin.getBoundingClientRect();
  const x = box.left + box.width / 2;
  const y = box.top + box.height / 2;
  const radius = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
  document.startViewTransition(apply).ready.then(
    () =>
      document.documentElement.animate(
        { clipPath: [`circle(0 at ${x}px ${y}px)`, `circle(${radius}px at ${x}px ${y}px)`] },
        {
          duration: 550,
          easing: "cubic-bezier(0.65, 0, 0.35, 1)",
          pseudoElement: "::view-transition-new(root)",
        },
      ),
    () => {}, // skipped, e.g. the tab is hidden; the theme itself has still changed
  );
}
