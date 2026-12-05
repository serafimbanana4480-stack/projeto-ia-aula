import { apiUrl } from "./api";
import { authenticatedFetch } from "./auth";

export type MissionMode = "parallel" | "sequential" | "debate" | "review" | "coordinator" | "hybrid";

export const MISSION_MODES: Array<{ id: MissionMode; label: string; hint: string }> = [
  { id: "parallel", label: "Paralelo", hint: "Cada bot trabalha de forma independente." },
  { id: "sequential", label: "Sequencial", hint: "Cada bot recebe o resultado do anterior." },
  { id: "debate", label: "Debate", hint: "Rondas de peer review e uma síntese final." },
  { id: "review", label: "Crítica e revisão", hint: "Especialistas trabalham; um revisor procura lacunas." },
  { id: "coordinator", label: "Coordenador + workers", hint: "Trabalho paralelo e consolidação pelo coordenador." },
  { id: "hybrid", label: "Híbrido", hint: "Rondas de revisão seguidas de síntese." },
];

export interface MissionTask {
  id: string;
  position: number;
  round: number;
  kind: "worker" | "reviewer" | "synthesis" | string;
  bot_id: string;
  bot_name: string;
  provider: string;
  model: string;
  depends_on: string[];
  status: string;
  result: string | null;
  error: string | null;
  started_at: string | null;
  finished_at: string | null;
}

export interface MissionRun {
  id: string;
  group_id?: string;
  request: string;
  project_root: string;
  file_path: string;
  status: string;
  mode: string;
  max_parallel: number;
  rounds: number;
  error: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  tasks: MissionTask[];
  records?: Array<{ id: string; task_id: string; kind: string; payload: Record<string, unknown> }>;
  can_resume?: boolean;
}

export interface GroupSettings {
  default_mode: MissionMode;
  max_parallel: number;
  max_rounds: number;
  coordinator_id: string | null;
  local_only: boolean;
  updated_at: string | null;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await authenticatedFetch(apiUrl(path), init);
  if (!response.ok) {
    let detail = `Erro ${response.status}`;
    try {
      const body = await response.json() as { detail?: unknown };
      if (typeof body.detail === "string") detail = body.detail;
    } catch { /* Keep the HTTP status. */ }
    throw new Error(detail);
  }
  return response.status === 204 ? undefined as T : await response.json() as T;
}

export function listMissions(groupId: string, signal?: AbortSignal): Promise<MissionRun[]> {
  return request<{ runs: MissionRun[] }>(
    `/api/bot-groups/${encodeURIComponent(groupId)}/runs?include_evidence=false`,
    { signal },
  ).then((data) => data.runs.filter((run) => run.mode !== "review"));
}

export function getMission(groupId: string, runId: string, signal?: AbortSignal): Promise<MissionRun> {
  return request<MissionRun>(`/api/bot-groups/${encodeURIComponent(groupId)}/runs/${encodeURIComponent(runId)}`, { signal });
}

export function createMission(
  groupId: string, body: {
    objective: string; mode: MissionMode; max_parallel: number; rounds: number; project_path: string;
  },
): Promise<{ id: string; mode: MissionMode; max_parallel: number; rounds: number; tasks: number }> {
  return request(`/api/bot-groups/${encodeURIComponent(groupId)}/missions`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
}

export function cancelMission(groupId: string, runId: string): Promise<{ id: string; status: string }> {
  return request(`/api/bot-groups/${encodeURIComponent(groupId)}/missions/${encodeURIComponent(runId)}/cancel`, { method: "POST" });
}

export function resumeMission(groupId: string, runId: string): Promise<{ id: string }> {
  return request(`/api/bot-groups/${encodeURIComponent(groupId)}/missions/${encodeURIComponent(runId)}/resume`, { method: "POST" });
}

export function getGroupSettings(groupId: string, signal?: AbortSignal): Promise<GroupSettings> {
  return request(`/api/bot-groups/${encodeURIComponent(groupId)}/settings`, { signal });
}

export function updateGroupSettings(groupId: string, values: Partial<GroupSettings>): Promise<GroupSettings> {
  return request(`/api/bot-groups/${encodeURIComponent(groupId)}/settings`, {
    method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(values),
  });
}
