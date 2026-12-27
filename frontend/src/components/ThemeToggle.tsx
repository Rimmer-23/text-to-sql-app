import { useState } from "react";

import { currentTheme, switchTheme } from "../theme";
import { ThemeIcon } from "./icons";

export function ThemeToggle() {
  const [theme, setTheme] = useState(currentTheme);
  const next = theme === "dark" ? "light" : "dark";

  return (
    <button
      type="button"
      className="icon-button theme-toggle"
      aria-label={`Switch to ${next} theme`}
      title={`Switch to ${next} theme`}
      onClick={(event) => {
        switchTheme(next, event.currentTarget);
        setTheme(next);
      }}
    >
      <ThemeIcon />
    </button>
  );
}
