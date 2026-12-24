"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { MainLayout } from "@/components/layout/MainLayout";
import { IconCheck, IconClock, IconMapPin, IconReceipt, IconRefresh } from "@/components/ui/Icons";
import {
  cancelOrder,
  getProfile,
  getStoredToken,
  listOrders,
  OrderRecord,
  trackOrder,
  UserProfile,
} from "@/lib/api";

const STAGES = [
  { key: "PLACED", label: "Placed" },
  { key: "ACCEPTED", label: "Accepted" },
  { key: "PREPARING", label: "Preparing" },
  { key: "OUT_FOR_DELIVERY", label: "Out for Delivery" },
  { key: "DELIVERED", label: "Delivered" },
] as const;

export default function OrdersPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [orders, setOrders] = useState<OrderRecord[]>([]);
  const [selected, setSelected] = useState<OrderRecord | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [cancelling, setCancelling] = useState(false);

  const refreshOrders = useCallback(async (selectedId?: string) => {
    const res = await listOrders();
    setOrders(res.orders);
    const targetId = selectedId || res.orders[0]?.order_id;
    if (targetId) {
      const detail = await trackOrder(targetId);
      setSelected(detail);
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
        return refreshOrders();
      })
      .catch(() => router.push("/auth"))
      .finally(() => setLoading(false));
  }, [router, refreshOrders]);

  useEffect(() => {
    if (!selected || selected.status === "DELIVERED" || selected.status === "CANCELLED") return;
    const timer = setInterval(() => {
      trackOrder(selected.order_id)
        .then((fresh) => {
          setSelected(fresh);
          setOrders((prev) => prev.map((o) => (o.order_id === fresh.order_id ? fresh : o)));
        })
        .catch(() => {});
    }, 5000);
    return () => clearInterval(timer);
  }, [selected]);

  async function handleSelect(orderId: string) {
    setError(null);
    try {
      setSelected(await trackOrder(orderId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load order");
    }
  }

  async function handleCancel(orderId: string) {
    setCancelling(true);
    setError(null);
    try {
      const updated = await cancelOrder(orderId);
      setSelected(updated);
      setOrders((prev) => prev.map((o) => (o.order_id === updated.order_id ? updated : o)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to cancel order");
    } finally {
      setCancelling(false);
    }
  }

  const activeStageIdx = selected
    ? STAGES.findIndex((s) => s.key === selected.status)
    : -1;

  return (
    <MainLayout
      user={user}
      title="Your Orders"
      subtitle="Live order status computed from placed_at · auto-refreshes every 5s"
      onUserUpdate={(updated) => setUser(updated)}
    >
      <div className="mx-auto grid max-w-5xl grid-cols-1 gap-6 px-4 py-6 lg:grid-cols-3 lg:px-6">
        {/* Orders List */}
        <section className="rounded-panel border border-surface-border bg-white p-4 shadow-card">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-bold text-ink">Order History</h2>
            <button
              type="button"
              onClick={() => refreshOrders(selected?.order_id)}
              className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-brand hover:bg-brand-soft/60"
            >
              <IconRefresh className="h-3 w-3" />
              Refresh
            </button>
          </div>

          {loading ? (
            <p className="py-6 text-center text-xs text-ink-secondary">Loading orders…</p>
          ) : orders.length === 0 ? (
            <div className="rounded-xl border border-dashed border-surface-border bg-canvas/60 px-4 py-8 text-center">
              <IconReceipt className="mx-auto h-6 w-6 text-ink-subtle" />
              <p className="mt-2 text-xs font-medium text-ink-secondary">No orders placed yet.</p>
            </div>
          ) : (
            <div className="space-y-2">
              {orders.map((o) => {
                const isSelected = selected?.order_id === o.order_id;
                return (
                  <button
                    key={o.order_id}
                    type="button"
                    onClick={() => handleSelect(o.order_id)}
                    className={`w-full rounded-xl border p-3 text-left transition ${
                      isSelected
                        ? "border-brand bg-brand-soft/40 shadow-sm"
                        : "border-surface-border hover:bg-canvas"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-xs font-bold text-ink">{o.order_id}</span>
                      <span
                        className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-bold ${
                          o.status === "CANCELLED"
                            ? "bg-red-100 text-red-700"
                            : o.status === "DELIVERED"
                            ? "bg-brand-soft text-brand"
                            : "bg-accent-soft text-accent"
                        }`}
                      >
                        {o.status.replaceAll("_", " ")}
                      </span>
                    </div>
                    <div className="mt-1 text-xs text-ink-secondary">
                      {o.restaurant_name || o.restaurant_id} · ₹{o.total}
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </section>

        {/* Live Tracking Detail */}
        <section className="rounded-panel border border-surface-border bg-white p-6 shadow-card lg:col-span-2">
          {!selected ? (
            <div className="flex h-full min-h-[260px] flex-col items-center justify-center text-center">
              <div className="flex h-12 w-12 items-center justify-center rounded-full bg-brand-soft text-brand">
                <IconClock className="h-6 w-6" />
              </div>
              <p className="mt-3 text-sm font-semibold text-ink">Select an order to track</p>
              <p className="mt-1 text-xs text-ink-secondary">
                Choose any order on the left to view its live lifecycle timeline and receipt.
              </p>
            </div>
          ) : (
            <div className="space-y-6">
              <div className="flex flex-wrap items-start justify-between gap-4 border-b border-surface-border pb-4">
                <div>
                  <div className="text-[11px] font-bold uppercase tracking-wider text-brand">
                    {selected.restaurant_name || selected.restaurant_id}
                  </div>
                  <h2 className="mt-0.5 text-xl font-bold text-ink">{selected.order_id}</h2>
                  <div className="mt-1.5 flex flex-wrap items-center gap-3 text-xs text-ink-secondary">
                    <span className="inline-flex items-center gap-1">
                      <IconMapPin className="h-3.5 w-3.5 text-brand" />
                      {selected.address}
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <IconClock className="h-3.5 w-3.5 text-brand" />
                      ETA {selected.eta_minutes} min
                    </span>
                  </div>
                </div>
                <div className="text-right">
                  <div className="text-lg font-bold text-ink">₹{selected.total}</div>
                  <div className="text-[11px] text-ink-secondary">
                    {new Date(selected.placed_at).toLocaleString()}
                  </div>
                </div>
              </div>

              {/* Lifecycle Timeline */}
              {selected.status === "CANCELLED" ? (
                <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm font-semibold text-red-700">
                  Order was cancelled.
                </div>
              ) : (
                <div className="grid grid-cols-5 gap-2">
                  {STAGES.map((stage, idx) => {
                    const reached = activeStageIdx >= idx;
                    const current = activeStageIdx === idx;
                    return (
                      <div key={stage.key} className="flex flex-col items-center text-center">
                        <div
                          className={`flex h-7 w-7 items-center justify-center rounded-full border-2 text-xs font-bold transition ${
                            reached
                              ? "border-brand bg-brand text-white"
                              : "border-surface-border bg-canvas text-ink-subtle"
                          } ${current ? "ring-4 ring-brand-soft" : ""}`}
                        >
                          {reached ? <IconCheck className="h-3.5 w-3.5" /> : idx + 1}
                        </div>
                        <div
                          className={`mt-2 text-[10px] font-semibold leading-tight sm:text-[11px] ${
                            reached ? "text-brand" : "text-ink-subtle"
                          }`}
                        >
                          {stage.label}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}

              {/* Order Summary */}
              <div>
                <h3 className="mb-2 text-[11px] font-bold uppercase tracking-wider text-ink-secondary">
                  Order Summary (Price Snapshot)
                </h3>
                <div className="divide-y divide-surface-border rounded-xl border border-surface-border bg-canvas/50">
                  {(selected.items || []).map((item) => (
                    <div
                      key={item.dish_id}
                      className="flex items-center justify-between px-4 py-2.5 text-sm"
                    >
                      <span className="text-ink">
                        {item.name} <span className="text-ink-secondary">×{item.quantity}</span>
                      </span>
                      <span className="font-semibold text-ink">₹{item.line_total}</span>
                    </div>
                  ))}
                  <div className="flex items-center justify-between px-4 py-3 text-sm font-bold text-ink">
                    <span>Total Paid</span>
                    <span>₹{selected.total}</span>
                  </div>
                </div>
              </div>

              {error && (
                <div className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                  {error}
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-surface-border pt-4">
                <span className="text-xs text-ink-secondary">
                  Cancellation is allowed only while in PLACED or ACCEPTED status.
                </span>
                <button
                  type="button"
                  disabled={!selected.cancellable || cancelling}
                  onClick={() => handleCancel(selected.order_id)}
                  className="rounded-xl border border-red-300 bg-red-50 px-4 py-2 text-xs font-semibold text-red-700 transition hover:bg-red-100 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  {cancelling ? "Cancelling…" : "Cancel Order"}
                </button>
              </div>
            </div>
          )}
        </section>
      </div>
    </MainLayout>
  );
}
