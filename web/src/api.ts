import type {
  AssignmentResponse,
  ChallengeDetail,
  HealthResponse,
  PathResponse,
  PracticeMode,
  ProgressResponse,
  SkillDetail,
  SkillList,
  WorkspacePrepareResponse,
} from "./types";

const BASE = "/api/v1";
const TOKEN_KEY = "hsf.serve.token";

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export function getToken(): string {
  return window.localStorage.getItem(TOKEN_KEY) ?? "";
}

export function setToken(token: string): void {
  if (token) {
    window.localStorage.setItem(TOKEN_KEY, token);
  } else {
    window.localStorage.removeItem(TOKEN_KEY);
  }
}

/** Encode each segment of an id while keeping declared path separators. */
function encodeId(value: string): string {
  return value.split("/").map(encodeURIComponent).join("/");
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const method = init?.method ?? "GET";
  const headers = new Headers(init?.headers);
  headers.set("Accept", "application/json");

  let body = init?.body;
  if (method !== "GET") {
    headers.set("Content-Type", "application/json");
    const token = getToken();
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
    if (body === undefined) {
      body = "{}";
    }
  }

  let response: Response;
  try {
    response = await fetch(`${BASE}${path}`, { ...init, method, headers, body });
  } catch {
    throw new ApiError(0, "network_error", "Cannot reach the local HSF API. Start it with 'hsf serve'.");
  }

  if (!response.ok) {
    let code = "request_failed";
    let message = `Request failed with status ${response.status}.`;
    try {
      const payload = (await response.json()) as { error?: { code?: string; message?: string } };
      if (payload.error?.code) code = payload.error.code;
      if (payload.error?.message) message = payload.error.message;
    } catch {
      // Keep the fallback message when the body is not the JSON error envelope.
    }
    if (response.status === 401) {
      message = "This action needs the write token printed by 'hsf serve'. Paste it into the Write token field in the header.";
    }
    throw new ApiError(response.status, code, message);
  }

  return (await response.json()) as T;
}

export const api = {
  health: () => request<HealthResponse>("/health"),
  listSkills: () => request<SkillList>("/skills"),
  getSkill: (skillId: string) => request<SkillDetail>(`/skills/${encodeId(skillId)}`),
  getChallenge: (challengeId: string) => request<ChallengeDetail>(`/challenges/${encodeId(challengeId)}`),
  currentPath: () => request<PathResponse>("/paths/current"),
  selectPath: (skillId: string) =>
    request<PathResponse>("/paths/current", { method: "POST", body: JSON.stringify({ skill_id: skillId }) }),
  progress: (skillId?: string) =>
    request<ProgressResponse>(
      skillId === undefined ? "/progress" : `/progress?skill_id=${encodeURIComponent(skillId)}`,
    ),
  currentAssignment: () => request<AssignmentResponse>("/assignments/current"),
  createAssignment: (practiceMode?: PracticeMode | null) =>
    request<AssignmentResponse>("/assignments", {
      method: "POST",
      body: JSON.stringify({ practice_mode: practiceMode ?? null }),
    }),
  startChallenge: (challengeId: string, practiceMode?: PracticeMode | null) =>
    request<AssignmentResponse>(`/challenges/${encodeId(challengeId)}/start`, {
      method: "POST",
      body: JSON.stringify({ practice_mode: practiceMode ?? null }),
    }),
  prepareWorkspace: (assignmentId: string) =>
    request<WorkspacePrepareResponse>(`/assignments/${encodeId(assignmentId)}/workspace`, {
      method: "POST",
      body: "{}",
    }),
};

export function isApiErrorCode(error: unknown, code: string): boolean {
  return error instanceof ApiError && error.code === code;
}

export function toApiError(error: unknown, fallbackMessage: string): ApiError {
  if (error instanceof ApiError) {
    return error;
  }
  return new ApiError(0, "unexpected_error", fallbackMessage);
}
