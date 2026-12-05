"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { ChevronDown, Loader2, Play, RotateCcw, Settings2, Square, Users } from "lucide-react";
import type { Bot } from "../../lib/bots";
import {
  MISSION_MODES, cancelMission, createMission, getGroupSettings, getMission, listMissions,
  resumeMission, updateGroupSettings, type GroupSettings, type MissionMode, type MissionRun,
} from "../../lib/missions";
import { useProjectStore } from "../../stores/projectStore";
import { BOT_INPUT, BotAvatar, BotStatusPill } from "./botsUi";

const RUN_LABELS: Record<string, string> = {
  pending: "Em fila", running: "Em curso", completed: "Concluída", partial: "Parcial",
  failed: "Falhou", interrupted: "Interrompida", cancelled: "Cancelada", skipped: "Ignorada",
};

const TASK_LABELS: Record<string, string> = {
  worker: "Especialista", reviewer: "Revisor", synthesis: "Síntese",
};

function tone(status: string): "neutral" | "live" | "warn" | "ok" | "danger" {
  if (status === "running" || status === "pending") return status === "running" ? "live" : "warn";
  if (status === "completed") return "ok";
  if (status === "partial") return "warn";
  if (status === "failed" || status === "interrupted" || status === "cancelled") return "danger";
  return "neutral";
}

function shortId(id: string): string {
  return id.slice(0, 8);
}

export default function MissionPanel({
  groupId, botIds, bots,
}: {
  groupId: string;
  botIds: string[];
  bots: Bot[];
}) {
  const projectPath = useProjectStore((state) => state.currentProject?.path ?? "");
  const [open, setOpen] = useState(false);
  const [settings, setSettings] = useState<GroupSettings | null>(null);
  const [settingsDraft, setSettingsDraft] = useState<GroupSettings | null>(null);
  const [settingsBusy, setSettingsBusy] = useState(false);
  const [objective, setObjective] = useState("");
  const [mode, setMode] = useState<MissionMode>("parallel");
  const [maxParallel, setMaxParallel] = useState(2);
  const [rounds, setRounds] = useState(2);
  const [runs, setRuns] = useState<MissionRun[]>([]);
  const [detail, setDetail] = useState<MissionRun | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const mounted = useRef(true);

  const participants = botIds.map((id) => bots.find((bot) => bot.id === id)).filter(Boolean) as Bot[];
  const coordinator = settingsDraft?.coordinator_id || botIds[0] || "";
  const usesCoordinator = ["coordinator", "review", "debate", "hybrid"].includes(mode);

  useEffect(() => () => { mounted.current = false; }, []);

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    setLoading(true);
    void getGroupSettings(groupId, controller.signal).then((data) => {
      if (controller.signal.aborted) return;
      setSettings(data);
      setSettingsDraft(data);
      setMode(data.default_mode);
      setMaxParallel(data.max_parallel);
      setRounds(data.max_rounds);
    }).catch((reason) => {
      if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : "Não foi possível carregar as definições do grupo.");
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false);
    });
    return () => controller.abort();
  }, [groupId, open]);

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    let timer: number | undefined;
    async function tick() {
      try {
        const list = await listMissions(groupId, controller.signal);
        if (controller.signal.aborted) return;
        setRuns(list);
        if (expanded) {
          const loaded = await getMission(groupId, expanded, controller.signal);
          if (!controller.signal.aborted) setDetail(loaded);
        }
        setError("");
      } catch (reason) {
        if (!controller.signal.aborted) {
          setError(reason instanceof Error ? reason.message : "Não foi possível atualizar as missões.");
        }
      } finally {
        if (!controller.signal.aborted) timer = window.setTimeout(() => void tick(), 2500);
      }
    }
    void tick();
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [groupId, open, expanded, revision]);

  const saveSettings = useCallback(async () => {
    if (!settingsDraft || settingsBusy) return;
    setSettingsBusy(true);
    setError("");
    try {
      const saved = await updateGroupSettings(groupId, {
        default_mode: settingsDraft.default_mode,
        max_parallel: settingsDraft.max_parallel,
        max_rounds: settingsDraft.max_rounds,
        coordinator_id: settingsDraft.coordinator_id,
        local_only: settingsDraft.local_only,
      });
      setSettings(saved);
      setSettingsDraft(saved);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Não foi possível guardar as definições.");
    } finally {
      setSettingsBusy(false);
    }
  }, [groupId, settingsBusy, settingsDraft]);

  async function start(event: FormEvent) {
    event.preventDefault();
    const value = objective.trim();
    if (!value || busy) return;
    setBusy("new");
    setError("");
    try {
      const created = await createMission(groupId, {
        objective: value,
        mode,
        max_parallel: maxParallel,
        rounds,
        project_path: projectPath,
      });
      setObjective("");
      setExpanded(created.id);
      setRevision((current) => current + 1);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Não foi possível iniciar a missão.");
    } finally {
      setBusy(null);
    }
  }

  async function act(runId: string, operation: "cancel" | "resume") {
    if (busy) return;
    setBusy(runId + operation);
    setError("");
    try {
      if (operation === "cancel") await cancelMission(groupId, runId);
      else await resumeMission(groupId, runId);
      setRevision((current) => current + 1);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "A operação falhou.");
    } finally {
      setBusy(null);
    }
  }

  const selectedRun = detail?.id === expanded ? detail : runs.find((run) => run.id === expanded) ?? null;

  return (
    <section className="nx-bot-panel shrink-0 border-b px-4 py-2 text-sm sm:px-6" aria-label="Missões da equipa">
      <button type="button" onClick={() => setOpen((value) => !value)} aria-expanded={open}
        className="nx-bot-action w-full justify-start border-transparent">
        <Users size={16} className="shrink-0 text-[var(--nx-accent-bright)]" />
        <span className="flex-1 text-left">Missões da equipa{runs.length > 0 ? ` (${runs.length})` : ""}</span>
        <ChevronDown size={16} aria-hidden="true" className={open ? "rotate-180" : ""} />
      </button>
      {open && (
        <div className="mx-auto max-h-[min(62dvh,42rem)] max-w-3xl space-y-4 overflow-y-auto px-1 pb-3 pt-2">
          <p className="text-xs leading-5 text-[var(--nx-text-dim)]">
            Distribui um objetivo por um DAG de tarefas. A concorrência efetiva é limitada pelo
            Resource Governor (modelos locais são serializados por omissão).
          </p>
          {error && <p role="alert" className="nx-bot-error rounded-xl border p-3">{error}</p>}

          <form onSubmit={(event) => void saveSettings()} className="nx-bot-note grid gap-3 rounded-xl border p-3 sm:grid-cols-2">
            <p className="text-xs font-semibold sm:col-span-2">Estratégia padrão do grupo</p>
            <label className="grid gap-1.5 text-xs font-medium">Modo
              <select aria-label="Modo padrão" className={BOT_INPUT} disabled={settingsBusy || !settingsDraft}
                value={settingsDraft?.default_mode ?? "parallel"}
                onChange={(event) => setSettingsDraft((current) => current ? { ...current, default_mode: event.target.value as MissionMode } : current)}>
                {MISSION_MODES.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
              </select>
            </label>
            <label className="grid gap-1.5 text-xs font-medium">Paralelismo máximo
              <input aria-label="Paralelismo máximo" type="number" min={1} max={6} className={BOT_INPUT}
                disabled={settingsBusy || !settingsDraft} value={settingsDraft?.max_parallel ?? 2}
                onChange={(event) => setSettingsDraft((current) => current ? { ...current, max_parallel: Number(event.target.value) } : current)} />
            </label>
            <label className="grid gap-1.5 text-xs font-medium">Rondas padrão
              <input aria-label="Rondas padrão" type="number" min={1} max={3} className={BOT_INPUT}
                disabled={settingsBusy || !settingsDraft} value={settingsDraft?.max_rounds ?? 2}
                onChange={(event) => setSettingsDraft((current) => current ? { ...current, max_rounds: Number(event.target.value) } : current)} />
            </label>
            <label className="grid gap-1.5 text-xs font-medium">Coordenador
              <select aria-label="Coordenador" className={BOT_INPUT} disabled={settingsBusy || !settingsDraft}
                value={settingsDraft?.coordinator_id ?? ""}
                onChange={(event) => setSettingsDraft((current) => current ? { ...current, coordinator_id: event.target.value || null } : current)}>
                {participants.map((bot) => <option key={bot.id} value={bot.id}>{bot.name}</option>)}
              </select>
            </label>
            <label className="flex items-center gap-2 text-xs font-medium sm:col-span-2">
              <input type="checkbox" className="size-4 accent-[var(--nx-accent)]" disabled={settingsBusy || !settingsDraft}
                checked={settingsDraft?.local_only ?? false}
                onChange={(event) => setSettingsDraft((current) => current ? { ...current, local_only: event.target.checked } : current)} />
              Local Only: bloquear provedores cloud neste grupo
            </label>
            <div className="flex items-center gap-3 sm:col-span-2">
              <button type="submit" disabled={settingsBusy || !settingsDraft} className="nx-bot-action">
                <Settings2 size={15} /> {settingsBusy ? "A guardar…" : "Guardar estratégia"}
              </button>
              {settings?.updated_at && <span className="text-[11px] text-[var(--nx-text-faint)]">Atualizado {settings.updated_at}</span>}
            </div>
          </form>

          <form onSubmit={(event) => void start(event)} className="nx-bot-note grid gap-3 rounded-xl border p-3 sm:grid-cols-3">
            <p className="text-xs font-semibold sm:col-span-3">Nova missão</p>
            <label className="grid gap-1.5 text-xs font-medium sm:col-span-3">Objetivo
              <textarea aria-label="Objetivo da missão" required maxLength={12000} rows={2} value={objective}
                onChange={(event) => setObjective(event.target.value)} className={BOT_INPUT + " resize-y"}
                placeholder="Ex.: Analisa o módulo X, identifica riscos e propõe um plano verificável." />
            </label>
            <label className="grid gap-1.5 text-xs font-medium">Modo
              <select aria-label="Modo da missão" className={BOT_INPUT} value={mode}
                onChange={(event) => setMode(event.target.value as MissionMode)}>
                {MISSION_MODES.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
              </select>
            </label>
            <label className="grid gap-1.5 text-xs font-medium">Paralelismo
              <input aria-label="Paralelismo da missão" type="number" min={1} max={6} className={BOT_INPUT}
                value={maxParallel} onChange={(event) => setMaxParallel(Number(event.target.value))} />
            </label>
            <label className="grid gap-1.5 text-xs font-medium">Rondas
              <input aria-label="Rondas da missão" type="number" min={1} max={3} className={BOT_INPUT}
                value={rounds} onChange={(event) => setRounds(Number(event.target.value))} />
            </label>
            {usesCoordinator && (
              <p className="text-[11px] leading-5 text-[var(--nx-text-faint)] sm:col-span-3">
                O coordenador é <strong>{participants.find((bot) => bot.id === coordinator)?.name ?? "o primeiro membro"}</strong>.
                A síntese usa os resultados das tarefas anteriores.
              </p>
            )}
            <div className="sm:col-span-3">
              <button disabled={busy !== null || !objective.trim() || loading} className="nx-bot-action nx-bot-primary">
                <Play size={14} /> {busy === "new" ? "A iniciar…" : "Iniciar missão"}
              </button>
            </div>
          </form>

          {runs.length === 0 && !loading && <p className="nx-bot-note rounded-xl border p-3 text-xs">Ainda não há missões neste grupo.</p>}
          {runs.map((run) => {
            const selected = expanded === run.id;
            return (
              <article key={run.id} className="nx-bot-card rounded-xl border p-3">
                <div className="flex flex-wrap items-center gap-2">
                  <button type="button" aria-expanded={selected} onClick={() => setExpanded(selected ? null : run.id)}
                    className="text-left font-medium">
                    Missão {shortId(run.id)} · {MISSION_MODES.find((item) => item.id === run.mode)?.label ?? run.mode}
                  </button>
                  <BotStatusPill tone={tone(run.status)}>{RUN_LABELS[run.status] ?? run.status}</BotStatusPill>
                  <span className="text-[11px] text-[var(--nx-text-faint)]">{run.max_parallel} em paralelo · {run.rounds} ronda(s)</span>
                  {(run.status === "pending" || run.status === "running") && (
                    <button type="button" disabled={busy !== null} onClick={() => void act(run.id, "cancel")}
                      className="ml-auto text-[var(--nx-text)] underline disabled:opacity-40">
                      <Square size={12} className="mr-1 inline" /> {busy === run.id + "cancel" ? "A interromper…" : "Interromper"}
                    </button>
                  )}
                  {run.can_resume && run.status !== "running" && (
                    <button type="button" disabled={busy !== null} onClick={() => void act(run.id, "resume")}
                      className="ml-auto text-[var(--nx-accent-bright)] underline disabled:opacity-40">
                      <RotateCcw size={12} className="mr-1 inline" /> {busy === run.id + "resume" ? "A retomar…" : "Retomar"}
                    </button>
                  )}
                </div>
                {selected && selectedRun && (
                  <div className="mt-3 space-y-3">
                    <p className="whitespace-pre-wrap text-sm">{selectedRun.request}</p>
                    {selectedRun.error && <p className="text-xs text-red-300">{selectedRun.error}</p>}
                    {selectedRun.tasks.map((task) => (
                      <div key={task.id} className="border-t border-[var(--nx-line)] pt-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <BotAvatar name={task.bot_name} id={task.bot_id} compact />
                          <span className="font-medium">{task.bot_name}</span>
                          <BotStatusPill tone={tone(task.status)}>{RUN_LABELS[task.status] ?? task.status}</BotStatusPill>
                          <span className="text-[11px] text-[var(--nx-text-faint)]">
                            Ronda {task.round} · {TASK_LABELS[task.kind] ?? task.kind} · {task.provider}/{task.model}
                          </span>
                        </div>
                        {task.error && <p className="mt-1 whitespace-pre-wrap text-xs text-red-300">{task.error}</p>}
                        {task.result && (
                          <details className="mt-1.5">
                            <summary className="cursor-pointer text-xs text-[var(--nx-accent-bright)]">Ver resultado</summary>
                            <pre className="mt-1 whitespace-pre-wrap break-words text-xs leading-5">{task.result}</pre>
                          </details>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </article>
            );
          })}
          {loading && <p role="status" className="flex items-center gap-2 text-xs text-[var(--nx-text-dim)]"><Loader2 size={14} className="animate-spin" /> A carregar missões…</p>}
        </div>
      )}
    </section>
  );
}
