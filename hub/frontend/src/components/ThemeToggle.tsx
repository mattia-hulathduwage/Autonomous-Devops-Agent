import { useTheme } from "../lib/useTheme";

/** Light/dark switch as a plain button (used on the login page). */
export function ThemeToggle() {
  const { theme, toggle } = useTheme();
  return (
    <button type="button" className="secondary" style={{ marginRight: 0 }} onClick={toggle}>
      {theme === "dark" ? "Light theme" : "Dark theme"}
    </button>
  );
}
