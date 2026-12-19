import { useState } from "react";

// The theme lives on <html data-theme="dark|light"> (set early by index.html) and in localStorage.
export function useTheme() {
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme || "dark");

  function toggle() {
    const next = theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("theme", next);
    setTheme(next);
  }

  return { theme, toggle };
}
