"use client";

import { lazy, Suspense, useState } from "react";
import { Check, Copy } from "lucide-react";
import type { CSSProperties } from "react";
import ReactMarkdown from "react-markdown";
import type { ChatMessage } from "../../lib/types";

export const BOT_INPUT =
  "w-full rounded-xl border border-[color:var(--nx-line-strong)] bg-[color:var(--nx-surface-1)] px-3 py-2.5 text-sm text-[color:var(--nx-text)] outline-none placeholder:text-[color:var(--nx-text-faint)] transition-[border-color,box-shadow] duration-[var(--nx-dur-fast)] focus:border-[color:var(--nx-accent)] focus:shadow-[0_0_0_3px_color-mix(in_srgb,var(--nx-accent)_18%,transparent)]";

export function hueFromId(id: string): number {
  let hash = 0;
  for (const character of id) hash = (hash * 31 + character.charCodeAt(0)) | 0;
  return [262, 198, 168, 42, 12, 320][Math.abs(hash) % 6];
}

export function formatBotTime(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  const now = new Date();
  return date.toDateString() === now.toDateString()
    ? date.toLocaleTimeString("pt-PT", { hour: "2-digit", minute: "2-digit" })
    : date.toLocaleDateString("pt-PT", { day: "2-digit", month: "short" });
}

export function BotAvatar({
  name,
  id = name,
  large = false,
  thinking = false,
  compact = false,
  state,
}: {
  name: string;
  id?: string;
  large?: boolean;
  thinking?: boolean;
  compact?: boolean;
  state?: string;
}) {
  const hue = hueFromId(id);
  const initials = name.trim().split(/\s+/).slice(0, 2).map((word) => Array.from(word)[0]).join("").toLocaleUpperCase() || "B";
  const active = state ? !["IDLE", "OFFLINE", "SLEEPING", "PAUSED", "COMPLETED", "FAILED", "CANCELLED"].includes(state) : thinking;
  const dot = state === "FAILED" || state === "CANCELLED"
    ? "bg-rose-400"
    : state === "COMPLETED"
      ? "bg-emerald-400"
      : state === "QUEUED" || state === "WAITING_APPROVAL" || state === "PAUSED"
        ? "bg-amber-400"
        : active
          ? "bg-cyan-400 motion-safe:animate-pulse"
          : "bg-zinc-500";
  return (
    <span
      aria-hidden="true"
      title={state ? `${name} · ${state}` : name}
      className={`nx-bot-identity relative inline-grid shrink-0 place-items-center border font-semibold ${
        large ? "size-20 rounded-[1.5rem] text-3xl" : compact ? "size-8 rounded-lg text-[11px]" : "size-11 rounded-xl text-sm"
      }`}
      style={{ "--bot-hue": hue } as CSSProperties}
    >
      {initials}
      {(state || thinking) && (
        <span className={`absolute -bottom-0.5 -right-0.5 size-2.5 rounded-full ring-2 ring-[var(--nx-bg)] ${dot}`} />
      )}
    </span>
  );
}

const STATE_LABELS: Record<string, string> = {
  OFFLINE: "Offline", IDLE: "Disponível", SLEEPING: "A dormir", QUEUED: "Em fila",
  STARTING: "A iniciar", PLANNING: "A planear", GENERATING: "A gerar", WORKING: "A trabalhar",
  TOOL_RUNNING: "Ferramenta em curso", DELEGATING: "A delegar", WAITING_AGENT: "Aguarda agente",
  WAITING_RESOURCE: "Aguarda recurso", WAITING_APPROVAL: "Aguarda aprovação",
  REVIEWING: "Em revisão", RETRYING: "A repetir", PAUSED: "Pausado", COMPLETED: "Concluído",
  FAILED: "Falhou", CANCELLED: "Cancelado", RECOVERING: "A recuperar",
};

export function botStateLabel(state?: string): string {
  return state ? STATE_LABELS[state] ?? state : "Disponível";
}

export function botStateTone(state?: string): "neutral" | "live" | "warn" | "ok" | "danger" {
  if (!state || state === "IDLE" || state === "OFFLINE" || state === "SLEEPING") return "neutral";
  if (state === "COMPLETED") return "ok";
  if (state === "FAILED" || state === "CANCELLED") return "danger";
  if (state === "QUEUED" || state === "PAUSED" || state === "WAITING_APPROVAL" || state === "WAITING_RESOURCE") return "warn";
  return "live";
}

export function BotStatusPill({
  tone = "neutral",
  children,
}: {
  tone?: "neutral" | "live" | "warn" | "ok" | "danger";
  children: React.ReactNode;
}) {
  const tones = {
    neutral: "border-white/10 bg-white/[0.04] text-[color:var(--nx-text-dim)]",
    live: "border-cyan-300/25 bg-cyan-400/10 text-cyan-100",
    warn: "border-amber-300/25 bg-amber-400/10 text-amber-100",
    ok: "border-emerald-300/25 bg-emerald-400/10 text-emerald-100",
    danger: "border-rose-300/25 bg-rose-400/10 text-rose-100",
  } as const;
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[10px] font-semibold tracking-wide ${tones[tone]}`}>
      {children}
    </span>
  );
}

const MessageCodeBlock = lazy(() => import("../chat/MessageCodeBlock"));

export function BotMessageBubble({ message, author }: { message: ChatMessage; author?: string }) {
  const [copied, setCopied] = useState(false);
  const mine = message.role === "user";
  return (
    <div className={`group flex ${mine ? "justify-end" : "justify-start"}`}>
      <div
        className={`nx-bots-bubble max-w-[92%] min-w-0 rounded-2xl px-4 py-3 text-sm leading-6 sm:max-w-[78%] ${
          mine
            ? "rounded-br-md bg-[linear-gradient(160deg,#4b3d7a_0%,#393154_70%)] text-zinc-100 shadow-[inset_0_1px_0_rgba(255,255,255,.08)]"
            : "rounded-bl-md border border-white/[0.07] bg-[color:var(--nx-surface-2)] text-zinc-200 shadow-[inset_0_1px_0_rgba(255,255,255,.05)]"
        }`}
      >
        {!mine && author && <p className="mb-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-violet-300/90">{author}</p>}
        <div className="nx-prose min-w-0 break-words [&_pre]:max-w-full [&_pre]:overflow-x-auto">
          <ReactMarkdown
            components={{
              code({ className, children, node: _node, ...props }) {
                const language = /language-([\w-]+)/.exec(className || "")?.[1];
                return language ? (
                  <Suspense fallback={<code className={className}>{children}</code>}>
                    <MessageCodeBlock language={language} code={String(children).replace(/\n$/, "")} theme="dark" />
                  </Suspense>
                ) : (
                  <code className={className} {...props}>{children}</code>
                );
              },
            }}
          >
            {message.content}
          </ReactMarkdown>
        </div>
        <div className="mt-1.5 flex items-center justify-end gap-2 text-[10px] text-zinc-500">
          <time>{formatBotTime(message.timestamp)}</time>
          <button
            type="button"
            aria-label="Copiar mensagem"
            onClick={() =>
              void navigator.clipboard.writeText(message.content).then(() => {
                setCopied(true);
                window.setTimeout(() => setCopied(false), 1200);
              })
            }
            className="rounded-md p-1 text-zinc-500 opacity-70 transition hover:bg-white/5 hover:text-zinc-200 group-hover:opacity-100"
          >
            {copied ? <Check size={12} /> : <Copy size={12} />}
          </button>
        </div>
      </div>
    </div>
  );
}

export function AvatarStack({
  items,
  speakingId,
}: {
  items: Array<{ id: string; name: string }>;
  speakingId?: string | null;
}) {
  return (
    <div className="flex items-center" aria-hidden="true">
      {items.slice(0, 5).map((item, index) => (
        <span
          key={item.id}
          className={`-ml-2 first:ml-0 ring-2 ring-[color:var(--nx-bg)] ${speakingId === item.id ? "z-10 scale-105" : ""}`}
          style={{ zIndex: items.length - index }}
          title={item.name}
        >
          <BotAvatar name={item.name} id={item.id} compact thinking={speakingId === item.id} />
        </span>
      ))}
      {items.length > 5 && (
        <span className="-ml-1 rounded-lg border border-white/10 bg-white/[0.06] px-2 py-1 text-[10px] font-semibold text-zinc-300">
          +{items.length - 5}
        </span>
      )}
    </div>
  );
}
