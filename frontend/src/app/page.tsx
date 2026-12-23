"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Navbar } from "@/components/Navbar";
import {
  addUsualToCart,
  cancelOrder,
  CartView,
  getCart,
  getProfile,
  getStoredToken,
  getUsuals,
  mutateCartItem,
  OrderRecord,
  PreviewOrder,
  previewOrderApi,
  saveSessionAllergens,
  streamChat,
  ToolTraceStep,
  trackOrder,
  UserProfile,
  UsualRestaurant,
} from "@/lib/api";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  trace?: ToolTraceStep[];
  metrics?: { tool_calls: number; latency_ms: number; cost_usd: number };
}

const TOOL_LABELS: Record<string, string> = {
  search_restaurants: "Searching restaurants",
  get_menu: "Retrieving menu",
  add_to_cart: "Modifying cart",
  view_cart: "Syncing cart",
  preview_order: "Generating order preview",
  place_order: "Placing order",
  track_order: "Checking order status",
  cancel_order: "Cancelling order",
};

const ORDER_STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"] as const;

function formatToolArgs(args: Record<string, unknown>): string {
  const entries = Object.entries(args || {}).filter(([, v]) => v !== null && v !== undefined);
  if (entries.length === 0) return "no arguments";
  return entries
    .map(([k, v]) => `${k}=${Array.isArray(v) ? `[${v.join(", ")}]` : String(v)}`)
    .join(" · ");
}

function ToolTraceTimeline({
  trace,
  defaultOpen = false,
}: {
  trace: ToolTraceStep[];
  defaultOpen?: boolean;
}) {
  const hasBlocked = trace.some((t) => !t.ok);
  return (
    <details
      open={defaultOpen || hasBlocked}
      className="mt-2 w-full max-w-[90%] rounded-xl border border-zinc-200 bg-white px-3 py-2 text-xs shadow-sm"
    >
      <summary className="flex cursor-pointer items-center justify-between font-semibold text-zinc-700">
        <span>
          Tool execution trace ({trace.length} MCP call{trace.length > 1 ? "s" : ""})
        </span>
        {hasBlocked && (
          <span className="rounded-full bg-red-100 px-2 py-0.5 text-[10px] font-bold text-red-700">
            Policy guard triggered
          </span>
        )}
      </summary>
      <div className="mt-2 space-y-2 border-l-2 border-zinc-200 pl-3">
        {trace.map((t) => (
          <div
            key={`${t.step}-${t.tool}`}
            className={`rounded-lg border px-2.5 py-2 ${
              t.ok ? "border-emerald-200 bg-emerald-50/50" : "border-red-200 bg-red-50/60"
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold text-zinc-900">
                #{t.step} {TOOL_LABELS[t.tool] || t.tool}{" "}
                <code className="rounded bg-white/80 px-1 py-0.5 text-[10px] font-normal text-zinc-600">
                  {t.tool}
                </code>
              </span>
              <span
                className={`rounded-full px-1.5 py-0.5 text-[10px] font-bold ${
                  t.ok ? "bg-emerald-100 text-emerald-800" : "bg-red-100 text-red-800"
                }`}
              >
                {t.ok ? "OK" : "BLOCKED"}
              </span>
            </div>
            <div className="mt-1 font-mono text-[10px] text-zinc-500">
              {formatToolArgs(t.args)}
            </div>
            <div className="mt-1 text-zinc-800">{t.summary}</div>
          </div>
        ))}
      </div>
    </details>
  );
}

export default function GenieChatPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [cart, setCart] = useState<CartView | null>(null);
  const [usuals, setUsuals] = useState<UsualRestaurant[]>([]);
  const [bootLoading, setBootLoading] = useState(true);
  const [syncingCart, setSyncingCart] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "welcome",
      role: "assistant",
      content:
        'Hi! Tell me what you feel like eating (e.g. "Something spicy under ₹300 within 30 minutes, no peanuts"). I’ll check all diet, allergen, budget, and open-hours rules via /mcp before adding anything.',
    },
  ]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [liveTrace, setLiveTrace] = useState<ToolTraceStep[]>([]);
  const [pendingPreview, setPendingPreview] = useState<PreviewOrder | null>(null);
  const [acksChecked, setAcksChecked] = useState<Record<string, boolean>>({});
  const [allergenOffer, setAllergenOffer] = useState<string[]>([]);
  const [latestOrder, setLatestOrder] = useState<OrderRecord | null>(null);
  const [cancellingOrder, setCancellingOrder] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const syncCartFromBackend = useCallback(async () => {
    setSyncingCart(true);
    try {
      const freshCart = await getCart();
      setCart(freshCart);
    } catch {
      // keep existing error handling for active calls
    } finally {
      setSyncingCart(false);
    }
  }, []);

  const refreshState = useCallback(async () => {
    const [c, u] = await Promise.all([
      getCart(),
      getUsuals().catch(() => ({ has_history: false, restaurants: [] })),
    ]);
    setCart(c);
    setUsuals(u.restaurants || []);
  }, []);

  useEffect(() => {
    if (!getStoredToken()) {
      router.push("/auth");
      return;
    }
    getProfile()
      .then((prof) => {
        setUser(prof);
        return refreshState();
      })
      .catch(() => router.push("/auth"))
      .finally(() => setBootLoading(false));
  }, [router, refreshState]);

  // Keep cart synced with backend whenever user returns to this tab
  useEffect(() => {
    const onFocus = () => {
      if (getStoredToken()) {
        syncCartFromBackend();
      }
    };
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
  }, [syncCartFromBackend]);

  // Poll live order status right inside Chat & Cart once an order is placed
  useEffect(() => {
    if (!latestOrder || latestOrder.status === "DELIVERED" || latestOrder.status === "CANCELLED") {
      return;
    }
    const timer = setInterval(() => {
      trackOrder(latestOrder.order_id)
        .then((fresh) => setLatestOrder(fresh))
        .catch(() => {});
    }, 5000);
    return () => clearInterval(timer);
  }, [latestOrder]);

  async function sendMessage(text: string) {
    const trimmed = text.trim();
    if (!trimmed || sending) return;
    setInput("");
    setError(null);
    setSending(true);
    setLiveTrace([]);

    const userMsg: ChatMessage = { id: `u_${Date.now()}`, role: "user", content: trimmed };
    setMessages((prev) => [...prev, userMsg]);

    const collectedTrace: ToolTraceStep[] = [];
    let turnMetrics: { tool_calls: number; latency_ms: number; cost_usd: number } | undefined;
    try {
      await streamChat(
        { message: trimmed, session_id: "web" },
        {
          onTrace: (step) => {
            collectedTrace.push(step);
            setLiveTrace([...collectedTrace]);
          },
          onCart: (c) => setCart(c),
          onPreview: (p) => {
            setPendingPreview(p);
            const initAcks: Record<string, boolean> = {};
            for (const key of p.required_acknowledgements || []) initAcks[key] = false;
            setAcksChecked(initAcks);
          },
          onOrder: (o) => {
            setLatestOrder(o);
            setPendingPreview(null);
          },
          onAllergenOffer: (list) => setAllergenOffer(list),
          onDone: (metrics) => {
            turnMetrics = metrics;
          },
          onMessage: ({ reply }) => {
            setMessages((prev) => [
              ...prev,
              {
                id: `a_${Date.now()}`,
                role: "assistant",
                content: reply,
                trace: collectedTrace.length > 0 ? [...collectedTrace] : undefined,
                metrics: turnMetrics,
              },
            ]);
          },
        }
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to reach Genie backend";
      setError(msg);
      setMessages((prev) => [
        ...prev,
        {
          id: `err_${Date.now()}`,
          role: "assistant",
          content: `Request could not be completed: ${msg}`,
          trace: collectedTrace.length > 0 ? [...collectedTrace] : undefined,
        },
      ]);
    } finally {
      setLiveTrace([]);
      setSending(false);
      // Always re-sync cart from backend after every turn
      await syncCartFromBackend();
    }
  }

  async function handleConfirmPreview() {
    if (!pendingPreview || sending) return;
    const reqAcks = pendingPreview.required_acknowledgements || [];
    const selectedAcks = reqAcks.filter((k) => acksChecked[k]);
    if (selectedAcks.length < reqAcks.length) {
      setError("Please check all required budget/high-value acknowledgements before confirming.");
      return;
    }

    setSending(true);
    setError(null);
    const collectedTrace: ToolTraceStep[] = [];
    try {
      await streamChat(
        {
          message: "yes",
          session_id: "web",
          confirm_preview_id: pendingPreview.confirmation_id,
          acknowledgements: selectedAcks,
        },
        {
          onTrace: (step) => {
            collectedTrace.push(step);
            setLiveTrace([...collectedTrace]);
          },
          onCart: (c) => setCart(c),
          onOrder: (o) => {
            setLatestOrder(o);
            setPendingPreview(null);
            refreshState();
          },
          onMessage: ({ reply }) => {
            setMessages((prev) => [
              ...prev,
              {
                id: `a_${Date.now()}`,
                role: "assistant",
                content: reply,
                trace: collectedTrace,
              },
            ]);
          },
        }
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Order confirmation failed");
    } finally {
      setLiveTrace([]);
      setSending(false);
      await syncCartFromBackend();
    }
  }

  async function handleCartQty(dishId: string, quantity: number) {
    setError(null);
    setSyncingCart(true);
    try {
      const updated = await mutateCartItem(dishId, Math.max(0, quantity), "set");
      setCart(updated);
      setPendingPreview(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cart update failed");
      await syncCartFromBackend();
    } finally {
      setSyncingCart(false);
    }
  }

  async function handleManualPreview() {
    setError(null);
    setSyncingCart(true);
    try {
      const prev = await previewOrderApi();
      setPendingPreview(prev);
      const initAcks: Record<string, boolean> = {};
      for (const key of prev.required_acknowledgements || []) initAcks[key] = false;
      setAcksChecked(initAcks);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Preview failed");
    } finally {
      setSyncingCart(false);
    }
  }

  async function handleOrderUsual(restaurantId?: string) {
    setError(null);
    setSyncingCart(true);
    try {
      const res = await addUsualToCart(restaurantId);
      setCart(res.cart);
      const skippedNote =
        res.skipped_items?.length > 0
          ? ` (Skipped ${res.skipped_items.length} item(s) blocked by current policy.)`
          : "";
      setMessages((prev) => [
        ...prev,
        {
          id: `usual_${Date.now()}`,
          role: "assistant",
          content: `Added your usual items from ${res.restaurant_name} after re-checking policy rules${skippedNote}. Review your cart and click Preview Order when ready.`,
        },
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load usual order");
    } finally {
      setSyncingCart(false);
    }
  }

  async function handleCancelLatestOrder() {
    if (!latestOrder || !latestOrder.cancellable || cancellingOrder) return;
    setCancellingOrder(true);
    setError(null);
    try {
      const updated = await cancelOrder(latestOrder.order_id);
      setLatestOrder(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to cancel order");
    } finally {
      setCancellingOrder(false);
    }
  }

  async function handleSaveAllergens() {
    if (allergenOffer.length === 0) return;
    try {
      const res = await saveSessionAllergens(allergenOffer);
      setUser((prev) => (prev ? { ...prev, allergens: res.allergens } : prev));
      setAllergenOffer([]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save allergens");
    }
  }

  const stageIdx = latestOrder
    ? ORDER_STAGES.indexOf(latestOrder.status as (typeof ORDER_STAGES)[number])
    : -1;

  return (
    <div className="min-h-screen">
      <Navbar user={user} />

      <main className="mx-auto grid max-w-6xl grid-cols-1 gap-6 px-4 py-6 lg:grid-cols-3">
        {/* Left/Center: Genie Chat + Transparent MCP Tool Execution */}
        <section className="flex h-[calc(100vh-8rem)] flex-col rounded-2xl border border-zinc-200 bg-white shadow-sm lg:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-100 px-4 py-3">
            <div>
              <h1 className="text-sm font-bold text-zinc-900">Genie Concierge</h1>
              <p className="text-xs text-zinc-500">
                Live MCP tool transparency · policy rules enforced server-side
              </p>
            </div>
            <div className="flex flex-wrap gap-1.5">
              <button
                type="button"
                onClick={() => sendMessage("Something spicy under ₹300 within 30 minutes")}
                disabled={sending || bootLoading}
                className="rounded-full bg-orange-50 px-2.5 py-1 text-xs font-medium text-orange-800 hover:bg-orange-100 disabled:opacity-50"
              >
                Spicy under ₹300
              </button>
              <button
                type="button"
                onClick={() =>
                  sendMessage("Bhai kuch teekha veg aur bina peanuts ke 400 ke andar bhej do")
                }
                disabled={sending || bootLoading}
                className="rounded-full bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800 hover:bg-amber-100 disabled:opacity-50"
              >
                Hinglish sample
              </button>
            </div>
          </div>

          {allergenOffer.length > 0 && (
            <div className="flex items-center justify-between border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-900">
              <span>
                Save <strong>{allergenOffer.join(", ")}</strong> to your profile allergens permanently?
              </span>
              <div className="flex gap-2">
                <button
                  onClick={handleSaveAllergens}
                  className="rounded-md bg-amber-700 px-2.5 py-1 font-semibold text-white hover:bg-amber-800"
                >
                  Save to profile
                </button>
                <button
                  onClick={() => setAllergenOffer([])}
                  className="rounded-md px-2 py-1 text-amber-800 hover:bg-amber-100"
                >
                  Dismiss
                </button>
              </div>
            </div>
          )}

          <div className="flex-1 space-y-4 overflow-y-auto p-4">
            {bootLoading ? (
              <div className="py-12 text-center text-sm text-zinc-500">
                Loading your profile and syncing cart…
              </div>
            ) : (
              messages.map((m) => (
                <div
                  key={m.id}
                  className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}
                >
                  <div
                    className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-4 py-2.5 text-sm ${
                      m.role === "user"
                        ? "bg-orange-600 text-white"
                        : "border border-zinc-200 bg-zinc-50 text-zinc-900"
                    }`}
                  >
                    {m.content}
                  </div>
                  {m.trace && m.trace.length > 0 && <ToolTraceTimeline trace={m.trace} />}
                  {m.metrics && m.metrics.tool_calls > 0 && (
                    <div className="mt-1 text-[10px] text-zinc-400">
                      {m.metrics.tool_calls} tool call{m.metrics.tool_calls > 1 ? "s" : ""} ·{" "}
                      {m.metrics.latency_ms} ms
                    </div>
                  )}
                </div>
              ))
            )}

            {sending && (
              <div className="space-y-2 rounded-xl border border-orange-200 bg-orange-50/70 p-3 text-xs">
                <div className="flex items-center gap-2 font-semibold text-orange-900">
                  <span className="h-2 w-2 animate-pulse rounded-full bg-orange-600" />
                  Genie is executing MCP tools…
                </div>
                {liveTrace.length === 0 ? (
                  <div className="text-zinc-600">Planning next step…</div>
                ) : (
                  <div className="space-y-1">
                    {liveTrace.map((t) => (
                      <div key={t.step} className="flex items-center justify-between text-zinc-800">
                        <span>
                          #{t.step} <strong>{TOOL_LABELS[t.tool] || t.tool}</strong> — {t.summary}
                        </span>
                        <span
                          className={`rounded-full px-1.5 py-0.5 text-[10px] font-bold ${
                            t.ok ? "bg-emerald-100 text-emerald-700" : "bg-red-100 text-red-700"
                          }`}
                        >
                          {t.ok ? "OK" : "BLOCKED"}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {latestOrder && (
              <div className="space-y-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-950">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span>
                    Order <strong>{latestOrder.order_id}</strong> ·{" "}
                    <strong>{latestOrder.status}</strong> (ETA {latestOrder.eta_minutes} min)
                  </span>
                  <div className="flex items-center gap-2">
                    {latestOrder.cancellable && (
                      <button
                        onClick={handleCancelLatestOrder}
                        disabled={cancellingOrder}
                        className="rounded border border-red-300 bg-white px-2 py-0.5 font-semibold text-red-700 hover:bg-red-50 disabled:opacity-50"
                      >
                        {cancellingOrder ? "Cancelling…" : "Cancel"}
                      </button>
                    )}
                    <Link href="/orders" className="font-semibold text-emerald-800 underline">
                      Track order →
                    </Link>
                  </div>
                </div>
                {latestOrder.status !== "CANCELLED" && (
                  <div className="grid grid-cols-5 gap-1">
                    {ORDER_STAGES.map((stage, idx) => (
                      <div
                        key={stage}
                        title={stage}
                        className={`h-1.5 rounded-full ${
                          stageIdx >= idx ? "bg-emerald-600" : "bg-emerald-200"
                        }`}
                      />
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>

          {error && (
            <div className="mx-4 mb-2 flex items-start justify-between gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
              <span>{error}</span>
              <button
                type="button"
                onClick={() => setError(null)}
                className="font-semibold text-red-800 hover:underline"
              >
                Dismiss
              </button>
            </div>
          )}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage(input);
            }}
            className="flex gap-2 border-t border-zinc-100 p-3"
          >
            <label htmlFor="chat-input" className="sr-only">
              Ask Genie
            </label>
            <input
              id="chat-input"
              name="message"
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask Genie in English or Hinglish..."
              className="flex-1 rounded-xl border border-zinc-300 px-3.5 py-2 text-sm focus:border-orange-500 focus:outline-none"
            />
            <button
              type="submit"
              disabled={sending || bootLoading || !input.trim()}
              className="rounded-xl bg-orange-600 px-4 py-2 text-sm font-semibold text-white hover:bg-orange-700 disabled:opacity-50"
            >
              {sending ? "Working…" : "Send"}
            </button>
          </form>
        </section>

        {/* Right Column: G2 Usuals + Backend-Synced Live Cart + Confirmation Card */}
        <aside className="space-y-4">
          {usuals.length > 0 && (
            <div className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-bold text-zinc-900">Your Usual (G2)</h2>
                <span className="text-[11px] text-zinc-500">Policy re-checked</span>
              </div>
              <div className="mt-2 rounded-xl bg-zinc-50 p-3 text-xs">
                <div className="font-semibold text-zinc-800">{usuals[0].restaurant_name}</div>
                <div className="mt-1 text-zinc-600">
                  {usuals[0].safe_items.map((i) => `${i.name} ×${i.quantity}`).join(", ") ||
                    "No safe usual items right now"}
                </div>
                <button
                  onClick={() => handleOrderUsual(usuals[0].restaurant_id)}
                  disabled={usuals[0].safe_items.length === 0 || syncingCart}
                  className="mt-2.5 w-full rounded-lg bg-zinc-900 py-1.5 text-xs font-semibold text-white hover:bg-zinc-800 disabled:opacity-40"
                >
                  {syncingCart ? "Syncing…" : "Add usual to cart"}
                </button>
              </div>
            </div>
          )}

          <div className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <h2 className="text-sm font-bold text-zinc-900">Live Cart</h2>
                {syncingCart && (
                  <span className="text-[10px] font-medium text-orange-600">Syncing…</span>
                )}
              </div>
              <div className="flex items-center gap-2">
                {cart?.eta_minutes != null && (
                  <span className="rounded-full bg-orange-100 px-2 py-0.5 text-[11px] font-semibold text-orange-800">
                    ETA {cart.eta_minutes} min
                  </span>
                )}
                <button
                  type="button"
                  onClick={syncCartFromBackend}
                  disabled={syncingCart}
                  className="text-[11px] font-medium text-zinc-500 hover:text-zinc-900 hover:underline disabled:opacity-40"
                >
                  Sync
                </button>
              </div>
            </div>

            {bootLoading ? (
              <p className="mt-3 text-xs text-zinc-500">Syncing cart from backend…</p>
            ) : !cart || cart.items.length === 0 ? (
              <p className="mt-3 text-xs text-zinc-500">Your cart is empty.</p>
            ) : (
              <div className="mt-3 space-y-3">
                <div className="flex items-center justify-between text-xs text-zinc-600">
                  <span className="font-medium">{cart.restaurant_name}</span>
                  <span className="font-mono text-[10px] text-zinc-400">v{cart.version}</span>
                </div>
                <div className="divide-y divide-zinc-100">
                  {cart.items.map((item) => (
                    <div key={item.dish_id} className="flex items-center justify-between py-2 text-xs">
                      <div>
                        <div className="font-medium text-zinc-900">{item.name}</div>
                        <div className="text-zinc-500">₹{item.unit_price} each</div>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <button
                          onClick={() => handleCartQty(item.dish_id, item.quantity - 1)}
                          disabled={syncingCart}
                          aria-label={`Decrease ${item.name} quantity`}
                          className="h-6 w-6 rounded border border-zinc-300 font-bold hover:bg-zinc-100 disabled:opacity-40"
                        >
                          -
                        </button>
                        <span className="w-5 text-center font-semibold">{item.quantity}</span>
                        <button
                          onClick={() => handleCartQty(item.dish_id, item.quantity + 1)}
                          disabled={syncingCart}
                          aria-label={`Increase ${item.name} quantity`}
                          className="h-6 w-6 rounded border border-zinc-300 font-bold hover:bg-zinc-100 disabled:opacity-40"
                        >
                          +
                        </button>
                      </div>
                    </div>
                  ))}
                </div>

                {cart.warnings.length > 0 && (
                  <div className="rounded-lg border border-amber-200 bg-amber-50 p-2 text-[11px] text-amber-900">
                    {cart.warnings.map((w, i) => (
                      <div key={i}>• {w}</div>
                    ))}
                  </div>
                )}

                <div className="flex items-center justify-between border-t border-zinc-100 pt-2 text-sm font-bold">
                  <span>Total</span>
                  <span>₹{cart.total}</span>
                </div>

                {!pendingPreview && (
                  <button
                    onClick={handleManualPreview}
                    disabled={syncingCart}
                    className="w-full rounded-xl bg-orange-600 py-2 text-xs font-semibold text-white hover:bg-orange-700 disabled:opacity-50"
                  >
                    {syncingCart ? "Generating preview…" : "Preview Order"}
                  </button>
                )}
              </div>
            )}
          </div>

          {pendingPreview && (
            <div className="rounded-2xl border-2 border-orange-500 bg-white p-4 shadow-sm">
              <h3 className="text-sm font-bold text-zinc-900">Confirm Your Order</h3>
              <p className="mt-1 text-xs text-zinc-600">
                Total <strong>₹{pendingPreview.total}</strong> · ETA{" "}
                <strong>{pendingPreview.eta_minutes} min</strong>
              </p>
              <p className="mt-0.5 text-[11px] text-zinc-500">Deliver to: {pendingPreview.address}</p>

              {(pendingPreview.required_acknowledgements || []).length > 0 && (
                <div className="mt-3 space-y-2 rounded-lg bg-amber-50 p-2.5 text-xs text-amber-950">
                  {pendingPreview.required_acknowledgements.map((ack) => (
                    <label key={ack} className="flex cursor-pointer items-start gap-2">
                      <input
                        type="checkbox"
                        checked={Boolean(acksChecked[ack])}
                        onChange={(e) =>
                          setAcksChecked((prev) => ({ ...prev, [ack]: e.target.checked }))
                        }
                        className="mt-0.5"
                      />
                      <span>
                        {ack === "over_2000"
                          ? "Second confirmation: I approve placing an order above ₹2,000."
                          : "I acknowledge this order exceeds my profile budget."}
                      </span>
                    </label>
                  ))}
                </div>
              )}

              <button
                onClick={handleConfirmPreview}
                disabled={sending}
                className="mt-3 w-full rounded-xl bg-emerald-600 py-2 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
              >
                {sending ? "Placing order…" : "Confirm & Place Order"}
              </button>
            </div>
          )}
        </aside>
      </main>
    </div>
  );
}
