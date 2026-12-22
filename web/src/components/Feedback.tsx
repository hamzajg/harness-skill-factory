import type { ApiError } from "../api";

export function Loading({ label = "Loading..." }: { label?: string }) {
  return <p className="text-sm text-slate-500">{label}</p>;
}

export function ErrorBanner({ error }: { error: ApiError | null }) {
  if (error === null) {
    return null;
  }
  return (
    <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
      <p className="font-medium">{error.code}</p>
      <p>{error.message}</p>
    </div>
  );
}

export function Notice({ message }: { message: string | null }) {
  if (message === null) {
    return null;
  }
  return (
    <div className="rounded-md border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
      {message}
    </div>
  );
}

const STATE_STYLES: Record<string, string> = {
  not_started: "bg-slate-100 text-slate-600",
  active: "bg-indigo-100 text-indigo-800",
  continued: "bg-sky-100 text-sky-800",
  completed: "bg-emerald-100 text-emerald-800",
  skipped: "bg-amber-100 text-amber-800",
  revisit: "bg-amber-100 text-amber-800",
  abandoned: "bg-rose-100 text-rose-800",
};

const STATE_LABELS: Record<string, string> = {
  not_started: "not started",
  active: "in progress",
  continued: "continued",
  completed: "completed",
  skipped: "skipped",
  revisit: "revisit later",
  abandoned: "left aside",
};

export function StateBadge({ state }: { state: string }) {
  const style = STATE_STYLES[state] ?? "bg-slate-100 text-slate-700";
  const label = STATE_LABELS[state] ?? state.replace(/_/g, " ");
  return (
    <span className={`inline-flex shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ${style}`}>
      {label}
    </span>
  );
}

export function Pill({ children }: { children: string }) {
  return (
    <span className="inline-flex rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">
      {children}
    </span>
  );
}
