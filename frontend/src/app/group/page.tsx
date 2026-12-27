"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { MainLayout } from "@/components/layout/MainLayout";
import { IconUsers } from "@/components/ui/Icons";
import {
  createGroupOrder,
  getProfile,
  getRestaurants,
  getStoredToken,
  RestaurantSummary,
  UserProfile,
} from "@/lib/api";

export default function GroupStartPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [restaurants, setRestaurants] = useState<RestaurantSummary[]>([]);
  const [hostName, setHostName] = useState("Host");
  const [selectedRestId, setSelectedRestId] = useState("");
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!getStoredToken()) {
      router.push("/auth");
      return;
    }
    getProfile()
      .then(async (prof) => {
        setUser(prof);
        setHostName(prof.email.split("@")[0] || "Host");
        const res = await getRestaurants();
        const list = res.restaurants.length > 0 ? res.restaurants : res.alternatives || [];
        setRestaurants(list);
        if (list[0]) setSelectedRestId(list[0].id);
      })
      .catch(() => router.push("/auth"))
      .finally(() => setLoading(false));
  }, [router]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedRestId) return;
    setCreating(true);
    setError(null);
    try {
      const grp = await createGroupOrder(selectedRestId, hostName.trim() || "Host");
      router.push(`/group/${encodeURIComponent(grp.code)}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create group order");
    } finally {
      setCreating(false);
    }
  }

  return (
    <MainLayout
      user={user}
      title="Group Order"
      subtitle="Share one link — Twiggy Genie enforces every member's strictest diet & allergen rules"
      onUserUpdate={(updated) => setUser(updated)}
    >
      <div className="mx-auto max-w-xl px-4 py-8 lg:px-6">
        <div className="rounded-panel border border-surface-border bg-white p-6 shadow-card">
          <div className="flex items-start gap-3">
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brand-soft text-brand">
              <IconUsers className="h-5 w-5" />
            </span>
            <div>
              <h2 className="text-base font-bold text-ink">Start a Shared Group Cart</h2>
              <p className="mt-1 text-xs text-ink-secondary">
                Friends join via the share link with their diet &amp; allergies (no signup required).
                The shared cart automatically enforces the strictest diet and union of all allergens.
              </p>
            </div>
          </div>

          {loading ? (
            <div className="py-8 text-center text-sm text-ink-secondary">Loading restaurants…</div>
          ) : (
            <form onSubmit={handleCreate} className="mt-5 space-y-4">
              <div>
                <label htmlFor="grp-host" className="mb-1 block text-xs font-semibold text-ink">
                  Your Name
                </label>
                <input
                  id="grp-host"
                  type="text"
                  required
                  value={hostName}
                  onChange={(e) => setHostName(e.target.value)}
                  className="w-full rounded-xl border border-surface-border bg-canvas px-3 py-2 text-sm focus:border-brand focus:outline-none"
                />
              </div>

              <div>
                <label htmlFor="grp-rest" className="mb-1 block text-xs font-semibold text-ink">
                  Restaurant ({user?.city})
                </label>
                <select
                  id="grp-rest"
                  value={selectedRestId}
                  onChange={(e) => setSelectedRestId(e.target.value)}
                  className="w-full rounded-xl border border-surface-border bg-canvas px-3 py-2 text-sm focus:border-brand focus:outline-none"
                >
                  {restaurants.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.name} · {r.cuisine} ({r.rating.toFixed(1)}★)
                    </option>
                  ))}
                </select>
              </div>

              {error && (
                <div className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                  {error}
                </div>
              )}

              <button
                type="submit"
                disabled={creating || !selectedRestId}
                className="w-full rounded-xl bg-brand py-2.5 text-sm font-semibold text-white transition hover:bg-brand-hover disabled:opacity-50"
              >
                {creating ? "Creating link…" : "Create Shareable Group Cart"}
              </button>
            </form>
          )}
        </div>
      </div>
    </MainLayout>
  );
}
