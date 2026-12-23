"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Navbar } from "@/components/Navbar";
import {
  CANONICAL_ALLERGENS,
  CITIES,
  DIETS,
  getProfile,
  getStoredToken,
  updateProfile,
  UserProfile,
} from "@/lib/api";

export default function ProfilePage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [city, setCity] = useState("Bengaluru");
  const [address, setAddress] = useState("");
  const [diet, setDiet] = useState("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [budget, setBudget] = useState<string>("");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!getStoredToken()) {
      router.push("/auth");
      return;
    }
    getProfile()
      .then((prof) => {
        setUser(prof);
        setCity(prof.city);
        setAddress(prof.address);
        setDiet(prof.diet);
        setAllergens(prof.allergens);
        setBudget(prof.budget ? String(prof.budget) : "");
      })
      .catch(() => router.push("/auth"))
      .finally(() => setLoading(false));
  }, [router]);

  function toggleAllergen(item: string) {
    setAllergens((prev) =>
      prev.includes(item) ? prev.filter((a) => a !== item) : [...prev, item]
    );
  }

  async function onSave(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setStatusMsg(null);
    setError(null);
    try {
      const updated = await updateProfile({
        city,
        address,
        diet,
        allergens,
        budget: budget ? Number(budget) : null,
      });
      setUser(updated);
      setStatusMsg("Profile saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save profile");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="min-h-screen">
      <Navbar user={user} />
      <main className="mx-auto max-w-2xl px-4 py-8">
        <div className="rounded-2xl border border-zinc-200 bg-white p-6 shadow-sm">
          <h1 className="text-lg font-bold text-zinc-900">Your Food & Delivery Profile</h1>
          <p className="mt-1 text-xs text-zinc-500">
            Policy rules enforce your diet, allergens, city, and budget on every cart and order action.
          </p>

          <form onSubmit={onSave} className="mt-6 space-y-4">
            {loading ? (
              <div className="py-8 text-center text-sm text-zinc-500">Loading your profile…</div>
            ) : (
              <>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="prof-city" className="mb-1 block text-xs font-medium text-zinc-700">City</label>
                <select
                  id="prof-city"
                  name="city"
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  className="w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm"
                >
                  {CITIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="prof-diet" className="mb-1 block text-xs font-medium text-zinc-700">Diet</label>
                <select
                  id="prof-diet"
                  name="diet"
                  value={diet}
                  onChange={(e) => setDiet(e.target.value)}
                  className="w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm"
                >
                  {DIETS.map((d) => (
                    <option key={d} value={d}>
                      {d}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div>
              <label htmlFor="prof-address" className="mb-1 block text-xs font-medium text-zinc-700">Delivery Address</label>
              <input
                id="prof-address"
                name="address"
                type="text"
                required
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                className="w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm"
              />
            </div>

            <div>
              <label htmlFor="prof-budget" className="mb-1 block text-xs font-medium text-zinc-700">
                Default Budget (₹, leave blank for no profile limit)
              </label>
              <input
                id="prof-budget"
                name="budget"
                type="number"
                min={1}
                value={budget}
                onChange={(e) => setBudget(e.target.value)}
                className="w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm"
              />
            </div>

            <div>
              <span className="mb-2 block text-xs font-medium text-zinc-700">Blocked Allergens</span>
              <div className="flex flex-wrap gap-2">
                {CANONICAL_ALLERGENS.map((item) => {
                  const active = allergens.includes(item);
                  return (
                    <button
                      type="button"
                      key={item}
                      onClick={() => toggleAllergen(item)}
                      className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
                        active
                          ? "border-red-500 bg-red-50 text-red-700"
                          : "border-zinc-300 bg-white text-zinc-700 hover:bg-zinc-50"
                      }`}
                    >
                      {active ? `✕ ${item}` : item}
                    </button>
                  );
                })}
              </div>
            </div>

            {statusMsg && (
              <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-700">
                {statusMsg}
              </div>
            )}
            {error && (
              <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={saving}
              className="rounded-lg bg-orange-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-orange-700 disabled:opacity-50"
            >
              {saving ? "Saving..." : "Save Profile"}
            </button>
              </>
            )}
          </form>
        </div>
      </main>
    </div>
  );
}
