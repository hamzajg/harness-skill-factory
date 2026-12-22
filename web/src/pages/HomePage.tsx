interface HomePageProps {
  onBrowsePaths: () => void;
  onGoPractice: () => void;
}

const STEPS = [
  {
    title: "Choose your path",
    body: "Open a curated skill path ordered from foundations to capstone, with the competencies each challenge builds.",
  },
  {
    title: "Practise the craft",
    body: "Take the next challenge in sequence, prepare a local workspace, and write the code yourself—with optional AI guidance bounded by the practice mode you choose.",
  },
  {
    title: "Level up with evidence",
    body: "Run declared checks, capture immutable attempts, and review evidence-based feedback. Passing is a practice milestone; revisit to turn it into durable competence.",
  },
];

export function HomePage({ onBrowsePaths, onGoPractice }: HomePageProps) {
  return (
    <section className="space-y-8">
      <div className="rounded-lg border border-slate-200 bg-white p-8 shadow-sm">
        <p className="text-xs font-semibold uppercase tracking-wide text-indigo-600">Harness Skill Factory</p>
        <h2 className="mt-2 max-w-3xl text-3xl font-semibold text-slate-900">
          Practise deliberately. Level up steadily. Write code with confidence.
        </h2>
        <p className="mt-3 max-w-3xl text-sm leading-6 text-slate-600">
          AI can produce implementation faster than ever, but understanding and judgement still belong to you. HSF
          gives you curated skill paths that build from foundations to capstone, real local workspaces, deterministic
          checks, and evidence-based feedback—so you can keep sharpening your craft and stay confident in the code
          you write.
        </p>
        <p className="mt-2 max-w-3xl text-xs text-slate-500">
          Your workspaces, attempts, and progress stay on this machine.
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
