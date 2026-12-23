"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Navbar } from "@/components/Navbar";
import {
  cancelOrder,
  getProfile,
  getStoredToken,
  listOrders,
  OrderRecord,
  trackOrder,
  UserProfile,
} from "@/lib/api";

const STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"] as const;

export default function OrdersPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [orders, setOrders] = useState<OrderRecord[]>([]);
  const [selected, setSelected] = useState<OrderRecord | null>(null);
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
      .catch(() => router.push("/auth"));
  }, [router, refreshOrders]);

  // G3: live polling of computed order status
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
      const detail = await trackOrder(orderId);
      setSelected(detail);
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

  const activeStageIdx = selected ? STAGES.indexOf(selected.status as (typeof STAGES)[number]) : -1;

  return (
    <div className="min-h-screen">
      <Navbar user={user} />
      <main className="mx-auto grid max-w-6xl grid-cols-1 gap-6 px-4 py-6 lg:grid-cols-3">
        <section className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm">
          <div className="mb-3 flex items-center justify-between">
            <h1 className="text-base font-bold text-zinc-900">Your Orders</h1>
            <button
              onClick={() => refreshOrders(selected?.order_id)}
              className="text-xs font-medium text-orange-600 hover:underline"
            >
              Refresh
            </button>
          </div>

          {orders.length === 0 ? (
            <p className="text-xs text-zinc-500">No orders placed yet.</p>
          ) : (
            <div className="space-y-2">
              {orders.map((o) => (
                <button
                  key={o.order_id}
                  onClick={() => handleSelect(o.order_id)}
                  className={`w-full rounded-xl border p-3 text-left transition ${
                    selected?.order_id === o.order_id
                      ? "border-orange-500 bg-orange-50/70"
                      : "border-zinc-200 hover:bg-zinc-50"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-zinc-900">{o.order_id}</span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                        o.status === "CANCELLED"
                          ? "bg-red-100 text-red-700"
                          : o.status === "DELIVERED"
                          ? "bg-emerald-100 text-emerald-700"
                          : "bg-orange-100 text-orange-800"
                      }`}
                    >
                      {o.status}
                    </span>
                  </div>
                  <div className="mt-1 text-xs text-zinc-600">
                    {o.restaurant_name || o.restaurant_id} · ₹{o.total}
                  </div>
                </button>
              ))}
            </div>
          )}
        </section>

        <section className="rounded-2xl border border-zinc-200 bg-white p-6 shadow-sm lg:col-span-2">
          {!selected ? (
            <p className="text-sm text-zinc-500">Select an order to view live tracking.</p>
          ) : (
            <div className="space-y-6">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <h2 className="text-lg font-bold text-zinc-900">{selected.order_id}</h2>
                  <p className="text-xs text-zinc-500">
                    {selected.restaurant_name} · Delivering to: {selected.address}
                  </p>
                </div>
                <div className="text-right">
                  <div className="text-sm font-bold text-zinc-900">₹{selected.total}</div>
                  <div className="text-xs text-zinc-500">ETA {selected.eta_minutes} min</div>
                </div>
              </div>

              {selected.status === "CANCELLED" ? (
                <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm font-medium text-red-700">
                  Order cancelled.
                </div>
              ) : (
                <div className="grid grid-cols-5 gap-2">
                  {STAGES.map((stage, idx) => {
                    const reached = activeStageIdx >= idx;
                    return (
                      <div key={stage} className="space-y-1.5">
                        <div
                          className={`h-2 rounded-full ${
                            reached ? "bg-orange-600" : "bg-zinc-200"
                          }`}
                        />
                        <div
                          className={`text-[10px] font-semibold ${
                            reached ? "text-orange-700" : "text-zinc-400"
                          }`}
                        >
                          {stage.replaceAll("_", " ")}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}

              <div>
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-zinc-500">
                  Items (Price Snapshot)
                </h3>
                <div className="divide-y divide-zinc-100 rounded-xl border border-zinc-200">
                  {(selected.items || []).map((item) => (
                    <div
                      key={item.dish_id}
                      className="flex items-center justify-between px-3 py-2 text-sm"
                    >
                      <span>
                        {item.name} × {item.quantity}
                      </span>
                      <span className="font-medium">₹{item.line_total}</span>
                    </div>
                  ))}
                </div>
              </div>

              {error && (
                <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                  {error}
                </div>
              )}

              <div className="flex items-center justify-between border-t border-zinc-100 pt-4">
                <span className="text-xs text-zinc-500">
                  Status updates automatically from placed_at. Cancel allowed in PLACED or ACCEPTED.
                </span>
                <button
                  disabled={!selected.cancellable || cancelling}
                  onClick={() => handleCancel(selected.order_id)}
                  className="rounded-lg border border-red-300 bg-red-50 px-4 py-2 text-xs font-semibold text-red-700 hover:bg-red-100 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  {cancelling ? "Cancelling..." : "Cancel Order"}
                </button>
              </div>
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
