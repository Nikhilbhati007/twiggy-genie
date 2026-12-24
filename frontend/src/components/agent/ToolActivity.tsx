"use client";

import { useState } from "react";
import { IconCheck, IconChevronDown, IconShield, IconX } from "@/components/ui/Icons";
import type { ToolTraceStep } from "@/lib/api";

const TOOL_LABELS: Record<string, string> = {
  search_restaurants: "Searching restaurants",
  get_menu: "Retrieving menus",
  add_to_cart: "Updating your cart",
  view_cart: "Checking your cart",
  preview_order: "Generating order preview",
  place_order: "Placing your order",
  track_order: "Checking order status",
  cancel_order: "Cancelling order",
};

function formatArgs(args: Record<string, unknown>): string {
  const entries = Object.entries(args || {}).filter(([, v]) => v !== null && v !== undefined);
  if (entries.length === 0) return "no arguments";
  return entries
    .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : String(v)}`)
    .join(" · ");
}

export function ToolActivity({
  trace,
  isRunning = false,
  defaultExpanded = false,
}: {
  trace: ToolTraceStep[];
  isRunning?: boolean;
  defaultExpanded?: boolean;
}) {
  const hasFailure = trace.some((s) => !s.ok);
  const [expanded, setExpanded] = useState(defaultExpanded || hasFailure || isRunning);
  const [openRawStep, setOpenRawStep] = useState<number | null>(null);

  if (trace.length === 0 && !isRunning) return null;

  return (
    <div className="mt-2 w-full max-w-[92%] overflow-hidden rounded-[14px] border border-surface-border bg-white shadow-card">
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="flex w-full items-center justify-between gap-3 px-3.5 py-2.5 text-left transition hover:bg-canvas/70"
      >
        <div className="flex items-center gap-2">
          <span
            className={`flex h-5 w-5 items-center justify-center rounded-full ${
              isRunning
                ? "bg-accent-soft text-accent"
                : hasFailure
                ? "bg-red-100 text-red-700"
                : "bg-brand-soft text-brand"
            }`}
          >
            <IconShield className="h-3 w-3" />
          </span>
          <span className="text-[11px] font-bold uppercase tracking-wider text-ink">
            Genie Activity
          </span>
          <span className="rounded-full bg-surface-subtle px-2 py-0.5 text-[10px] font-medium text-ink-secondary">
            {isRunning
              ? "Running…"
              : `${trace.length} MCP call${trace.length === 1 ? "" : "s"}`}
          </span>
          {hasFailure && !isRunning && (
            <span className="rounded-full bg-red-100 px-2 py-0.5 text-[10px] font-semibold text-red-700">
              Policy blocked
            </span>
          )}
        </div>
        <IconChevronDown
          className={`h-4 w-4 text-ink-secondary transition-transform ${
            expanded ? "rotate-180" : ""
          }`}
        />
      </button>

      {expanded && (
        <div className="space-y-1.5 border-t border-surface-border bg-canvas/40 px-3.5 py-3">
          {trace.length === 0 && isRunning && (
            <div className="flex items-center gap-2 text-xs text-ink-secondary">
              <span className="h-2 w-2 animate-pulse rounded-full bg-accent" />
              <span>Understanding your preferences…</span>
            </div>
          )}

          {trace.map((step) => {
            const showRaw = openRawStep === step.step;
            return (
              <div
                key={`${step.step}-${step.tool}`}
                className="rounded-xl border border-surface-border bg-white px-3 py-2 text-xs"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-start gap-2">
                    <span
                      className={`mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full ${
                        step.ok ? "bg-brand text-white" : "bg-red-600 text-white"
                      }`}
                    >
                      {step.ok ? (
                        <IconCheck className="h-2.5 w-2.5" />
                      ) : (
                        <IconX className="h-2.5 w-2.5" />
                      )}
                    </span>
                    <div>
                      <div className="font-semibold text-ink">
                        {TOOL_LABELS[step.tool] || step.tool}
                        <code className="ml-1.5 rounded bg-surface-subtle px-1.5 py-0.5 text-[10px] font-normal text-ink-secondary">
                          {step.tool}
                        </code>
                      </div>
                      <div className="mt-0.5 text-[11px] text-ink-secondary">{step.summary}</div>
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center gap-2">
                    {typeof step.duration_ms === "number" && (
                      <span className="text-[10px] text-ink-subtle">{step.duration_ms} ms</span>
                    )}
                    <button
                      type="button"
                      onClick={() => setOpenRawStep(showRaw ? null : step.step)}
                      className="text-[10px] font-semibold text-brand hover:underline"
                    >
                      {showRaw ? "Hide" : "Details"}
                    </button>
                  </div>
                </div>

                {showRaw && (
                  <div className="mt-2 space-y-1.5 border-t border-surface-border pt-2">
                    <div className="font-mono text-[10px] text-ink-secondary">
                      Args: {formatArgs(step.args)}
                    </div>
                    <pre className="max-h-40 overflow-auto rounded-lg bg-canvas p-2 font-mono text-[10px] text-ink">
                      {JSON.stringify(step.result, null, 2)}
                    </pre>
                  </div>
                )}
              </div>
            );
          })}

          {isRunning && trace.length > 0 && (
            <div className="flex items-center gap-2 px-1 pt-1 text-[11px] text-ink-secondary">
              <span className="h-2 w-2 animate-pulse rounded-full bg-accent" />
              <span>Continuing MCP workflow…</span>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
