import { useState } from "react";

export type Theme = "light" | "dark";

/** Current theme plus a toggle, remembered per browser. index.html applies the saved value before first paint. */
export function useTheme(): { theme: Theme; toggle: () => void } {
  const [theme, setTheme] = useState<Theme>(document.documentElement.dataset.theme === "dark" ? "dark" : "light");

  const toggle = () => {
    const next: Theme = theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem("acrwin.theme", next);
    } catch {
      // Storage blocked: the choice just won't survive a reload.
    }
    setTheme(next);
  };

  return { theme, toggle };
}
