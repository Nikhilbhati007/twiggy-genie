"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { MainLayout } from "@/components/layout/MainLayout";
import { IconActivity, IconRefresh } from "@/components/ui/Icons";
import {
  getMetricsSummary,
  getProfile,
  getStoredToken,
  MetricsSummary,
  UserProfile,
} from "@/lib/api";

export default function MonitoringPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [metrics, setMetrics] = useState<MetricsSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setError(null);
    try {
      const m = await getMetricsSummary();
      setMetrics(m);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load telemetry");
    }
  }, []);

  useEffect(() => {
    if (!getStoredToken()) {
      router.push("/auth");
      return;
    }
    getProfile()
      .then((prof) => {
        setUser(prof);
        return loadData();
      })
      .catch(() => router.push("/auth"))
      .finally(() => setLoading(false));
  }, [router, loadData]);

  return (
    <MainLayout
      user={user}
      title="Observability & Metrics"
      subtitle="Live MCP tool latency, LLM token usage, costs & request traces"
      onUserUpdate={(updated) => setUser(updated)}
    >
      <div className="mx-auto max-w-5xl space-y-6 px-4 py-6 lg:px-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-xs text-ink-secondary">
            <IconActivity className="h-4 w-4 text-brand" />
            <span>
              Scope:{" "}
              <strong className="text-ink">
                {metrics?.scope === "global" ? "Global" : "Your Account Only"}
              </strong>{" "}
              ({metrics?.total_events_sampled ?? 0} recent events sampled)
            </span>
          </div>
          <button
            type="button"
            onClick={loadData}
            className="inline-flex items-center gap-1.5 rounded-xl border border-surface-border bg-white px-3 py-1.5 text-xs font-semibold text-ink hover:bg-surface-subtle"
          >
            <IconRefresh className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>

        {error && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
            {error}
          </div>
        )}

        {loading || !metrics ? (
          <div className="py-12 text-center text-sm text-ink-secondary">Loading telemetry…</div>
        ) : (
          <>
            {/* KPI Cards */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-panel border border-surface-border bg-white p-4 shadow-card">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-secondary">
                  MCP Tool Calls
                </div>
                <div className="mt-1 text-2xl font-bold text-ink">{metrics.mcp_tools.total_calls}</div>
                <div className="mt-1 text-xs text-ink-secondary">
                  {metrics.mcp_tools.ok} ok · {metrics.mcp_tools.failed} failed ({metrics.mcp_tools.error_rate_pct}% err)
                </div>
              </div>
              <div className="rounded-panel border border-surface-border bg-white p-4 shadow-card">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-secondary">
                  Avg Tool Latency
                </div>
                <div className="mt-1 text-2xl font-bold text-brand">
                  {metrics.mcp_tools.avg_latency_ms} ms
                </div>
                <div className="mt-1 text-xs text-ink-secondary">
                  LLM avg: {metrics.llm.avg_latency_ms} ms
                </div>
              </div>
              <div className="rounded-panel border border-surface-border bg-white p-4 shadow-card">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-secondary">
                  Order Success Rate
                </div>
                <div className="mt-1 text-2xl font-bold text-ink">
                  {metrics.orders.total_attempts > 0 ? `${metrics.orders.success_rate_pct}%` : "—"}
                </div>
                <div className="mt-1 text-xs text-ink-secondary">
                  {metrics.orders.succeeded}/{metrics.orders.total_attempts} placed
                </div>
              </div>
              <div className="rounded-panel border border-surface-border bg-white p-4 shadow-card">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-secondary">
                  LLM Tokens & Est. Cost
                </div>
                <div className="mt-1 text-2xl font-bold text-accent">
                  ${metrics.llm.total_cost_usd.toFixed(5)}
                </div>
                <div className="mt-1 text-xs text-ink-secondary">
                  {metrics.llm.total_input_tokens} in · {metrics.llm.total_output_tokens} out
                </div>
              </div>
            </div>

            {/* Tables */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <section className="rounded-panel border border-surface-border bg-white p-5 shadow-card">
                <h2 className="text-sm font-bold text-ink">MCP Tool Breakdown</h2>
                {metrics.mcp_tools.breakdown.length === 0 ? (
                  <p className="mt-4 text-xs text-ink-secondary">
                    No MCP tool calls recorded yet. Send a chat message to generate real telemetry.
                  </p>
                ) : (
                  <div className="mt-3 overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-surface-border text-[10px] uppercase text-ink-secondary">
                        <tr>
                          <th className="py-2 pr-2">Tool</th>
                          <th className="py-2 pr-2">Calls</th>
                          <th className="py-2 pr-2">Err %</th>
                          <th className="py-2">Avg Latency</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-surface-border/60">
                        {metrics.mcp_tools.breakdown.map((row) => (
                          <tr key={row.tool}>
                            <td className="py-2 pr-2 font-mono text-[11px] text-ink">{row.tool}</td>
                            <td className="py-2 pr-2">{row.calls}</td>
                            <td className="py-2 pr-2">{row.error_rate_pct}%</td>
                            <td className="py-2">{row.avg_latency_ms} ms</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>

              <section className="rounded-panel border border-surface-border bg-white p-5 shadow-card">
                <h2 className="text-sm font-bold text-ink">LLM Providers & Models</h2>
                {metrics.llm.breakdown.length === 0 ? (
                  <p className="mt-4 text-xs text-ink-secondary">No LLM calls recorded yet.</p>
                ) : (
                  <div className="mt-3 overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-surface-border text-[10px] uppercase text-ink-secondary">
                        <tr>
                          <th className="py-2 pr-2">Model</th>
                          <th className="py-2 pr-2">Calls</th>
                          <th className="py-2 pr-2">Avg ms</th>
                          <th className="py-2">Cost</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-surface-border/60">
                        {metrics.llm.breakdown.map((row) => (
                          <tr key={`${row.provider}:${row.model}`}>
                            <td className="py-2 pr-2 font-mono text-[11px] text-ink">
                              {row.model}
                            </td>
                            <td className="py-2 pr-2">{row.calls}</td>
                            <td className="py-2 pr-2">{row.avg_latency_ms}</td>
                            <td className="py-2">${row.cost_usd.toFixed(5)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            </div>

            {/* Recent Traced Events */}
            <section className="rounded-panel border border-surface-border bg-white p-5 shadow-card">
              <h2 className="text-sm font-bold text-ink">Recent Request Traces</h2>
              {metrics.recent_events.length === 0 ? (
                <p className="mt-3 text-xs text-ink-secondary">No traced events yet.</p>
              ) : (
                <div className="mt-3 overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-surface-border text-[10px] uppercase text-ink-secondary">
                      <tr>
                        <th className="py-2 pr-3">Request ID</th>
                        <th className="py-2 pr-3">Type</th>
                        <th className="py-2 pr-3">Name</th>
                        <th className="py-2 pr-3">Status</th>
                        <th className="py-2">Latency</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-surface-border/60">
                      {metrics.recent_events.map((ev) => (
                        <tr key={ev.id}>
                          <td className="py-2 pr-3 font-mono text-[10px] text-ink-secondary">
                            {ev.request_id}
                          </td>
                          <td className="py-2 pr-3">{ev.event_type}</td>
                          <td className="py-2 pr-3 font-mono text-[11px] text-ink">{ev.name}</td>
                          <td className="py-2 pr-3">
                            <span
                              className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                                ev.ok
                                  ? "bg-brand-soft text-brand"
                                  : "bg-red-50 text-red-700"
                              }`}
                            >
                              {ev.ok ? "OK" : ev.error_code || "ERR"}
                            </span>
                          </td>
                          <td className="py-2">{ev.latency_ms} ms</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </>
        )}
      </div>
    </MainLayout>
  );
}
