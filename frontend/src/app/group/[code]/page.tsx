"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { DishRecommendationCard } from "@/components/recommendations/DishRecommendationCard";
import { BrandMark, IconCheck, IconShield, IconUsers } from "@/components/ui/Icons";
import {
  addGroupOrderItem,
  CANONICAL_ALLERGENS,
  checkoutGroupOrder,
  DIETS,
  getGroupOrder,
  getProfile,
  getStoredToken,
  GroupOrderView,
  joinGroupOrder,
  UserProfile,
} from "@/lib/api";

export default function GroupRoomPage() {
  const params = useParams<{ code: string }>();
  const code = String(params?.code || "").toUpperCase();
  const router = useRouter();

  const [user, setUser] = useState<UserProfile | null>(null);
  const [group, setGroup] = useState<GroupOrderView | null>(null);
  const [memberName, setMemberName] = useState("");
  const [diet, setDiet] = useState("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [joined, setJoined] = useState(false);
  const [copied, setCopied] = useState(false);
  const [addingId, setAddingId] = useState<string | null>(null);
  const [checkingOut, setCheckingOut] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadGroup = useCallback(async () => {
    try {
      const g = await getGroupOrder(code);
      setGroup(g);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load group order");
    }
  }, [code]);

  useEffect(() => {
    loadGroup();
    if (getStoredToken()) {
      getProfile()
        .then((p) => {
          setUser(p);
          setMemberName((prev) => prev || p.email.split("@")[0] || "Host");
        })
        .catch(() => {});
    }
  }, [loadGroup]);

  function toggleAllergen(item: string) {
    setAllergens((prev) => (prev.includes(item) ? prev.filter((a) => a !== item) : [...prev, item]));
  }

  async function handleJoin(e: React.FormEvent) {
    e.preventDefault();
    if (!memberName.trim()) return;
    setError(null);
    try {
      const updated = await joinGroupOrder(code, { name: memberName.trim(), diet, allergens });
      setGroup(updated);
      setJoined(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to join group");
    }
  }

  async function handleAddDish(dishId: string) {
    const actor = memberName.trim() || "Guest";
    setAddingId(dishId);
    setError(null);
    try {
      const updated = await addGroupOrderItem(code, { dish_id: dishId, quantity: 1, added_by: actor });
      setGroup(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Item blocked by group rules");
    } finally {
      setAddingId(null);
    }
  }

  async function handleCheckout() {
    setCheckingOut(true);
    setError(null);
    try {
      await checkoutGroupOrder(code);
      router.push("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Checkout failed");
    } finally {
      setCheckingOut(false);
    }
  }

  async function copyShareLink() {
    const url = typeof window !== "undefined" ? window.location.href : "";
    if (url && navigator.clipboard) {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  }

  const isHost = Boolean(user && group && user.id === group.host_user_id);

  return (
    <div className="min-h-screen bg-canvas">
      <header className="border-b border-surface-border bg-white px-4 py-3 lg:px-8">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3">
          <Link href="/" className="flex items-center gap-2.5">
            <BrandMark className="h-8 w-8" />
            <div>
              <div className="text-sm font-bold text-brand">Twiggy Genie · Group Order</div>
              <div className="font-mono text-[11px] text-ink-secondary">{code}</div>
            </div>
          </Link>
          <button
            type="button"
            onClick={copyShareLink}
            className="inline-flex items-center gap-1.5 rounded-xl bg-brand px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-hover"
          >
            {copied ? <IconCheck className="h-3.5 w-3.5" /> : <IconUsers className="h-3.5 w-3.5" />}
            {copied ? "Link Copied!" : "Copy Share Link"}
          </button>
        </div>
      </header>

      <main className="mx-auto max-w-5xl space-y-6 px-4 py-6 lg:px-8">
        {error && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-700">
            {error}
          </div>
        )}

        {!group ? (
          <div className="py-12 text-center text-sm text-ink-secondary">Loading shared group cart…</div>
        ) : (
          <>
            {/* Combined Rules Banner */}
            <section className="rounded-panel border border-brand/25 bg-white p-5 shadow-card">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <div className="inline-flex items-center gap-1 text-[10px] font-bold uppercase tracking-wider text-brand">
                    <IconShield className="h-3.5 w-3.5" />
                    Shared Group Rules (Strictest Intersection)
                  </div>
                  <h1 className="mt-1 text-lg font-bold text-ink">{group.restaurant_name}</h1>
                  <p className="mt-0.5 text-xs text-ink-secondary">
                    Effective diet: <strong className="capitalize text-brand">{group.effective_diet}</strong> ·
                    Blocked allergens:{" "}
                    <strong className="text-red-700">
                      {group.effective_allergens.length > 0 ? group.effective_allergens.join(", ") : "None"}
                    </strong>
                  </p>
                </div>
                <div className="text-right text-xs">
                  <div className="font-bold text-ink">Group Total: ₹{group.total}</div>
                  <div className="text-ink-secondary">{group.members.length} member(s) · {group.status}</div>
                </div>
              </div>

              <div className="mt-3 flex flex-wrap gap-1.5">
                {group.members.map((m) => (
                  <span
                    key={m.id}
                    className="rounded-full border border-surface-border bg-canvas px-2.5 py-1 text-[11px] text-ink"
                  >
                    <strong>{m.name}</strong> ({m.diet}
                    {m.allergens.length > 0 ? `, no ${m.allergens.join("/")}` : ""})
                  </span>
                ))}
              </div>
            </section>

            {/* Join Form for Friends */}
            {!joined && !isHost && group.status === "OPEN" && (
              <form
                onSubmit={handleJoin}
                className="rounded-panel border border-surface-border bg-white p-5 shadow-card space-y-3"
              >
                <h2 className="text-sm font-bold text-ink">Join this group with your preferences</h2>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <input
                    type="text"
                    required
                    value={memberName}
                    onChange={(e) => setMemberName(e.target.value)}
                    placeholder="Your name"
                    className="rounded-xl border border-surface-border bg-canvas px-3 py-2 text-sm"
                  />
                  <select
                    value={diet}
                    onChange={(e) => setDiet(e.target.value)}
                    className="rounded-xl border border-surface-border bg-canvas px-3 py-2 text-sm capitalize"
                  >
                    {DIETS.map((d) => (
                      <option key={d} value={d}>{d}</option>
                    ))}
                  </select>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {CANONICAL_ALLERGENS.map((a) => (
                    <button
                      type="button"
                      key={a}
                      onClick={() => toggleAllergen(a)}
                      className={`rounded-full border px-2.5 py-1 text-xs ${
                        allergens.includes(a)
                          ? "border-red-400 bg-red-50 text-red-700"
                          : "border-surface-border bg-canvas text-ink-secondary"
                      }`}
                    >
                      {a}
                    </button>
                  ))}
                </div>
                <button
                  type="submit"
                  className="rounded-xl bg-brand px-4 py-2 text-xs font-semibold text-white hover:bg-brand-hover"
                >
                  Join Group &amp; Apply My Rules
                </button>
              </form>
            )}

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
              {/* Group Menu */}
              <div className="space-y-2 lg:col-span-2">
                <h2 className="text-sm font-bold text-ink">Menu (filtered for everyone)</h2>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {group.menu.map((dish) => (
                    <DishRecommendationCard
                      key={dish.id}
                      dish={dish}
                      cuisine={group.cuisine}
                      adding={addingId === dish.id}
                      onAdd={group.status === "OPEN" ? handleAddDish : undefined}
                    />
                  ))}
                </div>
              </div>

              {/* Shared Cart Sidebar */}
              <aside className="rounded-panel border border-surface-border bg-white p-4 shadow-card h-fit space-y-3">
                <h2 className="text-sm font-bold text-ink">Shared Cart</h2>
                {group.conflicts.length > 0 && (
                  <div className="rounded-xl border border-red-200 bg-red-50 p-2.5 text-[11px] text-red-700">
                    {group.conflicts.map((c, i) => (
                      <div key={i}>• {c}</div>
                    ))}
                  </div>
                )}
                {group.items.length === 0 ? (
                  <p className="text-xs text-ink-secondary">No items added yet.</p>
                ) : (
                  <div className="divide-y divide-surface-border text-xs">
                    {group.items.map((it) => (
                      <div key={it.id} className="flex items-start justify-between py-2">
                        <div>
                          <div className="font-semibold text-ink">
                            {it.name} ×{it.quantity}
                          </div>
                          <div className="text-[10px] text-ink-secondary">Added by {it.added_by}</div>
                        </div>
                        <span className="font-semibold">₹{it.line_total}</span>
                      </div>
                    ))}
                  </div>
                )}
                <div className="flex justify-between border-t border-surface-border pt-2 text-sm font-bold text-ink">
                  <span>Total</span>
                  <span>₹{group.total}</span>
                </div>
                {isHost && group.items.length > 0 && group.status === "OPEN" && (
                  <button
                    type="button"
                    onClick={handleCheckout}
                    disabled={checkingOut}
                    className="w-full rounded-xl bg-brand py-2.5 text-xs font-semibold text-white hover:bg-brand-hover disabled:opacity-50"
                  >
                    {checkingOut ? "Moving to cart…" : "Move to My Cart & Preview Order"}
                  </button>
                )}
              </aside>
            </div>
          </>
        )}
      </main>
    </div>
  );
}
