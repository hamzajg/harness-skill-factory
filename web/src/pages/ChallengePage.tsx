import { useState } from "react";
import { ApiError, api, isApiErrorCode, toApiError } from "../api";
import { ErrorBanner, Loading, Pill } from "../components/Feedback";
import { useLoad } from "../hooks";
import type { AssignmentResponse, ChallengeDetail } from "../types";

interface ChallengePageProps {
  challengeId: string;
  onBack: () => void;
  onGoPractice: () => void;
}

interface ChallengePageData {
  challenge: ChallengeDetail;
  activeAssignment: AssignmentResponse | null;
}

export function ChallengePage({ challengeId, onBack, onGoPractice }: ChallengePageProps) {
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<ApiError | null>(null);

  const { data, error, loading } = useLoad<ChallengePageData>(async () => {
    const challenge = await api.getChallenge(challengeId);
    let activeAssignment: AssignmentResponse | null = null;
    try {
      activeAssignment = await api.currentAssignment();
    } catch (err) {
      // With no selected path there is also no active assignment; the challenge
      // itself can still be viewed.
      if (!isApiErrorCode(err, "no_active_assignment") && !isApiErrorCode(err, "no_selected_path")) {
        throw err;
      }
    }
    return { challenge, activeAssignment };
  }, [challengeId]);

  if (loading && data === null) {
    return (
      <section className="space-y-4">
        <button type="button" onClick={onBack} className="text-sm font-medium text-indigo-600 hover:text-indigo-800">
          Back
        </button>
        <Loading label="Loading challenge..." />
      </section>
    );
  }

  if (data === null) {
    return (
      <section className="space-y-4">
        <button type="button" onClick={onBack} className="text-sm font-medium text-indigo-600 hover:text-indigo-800">
          Back
        </button>
        <ErrorBanner error={error} />
      </section>
    );
  }

  const { challenge, activeAssignment } = data;
  const isActive = activeAssignment !== null && activeAssignment.challenge_id === challenge.id;

  async function startChallenge() {
    setBusy(true);
    setActionError(null);
    try {
      await api.startChallenge(challengeId);
      onGoPractice();
    } catch (err) {
      setActionError(toApiError(err, "Could not start this challenge."));
      setBusy(false);
    }
  }

  return (
    <section className="space-y-6">
      <button type="button" onClick={onBack} className="text-sm font-medium text-indigo-600 hover:text-indigo-800">
        Back
      </button>

      <div className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <p className="text-xs font-medium text-indigo-600">
              {challenge.skill_id} · #{challenge.sequence}
            </p>
            <h2 className="mt-1 text-2xl font-semibold text-slate-900">{challenge.title}</h2>
            <p className="mt-1 text-xs text-slate-500">
              {challenge.id} · v{challenge.version} · {challenge.type} · {challenge.difficulty} · ~
              {challenge.estimated_minutes} min
            </p>
          </div>
          {isActive ? (
            <button
              type="button"
              onClick={onGoPractice}
              className="shrink-0 rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
            >
              Active challenge · go to practice
            </button>
          ) : (
            <button
              type="button"
              disabled={busy}
              onClick={startChallenge}
              className="shrink-0 rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {busy ? "Starting..." : "Start this challenge"}
            </button>
          )}
        </div>
        <div className="mt-4">
          <ErrorBanner error={actionError} />
        </div>
        <p className="mt-4 text-sm leading-6 text-slate-700">{challenge.summary}</p>
        <p className="mt-2 text-xs text-slate-500">
          Work through the challenge yourself in the prepared workspace. Checks and assessment will give you
          evidence for your next iteration—not a final verdict on your ability.
        </p>
        <div className="mt-4 flex flex-wrap gap-2">
          {challenge.practice_modes.map((mode) => (
            <Pill key={mode}>{mode}</Pill>
          ))}
          {challenge.tags.map((tag) => (
            <Pill key={tag}>{`#${tag}`}</Pill>
          ))}
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <div className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
            <h3 className="text-base font-semibold text-slate-900">Problem statement</h3>
            {challenge.problem_html !== null ? (
              // The local API renders the Markdown with raw HTML disabled, so
              // challenge content cannot inject markup.
              <div className="problem-html mt-3" dangerouslySetInnerHTML={{ __html: challenge.problem_html }} />
            ) : (
              <p className="mt-3 text-sm text-slate-500">This challenge does not declare a problem statement asset.</p>
            )}
          </div>
        </div>

        <div className="space-y-6">
          <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
            <h3 className="text-base font-semibold text-slate-900">Objectives</h3>
            <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-slate-700">
              {challenge.objectives.map((objective) => (
                <li key={objective}>{objective}</li>
              ))}
            </ul>
          </div>

          {challenge.constraints.length > 0 && (
            <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
              <h3 className="text-base font-semibold text-slate-900">Constraints</h3>
              <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-slate-700">
                {challenge.constraints.map((constraint) => (
                  <li key={constraint}>{constraint}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
            <h3 className="text-base font-semibold text-slate-900">Deliverables</h3>
            <ul className="mt-3 space-y-3">
              {challenge.deliverables.map((deliverable) => (
                <li key={deliverable.id}>
                  <p className="text-sm font-medium text-slate-800">
                    {deliverable.id}{" "}
                    <span className="text-xs font-normal text-slate-500">
                      ({deliverable.required ? "required" : "optional"})
                    </span>
                  </p>
                  <p className="text-xs text-slate-600">{deliverable.description}</p>
                  {deliverable.path && <p className="mt-0.5 break-all text-xs text-slate-500">{deliverable.path}</p>}
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>
    </section>
  );
}
