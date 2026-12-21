interface HomePageProps {
  onBrowsePaths: () => void;
  onGoPractice: () => void;
}

const STEPS = [
  {
    title: "Explore paths",
    body: "Open a curated skill path and read its challenges, objectives, and deliverables.",
  },
  {
    title: "Start a challenge",
    body: "Take the next challenge in order, or open any challenge and start it directly.",
  },
  {
    title: "Practise locally",
    body: "Prepare the challenge workspace on this machine and work through it at your own pace.",
  },
];

export function HomePage({ onBrowsePaths, onGoPractice }: HomePageProps) {
  return (
    <section className="space-y-8">
      <div className="rounded-lg border border-slate-200 bg-white p-8 shadow-sm">
        <p className="text-xs font-semibold uppercase tracking-wide text-indigo-600">Harness Skill Factory</p>
        <h2 className="mt-2 max-w-2xl text-3xl font-semibold text-slate-900">
          Practise engineering skills with clear, local feedback
        </h2>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-slate-600">
          Browse curated skill paths, open a challenge, start it directly, and prepare a local workspace. Your
          progress stays on this machine.
        </p>
        <div className="mt-6 flex flex-wrap gap-3">
          <button
            type="button"
            onClick={onBrowsePaths}
            className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
          >
            Browse skill paths
          </button>
          <button
            type="button"
            onClick={onGoPractice}
            className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Go to practice
          </button>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        {STEPS.map((step, index) => (
          <div key={step.title} className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
            <p className="text-xs font-semibold text-indigo-600">Step {index + 1}</p>
            <h3 className="mt-1 text-base font-semibold text-slate-900">{step.title}</h3>
            <p className="mt-1 text-sm leading-6 text-slate-600">{step.body}</p>
          </div>
        ))}
      </div>
    </section>
  );
}
