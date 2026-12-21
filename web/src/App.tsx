import { useEffect, useState } from "react";
import { getToken, setToken } from "./api";
import { Layout } from "./components/Layout";
import type { NavSection } from "./components/Layout";
import { ChallengePage } from "./pages/ChallengePage";
import { HomePage } from "./pages/HomePage";
import { PracticePage } from "./pages/PracticePage";
import { SkillPage, SkillsPage } from "./pages/PathsPage";

type View =
  | { kind: "home" }
  | { kind: "paths" }
  | { kind: "skill"; skillId: string }
  | { kind: "challenge"; challengeId: string; backTo: string }
  | { kind: "practice" };

const HOME_ROUTE = "/";
const PATHS_ROUTE = "/paths";
const PRACTICE_ROUTE = "/practice";

/** Encode a skill id for a URL path while keeping its slash separators readable. */
function encodeSkillId(skillId: string): string {
  return skillId.split("/").map(encodeURIComponent).join("/");
}

function decodeSkillId(raw: string): string | null {
  try {
    return raw.split("/").map(decodeURIComponent).join("/");
  } catch {
    return null;
  }
}

function readView(state: { back?: unknown } | null): View {
  const pathname = window.location.pathname.replace(/\/+$/, "") || "/";
  if (pathname === HOME_ROUTE) {
    return { kind: "home" };
  }
  if (pathname === PRACTICE_ROUTE) {
    return { kind: "practice" };
  }
  if (pathname === PATHS_ROUTE) {
    return { kind: "paths" };
  }
  if (pathname.startsWith(`${PATHS_ROUTE}/`)) {
    const skillId = decodeSkillId(pathname.slice(PATHS_ROUTE.length + 1));
    if (skillId) {
      return { kind: "skill", skillId };
    }
  }
  if (pathname.startsWith("/challenges/")) {
    const challengeId = decodeSkillId(pathname.slice("/challenges/".length));
    if (challengeId) {
      const backTo = typeof state?.back === "string" ? state.back : PATHS_ROUTE;
      return { kind: "challenge", challengeId, backTo };
    }
  }
  return { kind: "home" };
}

export default function App() {
  const [view, setView] = useState<View>(() => readView(window.history.state));
  const [token, setTokenState] = useState(getToken());

  useEffect(() => {
    const handlePopState = (event: PopStateEvent) => {
      setView(readView(event.state as { back?: unknown } | null));
    };
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  function navigate(to: string, backTo?: string) {
    window.history.pushState(backTo !== undefined ? { back: backTo } : null, "", to);
    setView(readView(window.history.state as { back?: unknown } | null));
  }

  function handleTokenChange(next: string) {
    setToken(next);
    setTokenState(next);
  }

  const activeNav: NavSection = view.kind === "practice" ? "practice" : view.kind === "home" ? "home" : "paths";

  function navigateSection(section: NavSection) {
    if (section === "home") navigate(HOME_ROUTE);
    else if (section === "practice") navigate(PRACTICE_ROUTE);
    else navigate(PATHS_ROUTE);
  }

  function renderView() {
    switch (view.kind) {
      case "home":
        return <HomePage onBrowsePaths={() => navigate(PATHS_ROUTE)} onGoPractice={() => navigate(PRACTICE_ROUTE)} />;
      case "paths":
        return <SkillsPage onOpenSkill={(skillId) => navigate(`${PATHS_ROUTE}/${encodeSkillId(skillId)}`)} />;
      case "skill": {
        const backTo = `${PATHS_ROUTE}/${encodeSkillId(view.skillId)}`;
        return (
          <SkillPage
            skillId={view.skillId}
            onBack={() => navigate(PATHS_ROUTE)}
            onOpenChallenge={(challengeId) =>
              navigate(`/challenges/${encodeURIComponent(challengeId)}`, backTo)
            }
            onGoPractice={() => navigate(PRACTICE_ROUTE)}
          />
        );
      }
      case "challenge":
        return (
          <ChallengePage
            challengeId={view.challengeId}
            onBack={() => navigate(view.backTo)}
            onGoPractice={() => navigate(PRACTICE_ROUTE)}
          />
        );
      case "practice":
        return (
          <PracticePage
            onBrowsePaths={() => navigate(PATHS_ROUTE)}
            onOpenChallenge={(challengeId) =>
              navigate(`/challenges/${encodeURIComponent(challengeId)}`, PRACTICE_ROUTE)
            }
          />
        );
    }
  }

  return (
    <Layout token={token} onTokenChange={handleTokenChange} activeNav={activeNav} onNavigate={navigateSection}>
      {renderView()}
    </Layout>
  );
}
