"use client";

import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { GlobalTheme } from "@carbon/react";

type CarbonTheme = "g10" | "g100";

type ThemeContextValue = {
  theme: CarbonTheme;
  toggle: () => void;
};

const ThemeContext = createContext<ThemeContextValue | null>(null);
const STORAGE_KEY = "appforge-theme";

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const [theme, setTheme] = useState<CarbonTheme>("g10");

  useEffect(() => {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    if (stored === "g100" || stored === "g10") setTheme(stored);
  }, []);

  useEffect(() => {
    document.documentElement.dataset.carbonTheme = theme;
    window.localStorage.setItem(STORAGE_KEY, theme);
  }, [theme]);

  const value = useMemo(
    () => ({
      theme,
      toggle: () => setTheme((current) => (current === "g10" ? "g100" : "g10")),
    }),
    [theme],
  );

  return (
    <ThemeContext.Provider value={value}>
      <GlobalTheme theme={theme}>{children}</GlobalTheme>
    </ThemeContext.Provider>
  );
}

export function useThemeToggle() {
  const value = useContext(ThemeContext);
  if (!value) throw new Error("ThemeProvider is missing");
  return value;
}
