/** Light/dark/system preference persisted separately from session secrets. */
export type ThemePreference = "light" | "dark" | "system";
const KEY = "ehospital.theme";

export function readTheme(): ThemePreference {
  try {
    const value = window.localStorage.getItem(KEY);
    if (value === "light" || value === "dark" || value === "system") return value;
  } catch {
    // Storage may be blocked; fall back to system preference.
  }
  return "system";
}

export function applyTheme(preference: ThemePreference): void {
  const dark =
    preference === "dark" ||
    (preference === "system" && window.matchMedia?.("(prefers-color-scheme: dark)").matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  try {
    window.localStorage.setItem(KEY, preference);
  } catch {
    // Theme persistence is optional.
  }
}
