import { useEffect, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { api } from "../api";
import type { HealthResponse } from "../types";

export type NavSection = "home" | "paths" | "practice";

interface LayoutProps {
  token: string;
  onTokenChange: (token: string) => void;
  activeNav: NavSection;
  onNavigate: (section: NavSection) => void;
  children: ReactNode;
}

export function Layout({ token, onTokenChange, activeNav, onNavigate, children }: LayoutProps) {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthFailed, setHealthFailed] = useState(false);
  const [draft, setDraft] = useState(token);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    let active = true;
    api
      .health()
      .then((value) => {
        if (active) {
          setHealth(value);
          setHealthFailed(false);
        }
      })
      .catch(() => {
        if (active) setHealthFailed(true);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    setDraft(token);
  }, [token]);

  function saveToken(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onTokenChange(draft.trim());
    setSaved(true);
    window.setTimeout(() => setSaved(false), 1500);
  }

  const navButton = (section: NavSection, label: string) => {
    const selected = activeNav === section;
    return (
      <button
        key={section}
        type="button"
        onClick={() => onNavigate(section)}
        aria-current={selected ? "page" : undefined}
        className={`rounded-md px-3 py-2 text-sm font-medium transition ${
          selected ? "bg-indigo-600 text-white" : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
        }`}
      >
        {label}
      </button>
    );
  };

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <div className="flex flex-col gap-3 py-3 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:gap-6">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-indigo-600">Harness Skill Factory</p>
                <h1 className="text-lg font-semibold text-slate-900">Excellence in the age of AI agents</h1>
              </div>
              <nav aria-label="Main" className="flex gap-1">
                {navButton("home", "Home")}
                {navButton("paths", "Skill paths")}
                {navButton("practice", "Practice")}
              </nav>
            </div>

            <div className="flex flex-col gap-1 lg:items-end">
              <form onSubmit={saveToken} className="flex items-center gap-2">
                <label htmlFor="serve-token" className="text-xs font-medium text-slate-600">
                  Write token
                </label>
                <input
                  id="serve-token"
                  type="password"
                  autoComplete="off"
                  value={draft}
                  onChange={(event) => setDraft(event.target.value)}
                  placeholder="Token printed by hsf serve"
                  className="w-48 min-w-0 rounded-md border border-slate-300 px-3 py-1.5 text-sm shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
                />
                <button
                  type="submit"
                  className="shrink-0 rounded-md bg-slate-900 px-3 py-1.5 text-sm font-medium text-white hover:bg-slate-700"
                >
                  Save
                </button>
              </form>
              <p className="text-xs text-slate-500">
                {saved
                  ? "Token saved in this browser."
                  : healthFailed
                    ? "Local API unreachable. Start it with 'hsf serve'."
                    : health
                      ? `Local API ok, hsf ${health.version}`
                      : "Checking local API..."}
              </p>
            </div>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6">{children}</main>
    </div>
  );
}
