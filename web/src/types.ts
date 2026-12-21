// DTO types mirroring the local REST API contracts (hsf/api/contracts.py).

export type PracticeMode = "pure-craft" | "ai-mentor" | "engineering-review";

export interface HealthResponse {
  status: "ok";
  version: string;
  database_ok: boolean;
}

export interface SkillSummary {
  id: string;
  title: string;
  version: string;
  domain: string;
  challenge_count: number;
  practice_modes: string[];
}

export interface SkillList {
  items: SkillSummary[];
  total: number;
}

export interface CompetencySummary {
  id: string;
  title: string;
  dimensions: string[];
}

export interface ChallengeSummary {
  id: string;
  title: string;
  sequence: number;
  difficulty: string;
  estimated_minutes: number;
}

export interface SkillDetail {
  id: string;
  title: string;
  version: string;
  domain: string;
  description: string;
  target_audience: string | null;
  learning_outcomes: string[];
  competencies: CompetencySummary[];
  practice_modes: string[];
  progression_strategy: string;
  challenges: ChallengeSummary[];
}

export interface ChallengeDeliverable {
  id: string;
  description: string;
  required: boolean;
  path: string | null;
  format: string | null;
}

export interface ChallengeDetail {
  id: string;
  version: string;
  title: string;
  summary: string;
  skill_id: string;
  sequence: number;
  difficulty: string;
  estimated_minutes: number;
  type: string;
  objectives: string[];
  constraints: string[];
  deliverables: ChallengeDeliverable[];
  practice_modes: string[];
  prerequisites: string[];
  tags: string[];
  problem_html: string | null;
}

export interface PathResponse {
  skill: SkillSummary;
}

export interface ProgressEntry {
  challenge_id: string;
  title: string;
  sequence: number;
  state: string;
  assignment_id: string | null;
}

export interface ProgressResponse {
  skill_id: string;
  title: string;
  active_assignment_id: string | null;
  challenges: ProgressEntry[];
}

export interface ConsentScope {
  challenge_id: string;
  challenge_version: string;
  content_digest: string;
  adapter: string;
  checks_digest: string;
  checks_source: string;
}

export interface DecisionSummary {
  action: string;
  timestamp: string;
  reason: string | null;
}

export interface AssignmentResponse {
  assignment_id: string;
  skill_id: string;
  challenge_id: string;
  challenge_version: string;
  content_digest: string;
  practice_mode: PracticeMode;
  status: string;
  created_at: string;
  updated_at: string | null;
  active_submission_id: string | null;
  submission_count: number;
  decisions: DecisionSummary[];
  consent: ConsentScope | null;
}

export interface WorkspacePrepareResponse {
  assignment_id: string;
  challenge_id: string;
  prepared: boolean;
  copied: string[];
  preserved: string[];
  message: string;
}
