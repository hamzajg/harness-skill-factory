import { useState } from "react";
import { ApiError, api, isApiErrorCode, toApiError } from "../api";
import { ErrorBanner, Loading, Notice, Pill, StateBadge } from "../components/Feedback";
import { useLoad } from "../hooks";
import type { ProgressResponse, SkillDetail, SkillList } from "../types";

interface SkillsPageProps {
  onOpenSkill: (skillId: string) => void;
}

export function SkillsPage({ onOpenSkill }: SkillsPageProps) {
  const { data, error, loading, reload } = useLoad<SkillList>(() => api.listSkills(), []);

  return (
    <section className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold text-slate-900">Skill paths</h2>
        <p className="mt-1 text-sm text-slate-600">
          Choose a path to level up step by step. Each one runs from foundations to capstone and names the
          competencies you build, so you always know what to practise next.
        </p>
      </div>

      {loading && data === null && <Loading label="Loading skill paths..." />}
      <ErrorBanner error={error} />
      {error !== null && (
        <button
          type="button"
          onClick={reload}
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          Try again
        </button>
      )}

      {data !== null && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {data.items.map((skill) => (
            <button
              key={skill.id}
              type="button"
              onClick={() => onOpenSkill(skill.id)}
              className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-5 text-left shadow-sm transition hover:border-indigo-300 hover:shadow-md"
            >
              <div>
                <p className="text-xs font-medium text-indigo-600">{skill.domain}</p>
                <h3 className="mt-1 text-base font-semibold text-slate-900">{skill.title}</h3>
                <p className="mt-1 break-all text-xs text-slate-500">{skill.id}</p>
              </div>
              <div className="flex flex-wrap gap-2">
                <Pill>{`${skill.challenge_count} challenges`}</Pill>
                <Pill>{`v${skill.version}`}</Pill>
              </div>
              <p className="text-xs text-slate-500">{skill.practice_modes.join(", ") || "no practice modes"}</p>
            </button>
          ))}
        </div>
      )}
    </section>
  );
}

interface SkillPageProps {
  skillId: string;
  onBack: () => void;
  onOpenChallenge: (challengeId: string) => void;
  onGoPractice: () => void;
}

interface SkillPageData {
  skill: SkillDetail;
  selectedSkillId: string | null;
  progress: ProgressResponse;
}

export function SkillPage({ skillId, onBack, onOpenChallenge, onGoPractice }: SkillPageProps) {
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<ApiError | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const { data, error, loading, reload } = useLoad<SkillPageData>(async () => {
    const skill = await api.getSkill(skillId);
    let selectedSkillId: string | null = null;
    try {
      selectedSkillId = (await api.currentPath()).skill.id;
    } catch (err) {
      if (!isApiErrorCode(err, "no_selected_path")) {
        throw err;
      }
    }
    const progress = await api.progress(skillId);
    return { skill, selectedSkillId, progress };
  }, [skillId]);

  async function selectPath() {
    setBusy(true);
    setActionError(null);
    setMessage(null);
    try {
      await api.selectPath(skillId);
      setMessage("Path selected. Head to Practice to take the next challenge and keep leveling up.");
      reload();
    } catch (err) {
      setActionError(toApiError(err, "Could not select this path."));
    } finally {
      setBusy(false);
    }
  }

  const selected = data?.selectedSkillId === skillId;
  const stateById = new Map<string, string>();
  for (const entry of data?.progress.challenges ?? []) {
    stateById.set(entry.challenge_id, entry.state);
  }

  return (
    <section className="space-y-6">
      <button
        type="button"
        onClick={onBack}
        className="text-sm font-medium text-indigo-600 hover:text-indigo-800"
      >
        Back to skill paths
      </button>

      {loading && data === null && <Loading label="Loading skill path..." />}
      <ErrorBanner error={error} />

      {data !== null && (
        <>
          <div className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
            <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
              <div>
                <p className="text-xs font-medium text-indigo-600">{data.skill.domain}</p>
                <h2 className="mt-1 text-2xl font-semibold text-slate-900">{data.skill.title}</h2>
                <p className="mt-1 break-all text-xs text-slate-500">
                  {data.skill.id} · v{data.skill.version} · {data.skill.progression_strategy}
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                {selected ? (
                  <span className="inline-flex items-center rounded-md bg-indigo-50 px-3 py-2 text-sm font-medium text-indigo-700">
                    Selected path
                  </span>
                ) : (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={selectPath}
                    className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {busy ? "Selecting..." : "Select this path"}
                  </button>
                )}
                {selected && (
                  <button
                    type="button"
                    onClick={onGoPractice}
                    className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700"
                  >
                    Go to practice
                  </button>
                )}
              </div>
            </div>
            <p className="mt-4 text-sm leading-6 text-slate-700">{data.skill.description}</p>
            {data.skill.target_audience && (
              <p className="mt-2 text-xs text-slate-500">For: {data.skill.target_audience}</p>
            )}
            <div className="mt-4 flex flex-wrap gap-2">
              {data.skill.practice_modes.map((mode) => (
                <Pill key={mode}>{mode}</Pill>
              ))}
            </div>
          </div>

          <div className="space-y-3">
            <ErrorBanner error={actionError} />
            <Notice message={message} />
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <div className="space-y-6 lg:col-span-2">
              <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
                <h3 className="text-base font-semibold text-slate-900">Challenges</h3>
                <p className="mt-1 text-xs text-slate-500">
                  Ordered from foundations to capstone. The progression engine picks the next eligible challenge in
                  sequence. Open any challenge to read what it asks of you and start it directly.
                </p>
                <ol className="mt-4 space-y-2">
                  {data.skill.challenges.map((challenge) => (
                    <li key={challenge.id}>
                      <button
                        type="button"
                        onClick={() => onOpenChallenge(challenge.id)}
                        className="flex w-full items-center gap-3 rounded-md border border-slate-200 px-4 py-3 text-left transition hover:border-indigo-300 hover:bg-indigo-50/40"
                      >
                        <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-slate-100 text-xs font-semibold text-slate-600">
                          {challenge.sequence}
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block text-sm font-medium text-slate-900">{challenge.title}</span>
                          <span className="block text-xs text-slate-500">
                            {challenge.id} · {challenge.difficulty} · ~{challenge.estimated_minutes} min
                          </span>
                        </span>
                        <StateBadge state={stateById.get(challenge.id) ?? "not_started"} />
                      </button>
                    </li>
                  ))}
                </ol>
              </div>
            </div>

            <div className="space-y-6">
              <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
                <h3 className="text-base font-semibold text-slate-900">What you will be able to do</h3>
                <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-slate-700">
                  {data.skill.learning_outcomes.map((outcome) => (
                    <li key={outcome}>{outcome}</li>
                  ))}
                </ul>
              </div>
              <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
                <h3 className="text-base font-semibold text-slate-900">Competencies you build</h3>
                <ul className="mt-3 space-y-3">
                  {data.skill.competencies.map((competency) => (
                    <li key={competency.id}>
                      <p className="text-sm font-medium text-slate-800">{competency.title}</p>
                      <p className="text-xs text-slate-500">{competency.dimensions.join(", ")}</p>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </>
      )}
    </section>
  );
}
