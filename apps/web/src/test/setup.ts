import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

import { clearTokens } from "../shared/auth/tokens";


/** jsdom in this toolchain has no Web Storage; provide an isolated in-memory one. */
class MemoryStorage implements Storage {
  private readonly data = new Map<string, string>();

  get length(): number {
    return this.data.size;
  }
  clear(): void {
    this.data.clear();
  }
  getItem(key: string): string | null {
    return this.data.get(key) ?? null;
  }
  key(index: number): string | null {
    return [...this.data.keys()][index] ?? null;
  }
  removeItem(key: string): void {
    this.data.delete(key);
  }
  setItem(key: string, value: string): void {
    this.data.set(key, value);
  }
}

for (const name of ["localStorage", "sessionStorage"] as const) {
  let available = false;
  try {
    available = Boolean(window[name]);
  } catch {
    available = false;
  }
  if (!available) {
    Object.defineProperty(window, name, { value: new MemoryStorage(), configurable: true });
  }
}

afterEach(() => {
  cleanup();
  clearTokens();
  try { window.localStorage?.clear(); } catch { /* storage may be blocked */ }
  try { window.sessionStorage?.clear(); } catch { /* storage may be blocked */ }
});

// jsdom does not implement matchMedia; the theme toggle reads it on mount.
Object.defineProperty(window, "matchMedia", {
  writable: true,
  value: vi.fn().mockImplementation((query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: vi.fn(),
    removeListener: vi.fn(),
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    dispatchEvent: vi.fn(),
  })),
});
