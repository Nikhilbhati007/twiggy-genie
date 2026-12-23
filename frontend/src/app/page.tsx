"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Navbar } from "@/components/Navbar";
import {
  addUsualToCart,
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
  UserProfile,
  UsualRestaurant,
} from "@/lib/api";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  trace?: ToolTraceStep[];
}

export default function GenieChatPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [cart, setCart] = useState<CartView | null>(null);
  const [usuals, setUsuals] = useState<UsualRestaurant[]>([]);
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "welcome",
      role: "assistant",
      content:
        'Hi! Tell me what you feel like eating (e.g. "Something spicy under ₹300 within 30 minutes, no peanuts"). I’ll check all diet, allergen, and open-hours rules before adding anything.',
    },
  ]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [liveTrace, setLiveTrace] = useState<ToolTraceStep[]>([]);
  const [pendingPreview, setPendingPreview] = useState<PreviewOrder | null>(null);
  const [acksChecked, setAcksChecked] = useState<Record<string, boolean>>({});
  const [allergenOffer, setAllergenOffer] = useState<string[]>([]);
  const [latestOrder, setLatestOrder] = useState<OrderRecord | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refreshState = useCallback(async () => {
    const [c, u] = await Promise.all([getCart(), getUsuals().catch(() => ({ has_history: false, restaurants: [] }))]);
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
      .catch(() => router.push("/auth"));
  }, [router, refreshState]);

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
          onMessage: ({ reply }) => {
            setMessages((prev) => [
              ...prev,
              {
                id: `a_${Date.now()}`,
                role: "assistant",
                content: reply,
                trace: collectedTrace.length > 0 ? [...collectedTrace] : undefined,
              },
            ]);
          },
        }
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send message");
    } finally {
      setLiveTrace([]);
      setSending(false);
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
          message: "yes, confirm order",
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
    }
  }

  async function handleCartQty(dishId: string, quantity: number) {
    setError(null);
    try {
      const updated = await mutateCartItem(dishId, Math.max(0, quantity), "set");
      setCart(updated);
      setPendingPreview(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cart update failed");
    }
  }

  async function handleManualPreview() {
    setError(null);
    try {
      const prev = await previewOrderApi();
      setPendingPreview(prev);
      const initAcks: Record<string, boolean> = {};
      for (const key of prev.required_acknowledgements || []) initAcks[key] = false;
      setAcksChecked(initAcks);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Preview failed");
    }
  }

  async function handleOrderUsual(restaurantId?: string) {
    setError(null);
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

  return (
    <div className="min-h-screen">
      <Navbar user={user} />

      <main className="mx-auto grid max-w-6xl grid-cols-1 gap-6 px-4 py-6 lg:grid-cols-3">
        {/* Left/Center: Genie Chat + G1 Readable Tool Trace */}
        <section className="flex h-[calc(100vh-8rem)] flex-col rounded-2xl border border-zinc-200 bg-white shadow-sm lg:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-100 px-4 py-3">
            <div>
              <h1 className="text-sm font-bold text-zinc-900">Genie Concierge</h1>
              <p className="text-xs text-zinc-500">Calls /mcp tools with your token & policy rules</p>
            </div>
            <div className="flex flex-wrap gap-1.5">
              <button
                type="button"
                onClick={() => sendMessage("Something spicy under ₹300 within 30 minutes")}
                className="rounded-full bg-orange-50 px-2.5 py-1 text-xs font-medium text-orange-800 hover:bg-orange-100"
              >
                Spicy under ₹300
              </button>
              <button
                type="button"
                onClick={() => sendMessage("Bhai kuch teekha veg aur bina peanuts ke 400 ke andar bhej do")}
                className="rounded-full bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800 hover:bg-amber-100"
              >
                Hinglish sample
              </button>
            </div>
          </div>

          {/* Session Allergen Offer Banner */}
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

          {/* Chat Messages */}
          <div className="flex-1 space-y-4 overflow-y-auto p-4">
            {messages.map((m) => (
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

                {/* G1: Readable Tool Trace */}
                {m.trace && m.trace.length > 0 && (
                  <details className="mt-1.5 w-full max-w-[85%] rounded-xl border border-zinc-200 bg-white px-3 py-2 text-xs">
                    <summary className="cursor-pointer font-semibold text-zinc-700">
                      Tool trace ({m.trace.length} MCP call{m.trace.length > 1 ? "s" : ""})
                    </summary>
                    <div className="mt-2 space-y-1.5">
                      {m.trace.map((t) => (
                        <div
                          key={t.step}
                          className={`rounded-lg border px-2.5 py-1.5 ${
                            t.ok ? "border-emerald-200 bg-emerald-50/50" : "border-red-200 bg-red-50/50"
                          }`}
                        >
                          <div className="flex items-center justify-between font-mono text-[11px]">
                            <span className="font-semibold text-zinc-800">
                              #{t.step} {t.tool}
                            </span>
                            <span className={t.ok ? "text-emerald-700" : "text-red-700"}>
                              {t.ok ? "OK" : "BLOCKED"}
                            </span>
                          </div>
                          <div className="mt-0.5 text-zinc-700">{t.summary}</div>
                        </div>
                      ))}
                    </div>
                  </details>
                )}
              </div>
            ))}

            {sending && (
              <div className="space-y-1.5 rounded-xl border border-orange-200 bg-orange-50/60 p-3 text-xs">
                <div className="font-semibold text-orange-900">Genie is working...</div>
                {liveTrace.map((t) => (
                  <div key={t.step} className="text-zinc-700">
                    #{t.step} <code>{t.tool}</code> — {t.summary}
                  </div>
                ))}
              </div>
            )}

            {latestOrder && (
              <div className="flex items-center justify-between rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900">
                <span>
                  Order <strong>{latestOrder.order_id}</strong> is <strong>{latestOrder.status}</strong> (ETA{" "}
                  {latestOrder.eta_minutes} min).
                </span>
                <Link href="/orders" className="font-semibold text-emerald-800 underline">
                  Track order →
                </Link>
              </div>
            )}
          </div>

          {error && (
            <div className="mx-4 mb-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
              {error}
            </div>
          )}

          {/* Input */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage(input);
            }}
            className="flex gap-2 border-t border-zinc-100 p-3"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask Genie in English or Hinglish..."
              className="flex-1 rounded-xl border border-zinc-300 px-3.5 py-2 text-sm focus:border-orange-500 focus:outline-none"
            />
            <button
              type="submit"
              disabled={sending || !input.trim()}
              className="rounded-xl bg-orange-600 px-4 py-2 text-sm font-semibold text-white hover:bg-orange-700 disabled:opacity-50"
            >
              Send
            </button>
          </form>
        </section>

        {/* Right Column: G2 Usuals + Live Cart + Confirmation Card */}
        <aside className="space-y-4">
          {/* G2: Usual Order */}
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
                  disabled={usuals[0].safe_items.length === 0}
                  className="mt-2.5 w-full rounded-lg bg-zinc-900 py-1.5 text-xs font-semibold text-white hover:bg-zinc-800 disabled:opacity-40"
                >
                  Add usual to cart
                </button>
              </div>
            </div>
          )}

          {/* Live Cart */}
          <div className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-bold text-zinc-900">Live Cart</h2>
              {cart?.eta_minutes != null && (
                <span className="rounded-full bg-orange-100 px-2 py-0.5 text-[11px] font-semibold text-orange-800">
                  ETA {cart.eta_minutes} min
                </span>
              )}
            </div>

            {!cart || cart.items.length === 0 ? (
              <p className="mt-3 text-xs text-zinc-500">Your cart is empty.</p>
            ) : (
              <div className="mt-3 space-y-3">
                <div className="text-xs font-medium text-zinc-600">{cart.restaurant_name}</div>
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
                          className="h-6 w-6 rounded border border-zinc-300 font-bold hover:bg-zinc-100"
                        >
                          -
                        </button>
                        <span className="w-5 text-center font-semibold">{item.quantity}</span>
                        <button
                          onClick={() => handleCartQty(item.dish_id, item.quantity + 1)}
                          className="h-6 w-6 rounded border border-zinc-300 font-bold hover:bg-zinc-100"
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
                    className="w-full rounded-xl bg-orange-600 py-2 text-xs font-semibold text-white hover:bg-orange-700"
                  >
                    Preview Order
                  </button>
                )}
              </div>
            )}
          </div>

          {/* Pending Preview Confirmation Card */}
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
                {sending ? "Placing order..." : "Confirm & Place Order"}
              </button>
            </div>
          )}
        </aside>
      </main>
    </div>
  );
}
