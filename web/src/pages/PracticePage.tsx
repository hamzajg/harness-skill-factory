import { useState } from "react";
import { ApiError, api, isApiErrorCode, toApiError } from "../api";
import { ErrorBanner, Loading, Notice, StateBadge } from "../components/Feedback";
import { useLoad } from "../hooks";
import type {
  AssignmentResponse,
  ChallengeDetail,
  PathResponse,
  ProgressResponse,
  WorkspacePrepareResponse,
} from "../types";

interface PracticePageProps {
  onBrowsePaths: () => void;
  onOpenChallenge: (challengeId: string) => void;
}

interface PracticeData {
  path: PathResponse | null;
  progress: ProgressResponse | null;
  assignment: AssignmentResponse | null;
  challenge: ChallengeDetail | null;
}

export function PracticePage({ onBrowsePaths, onOpenChallenge }: PracticePageProps) {
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<ApiError | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [prepared, setPrepared] = useState<WorkspacePrepareResponse | null>(null);

  const { data, error, loading, reload } = useLoad<PracticeData>(async () => {
    let path: PathResponse | null = null;
    let progress: ProgressResponse | null = null;
    let assignment: AssignmentResponse | null = null;
    let challenge: ChallengeDetail | null = null;

    try {
      path = await api.currentPath();
      progress = await api.progress();
    } catch (err) {
      if (!isApiErrorCode(err, "no_selected_path")) {
        throw err;
      }
    }

    if (path !== null) {
      try {
        assignment = await api.currentAssignment();
      } catch (err) {
        if (!isApiErrorCode(err, "no_active_assignment")) {
          throw err;
        }
      }
    }

    if (assignment !== null) {
      try {
        challenge = await api.getChallenge(assignment.challenge_id);
      } catch {
        challenge = null;
      }
    }

    return { path, progress, assignment, challenge };
  }, []);

  async function assignNext() {
    setBusy(true);
    setActionError(null);
    setMessage(null);
    setPrepared(null);
    try {
      const assignment = await api.createAssignment(null);
      setMessage(`Assignment ${assignment.assignment_id} created for ${assignment.challenge_id}.`);
      reload();
    } catch (err) {
      setActionError(toApiError(err, "Could not assign the next challenge."));
    } finally {
      setBusy(false);
    }
  }

  async function prepareWorkspace(assignmentId: string) {
    setBusy(true);
    setActionError(null);
    setMessage(null);
    try {
      const result = await api.prepareWorkspace(assignmentId);
      setPrepared(result);
    } catch (err) {
      setActionError(toApiError(err, "Could not prepare the workspace."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold text-slate-900">Practice</h2>
        <p className="mt-1 text-sm text-slate-600">
          Your selected path, progress, and active assignment. Take the next challenge in sequence, then prepare
          its local workspace and practise the craft in your own editor.
        </p>
      </div>

      {loading && data === null && <Loading label="Loading practice state..." />}
      <ErrorBanner error={error} />

      {data !== null && data.path === null && (
        <div className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
          <h3 className="text-base font-semibold text-slate-900">Pick a path to start leveling up</h3>
          <p className="mt-1 text-sm text-slate-600">
            Choose a skill path first. HSF will then assign the next challenge in sequence—from foundations to
            capstone—so each step builds on the last.
          </p>
          <button
            type="button"
            onClick={onBrowsePaths}
            className="mt-4 rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
          >
            Browse skill paths
          </button>
        </div>
      )}

      {data !== null && data.path !== null && (
        <>
          <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <p className="text-xs font-medium text-indigo-600">Selected path</p>
                <h3 className="text-lg font-semibold text-slate-900">{data.path.skill.title}</h3>
                <p className="break-all text-xs text-slate-500">{data.path.skill.id}</p>
              </div>
              <button
                type="button"
                onClick={onBrowsePaths}
                className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Browse paths
              </button>
            </div>
          </div>

          <div className="space-y-3">
            <ErrorBanner error={actionError} />
            <Notice message={message} />
            {prepared !== null && (
              <div className="rounded-md border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
                <p className="font-medium">{prepared.message}</p>
                {prepared.copied.length > 0 && (
                  <p className="mt-1 text-xs">Copied: {prepared.copied.join(", ")}</p>
                )}
                {prepared.preserved.length > 0 && (
                  <p className="mt-1 text-xs">Preserved your existing edits: {prepared.preserved.join(", ")}</p>
                )}
              </div>
            )}
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
              <h3 className="text-base font-semibold text-slate-900">Progress</h3>
              <ol className="mt-4 space-y-2">
                {(data.progress?.challenges ?? []).map((entry) => (
                  <li key={entry.challenge_id}>
                    <button
                      type="button"
                      onClick={() => onOpenChallenge(entry.challenge_id)}
                      className="flex w-full items-center gap-3 rounded-md border border-slate-200 px-3 py-2 text-left transition hover:border-indigo-300 hover:bg-indigo-50/40"
                    >
                      <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-slate-100 text-xs font-semibold text-slate-600">
                        {entry.sequence}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm font-medium text-slate-900">{entry.title}</span>
                        <span className="block text-xs text-slate-500">{entry.challenge_id}</span>
                      </span>
                      <StateBadge state={entry.state} />
                    </button>
                  </li>
                ))}
              </ol>
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
              <h3 className="text-base font-semibold text-slate-900">Active assignment</h3>

              {data.assignment === null ? (
                <div className="mt-3 space-y-3">
                  <p className="text-sm text-slate-600">
                    No challenge is active. HSF picks the next eligible challenge deterministically from your path,
                    in progression order.
                  </p>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={assignNext}
                    className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {busy ? "Assigning..." : "Assign next challenge"}
                  </button>
                </div>
              ) : (
                <div className="mt-3 space-y-4">
                  <div>
                    <p className="text-base font-semibold text-slate-900">
                      {data.challenge?.title ?? data.assignment.challenge_id}
                    </p>
                    <p className="text-xs text-slate-500">
                      {data.assignment.challenge_id} · v{data.assignment.challenge_version} ·{" "}
                      {data.assignment.status}
                    </p>
                  </div>
                  <dl className="grid grid-cols-2 gap-2 text-xs text-slate-600">
                    <div>
                      <dt className="font-medium text-slate-500">Assignment</dt>
                      <dd className="break-all">{data.assignment.assignment_id}</dd>
                    </div>
                    <div>
                      <dt className="font-medium text-slate-500">Practice mode</dt>
                      <dd>{data.assignment.practice_mode}</dd>
                    </div>
                    <div>
                      <dt className="font-medium text-slate-500">Created</dt>
                      <dd>{data.assignment.created_at}</dd>
                    </div>
                    <div>
                      <dt className="font-medium text-slate-500">Submissions</dt>
                      <dd>{data.assignment.submission_count}</dd>
                    </div>
                  </dl>
                  {data.assignment.decisions.length > 0 && (
                    <div className="text-xs text-slate-600">
                      <p className="font-medium text-slate-500">Decisions</p>
                      <ul className="mt-1 space-y-1">
                        {data.assignment.decisions.map((decision, index) => (
                          <li key={`${decision.timestamp}-${index}`}>
                            {decision.action}
                            {decision.reason ? ` — ${decision.reason}` : ""}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => prepareWorkspace(data.assignment!.assignment_id)}
                      className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      {busy ? "Preparing..." : "Take it: prepare workspace"}
                    </button>
                    <button
                      type="button"
                      onClick={() => onOpenChallenge(data.assignment!.challenge_id)}
                      className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                    >
                      View challenge
                    </button>
                  </div>
                  <p className="text-xs text-slate-500">
                    Preparing copies the declared starter files into your local workspace and never overwrites your
                    edits. Run checks, capture a submission, and review feedback from the CLI or an MCP host; this
                    browser view covers choosing paths, starting challenges, and preparing workspaces.
                  </p>
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </section>
  );
}
