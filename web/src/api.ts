// Typed client for the Terraform Lab API.

export interface ScenarioInfo { id: string; title: string; description: string; state?: string }

export interface Meta {
  version: string;
  runner: "local" | "remote";
  ws: string;
  apps_domain: string;
  scenario: ScenarioInfo | null;
  plugin_errors: string[];
  bootstrap: string | null;
  environment: string;
}

export interface ComponentHealth { ok: boolean; detail: string; mode?: string }
export interface Health { cluster: ComponentHealth; runner: ComponentHealth; scenario?: ComponentHealth }

export type LessonKind = "config" | "task" | "quiz" | "experiment" | "incident";
export interface LessonOutline {
  id: string; slug: string; pack: string; module: string; title: string; summary: string; kind: LessonKind; minutes: number;
  concepts: string[]; assumes: string[]; stage?: string;
}
export interface Module { id: string; title: string; description: string; lessons: LessonOutline[] }
export interface Pack { id: string; title: string; description: string; order: number; icon?: string | null; modules: Module[]; locked?: boolean }

export interface LessonFile { path: string; language?: string; content: string }
export interface QuizQuestion { id: string; prompt: string; options?: { id: string; label: string }[]; multiple?: boolean; input?: "text"; kind?: "time" | "outcome" | "live" | "evidence"; placeholder?: string }
export interface Lesson extends LessonOutline {
  body: string;
  checks: { id: string; title: string; type: string }[];
  hints: string[];
  files: LessonFile[];
  draft?: LessonFile[];
  main_file: string | null;
  run: string | null;
  commands: string[];
  console: { examples: string[] } | null;
  quiz: { questions: QuizQuestion[] } | null;
  needs_setup: boolean;
  experiment?: { hypothesis?: string; baseline_s?: number; duration_s?: number; recovery_s?: number; steady_state?: Record<string, unknown> } | null;
  incident?: { duration_s?: number; brief?: string } | null;
  sources: string[];
  runtime: { timeout?: number | null };
}

export type CheckStatus = "pass" | "fail" | "pending";
export interface CheckResult { id: string; title: string; type: string; status: CheckStatus; detail: string }

export interface OutputLine { stream: "stdout" | "stderr" | "system" | "command" | "grader"; text: string; t?: number }
export interface Job {
  id: string; ws: string; lesson: string; kind: "run" | "setup" | "console" | "check" | "command"; title: string; created: number;
  status: "queued" | "running" | "grading" | "done" | "error"; exit_code: number | null; duration_ms: number | null;
  checks: CheckResult[]; error: string | null; observed?: Observed;
}
export interface Observed {
  plans?: { vars: Record<string, unknown>; counts: Record<string, number>; changes: { address: string; action: string; previous_address?: string | null; importing?: boolean; replace_order?: string | null }[] }[];
  state?: { address: string; type: string }[];
  objects?: string[];
  http?: { host: string; status: number; ms: number }[];
}

export interface ConsoleEntry { line: string; code: number; output: string; t: number; duration_ms?: number }
export interface WorkspaceInfo {
  ws: string; ready: boolean; current: string | null; busy: boolean;
  files: { path: string; content: string; size: number }[];
  history: ConsoleEntry[];
  last_run: Job | null;
}
export interface Inspect {
  state: { address: string; type: string; id?: string }[];
  objects: { kind: string; namespace: string; name: string; status: string; manager: string }[];
  namespaces: string[];
  error?: string;
}

export interface StackInfo {
  cluster: Record<string, any>; router: string; api_server: string; runner: string;
  packs: { id: string; title: string; lessons: number; path: string }[];
  check_types: string[]; errors: string[]; scenario: ScenarioInfo | null;
}

export interface User { id: string; username: string; display_name: string; role: "admin" | "learner" }
export interface Me { auth: "open" | "accounts"; user: User | null; signup: boolean; storage: string; scenario_control: "everyone" | "admins" }
export interface AdminUser extends User { created: number; last_seen: number | null; done: number; known: number; runs: number; last_lesson: string | null }

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, { ...init, headers: { "content-type": "application/json", ...(init?.headers ?? {}) } });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try { detail = (await res.json()).detail ?? detail; } catch { /* not json */ }
    if (res.status === 401) window.dispatchEvent(new Event("sl:unauthorized"));
    throw new ApiError(detail, res.status);
  }
  return res.json() as Promise<T>;
}

const post = <T>(path: string, body?: unknown) => request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

const lessonCache = new Map<string, Promise<Lesson>>();
const lessonsLoaded = new Map<string, Lesson>();

export const api = {
  me: () => request<Me>("/api/me"),
  login: (username: string, password: string) => post<{ user: User }>("/api/auth/login", { username, password }),
  signup: (username: string, password: string, display_name?: string) => post<{ user: User }>("/api/auth/signup", { username, password, display_name }),
  logout: () => post("/api/auth/logout"),
  adminUsers: () => request<AdminUser[]>("/api/admin/users"),
  adminCreate: (username: string, password: string, role: string) => post<User>("/api/admin/users", { username, password, role }),
  adminPatch: (id: string, body: { role?: string; password?: string }) => request(`/api/admin/users/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  adminDelete: (id: string) => request(`/api/admin/users/${id}`, { method: "DELETE" }),
  meta: () => request<Meta>("/api/meta"),
  health: () => request<Health>("/api/health"),
  stack: () => request<StackInfo>("/api/stack"),
  course: () => request<Pack[]>("/api/course"),
  lesson: (id: string): Promise<Lesson> => {
    let p = lessonCache.get(id);
    if (!p) {
      p = request<Lesson>(`/api/lessons/${id}`);
      lessonCache.set(id, p);
      p.then((l) => lessonsLoaded.set(id, l), () => undefined);
      p.catch(() => lessonCache.delete(id));
    }
    return p;
  },
  /** Drafts change while you work: drop the cached copy so the next visit refetches. */
  forgetLesson: (id: string) => { lessonCache.delete(id); },
  prefetchLesson: (id: string) => { void api.lesson(id).catch(() => undefined); },
  loadedLesson: (id: string): Lesson | undefined => lessonsLoaded.get(id),
  workspace: (lesson: string) => request<WorkspaceInfo>(`/api/lessons/${lesson}/workspace`),
  setup: (lesson: string, fresh = false) => post<Job>(`/api/lessons/${lesson}/setup`, { fresh }),
  saveFiles: (lesson: string, files: Record<string, string>, del: string[] = []) => request<{ ok: boolean }>(`/api/lessons/${lesson}/files`, { method: "PUT", body: JSON.stringify({ files, delete: del }) }),
  run: (lesson: string, files?: Record<string, string>, del: string[] = [], command?: string) => post<Job>(`/api/lessons/${lesson}/run`, { files, delete: del, command }),
  command: (lesson: string, line: string) => post<Job>(`/api/lessons/${lesson}/command`, { line }),
  check: (lesson: string) => post<Job>(`/api/lessons/${lesson}/check`),
  inspect: (lesson: string) => request<Inspect>(`/api/lessons/${lesson}/inspect`),
  job: (id: string) => request<Job & { output: OutputLine[] }>(`/api/jobs/${id}`),
  answer: (lesson: string, question: string, answer: string | string[]) => post<{ correct: boolean; explanation: string }>(`/api/lessons/${lesson}/answer`, { question, answer }),
  scenarioConsole: (line: string) => post<{ line: string; code: number; output: string }>("/api/scenario/console", { line }),
  scenario: () => request<Record<string, any>>("/api/scenario"),
  resetScenario: () => post("/api/scenario/reset"),
};
