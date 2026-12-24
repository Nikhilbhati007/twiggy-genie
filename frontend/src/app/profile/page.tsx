"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { MainLayout } from "@/components/layout/MainLayout";
import { IconShield, IconX } from "@/components/ui/Icons";
import {
  API_BASE,
  CANONICAL_ALLERGENS,
  CITIES,
  DIETS,
  getProfile,
  getStoredToken,
  updateProfile,
  UserProfile,
} from "@/lib/api";
import {
  CITY_LOCALITIES,
  loadSavedAddresses,
  removeSavedAddress,
  SavedAddress,
  saveUserAddress,
} from "@/lib/storage";

export default function ProfilePage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [city, setCity] = useState("Bengaluru");
  const [address, setAddress] = useState("");
  const [diet, setDiet] = useState("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [budget, setBudget] = useState<string>("");
  const [savedAddresses, setSavedAddresses] = useState<SavedAddress[]>([]);
  const [addressLabel, setAddressLabel] = useState("Home");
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
        setSavedAddresses(loadSavedAddresses(prof.email));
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
      setSavedAddresses(
        saveUserAddress(updated.email, {
          label: addressLabel,
          city: updated.city,
          address: updated.address,
        })
      );
      setStatusMsg("Preferences saved and immediately enforced by policy rules.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save profile");
    } finally {
      setSaving(false);
    }
  }

  return (
    <MainLayout
      user={user}
      title="Profile & Preferences"
      subtitle="Strict diet, allergen, address, and budget rules enforced server-side"
      onUserUpdate={(updated) => {
        setUser(updated);
        setCity(updated.city);
        setAddress(updated.address);
        setSavedAddresses(loadSavedAddresses(updated.email));
      }}
    >
      <div className="mx-auto max-w-2xl space-y-6 px-4 py-6 lg:px-6">
        <div className="rounded-panel border border-surface-border bg-white p-6 shadow-card">
          <div className="flex items-start gap-3">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-brand-soft text-brand">
              <IconShield className="h-4.5 w-4.5" />
            </span>
            <div>
              <h2 className="text-base font-bold text-ink">Food & Delivery Preferences</h2>
              <p className="mt-0.5 text-xs text-ink-secondary">
                Changing your delivery address invalidates any pending order confirmation ID.
              </p>
            </div>
          </div>

          <form onSubmit={onSave} className="mt-6 space-y-5">
            {loading ? (
              <div className="py-8 text-center text-sm text-ink-secondary">Loading your profile…</div>
            ) : (
              <>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div>
                    <label htmlFor="prof-city" className="mb-1 block text-xs font-semibold text-ink">
                      City
                    </label>
                    <select
                      id="prof-city"
                      name="city"
                      value={city}
                      onChange={(e) => setCity(e.target.value)}
                      className="w-full rounded-xl border border-surface-border bg-canvas px-3 py-2 text-sm focus:border-brand focus:outline-none"
                    >
                      {CITIES.map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label htmlFor="prof-diet" className="mb-1 block text-xs font-semibold text-ink">
                      Diet
                    </label>
                    <select
                      id="prof-diet"
                      name="diet"
                      value={diet}
                      onChange={(e) => setDiet(e.target.value)}
                      className="w-full rounded-xl border border-surface-border bg-canvas px-3 py-2 text-sm capitalize focus:border-brand focus:outline-none"
                    >
                      {DIETS.map((d) => (
                        <option key={d} value={d}>
                          {d}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <label htmlFor="prof-address" className="text-xs font-semibold text-ink">
                      Delivery Address
                    </label>
                    <div className="flex items-center gap-1">
                      {["Home", "Work", "Other"].map((lbl) => (
                        <button
                          type="button"
                          key={lbl}
                          onClick={() => setAddressLabel(lbl)}
                          className={`rounded-full border px-2.5 py-0.5 text-[10px] font-semibold transition ${
                            addressLabel === lbl
                              ? "border-brand bg-brand-soft text-brand"
                              : "border-surface-border bg-white text-ink-secondary hover:border-brand/40"
                          }`}
                        >
                          {lbl}
                        </button>
                      ))}
                    </div>
                  </div>
                  <input
                    id="prof-address"
                    name="address"
                    type="text"
                    required
                    value={address}
                    onChange={(e) => setAddress(e.target.value)}
                    placeholder="Enter street, flat, or landmark"
                    className="w-full rounded-xl border border-surface-border bg-canvas px-3 py-2 text-sm focus:border-brand focus:outline-none"
                  />
                  {(CITY_LOCALITIES[city] || []).length > 0 && (
                    <div className="flex flex-wrap gap-1.5">
                      {(CITY_LOCALITIES[city] || []).map((loc) => (
                        <button
                          type="button"
                          key={loc}
                          onClick={() => setAddress(loc)}
                          className={`rounded-full border px-2.5 py-1 text-[11px] font-medium transition ${
                            address === loc
                              ? "border-brand bg-brand text-white"
                              : "border-surface-border bg-white text-ink-secondary hover:border-brand/40 hover:text-ink"
                          }`}
                        >
                          {loc}
                        </button>
                      ))}
                    </div>
                  )}
                  {savedAddresses.length > 0 && (
                    <div className="space-y-1.5 rounded-xl border border-surface-border bg-canvas/50 p-2.5">
                      <div className="text-[10px] font-bold uppercase tracking-wider text-ink-secondary">
                        Saved Addresses
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {savedAddresses.map((sa) => (
                          <div
                            key={sa.id}
                            className="inline-flex items-center gap-1 rounded-full border border-surface-border bg-white px-2.5 py-1 text-[11px]"
                          >
                            <button
                              type="button"
                              onClick={() => {
                                setCity(sa.city);
                                setAddress(sa.address);
                                setAddressLabel(sa.label);
                              }}
                              className="text-left text-ink hover:text-brand"
                            >
                              <span className="font-semibold text-brand">{sa.label}:</span>{" "}
                              {sa.city}, {sa.address.length > 26 ? `${sa.address.slice(0, 26)}…` : sa.address}
                            </button>
                            {user && (
                              <button
                                type="button"
                                aria-label={`Delete ${sa.label}`}
                                onClick={() => setSavedAddresses(removeSavedAddress(user.email, sa.id))}
                                className="text-ink-secondary hover:text-red-600"
                              >
                                <IconX className="h-3 w-3" />
                              </button>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                  <p className="text-[10px] text-ink-secondary">
                    Dataset supports 6 cities (Bengaluru, Chennai, Delhi, Hyderabad, Mumbai, Pune). Free-text street addresses are always supported.
                  </p>
                </div>

                <div>
                  <label htmlFor="prof-budget" className="mb-1 block text-xs font-semibold text-ink">
                    Default Budget (₹, optional)
                  </label>
                  <input
                    id="prof-budget"
                    name="budget"
                    type="number"
                    min={1}
                    value={budget}
                    onChange={(e) => setBudget(e.target.value)}
                    placeholder="No profile limit"
                    className="w-full rounded-xl border border-surface-border bg-canvas px-3 py-2 text-sm focus:border-brand focus:outline-none"
                  />
                </div>

                <div>
                  <span className="mb-2 block text-xs font-semibold text-ink">Blocked Allergens</span>
                  <div className="flex flex-wrap gap-2">
                    {CANONICAL_ALLERGENS.map((item) => {
                      const active = allergens.includes(item);
                      return (
                        <button
                          type="button"
                          key={item}
                          onClick={() => toggleAllergen(item)}
                          className={`rounded-full border px-3 py-1.5 text-xs font-medium transition ${
                            active
                              ? "border-red-400 bg-red-50 text-red-700"
                              : "border-surface-border bg-canvas text-ink-secondary hover:border-brand/40 hover:text-ink"
                          }`}
                        >
                          {active ? `✕ ${item}` : item}
                        </button>
                      );
                    })}
                  </div>
                </div>

                {statusMsg && (
                  <div className="rounded-xl border border-brand/25 bg-brand-soft/70 px-3 py-2 text-xs font-medium text-brand">
                    {statusMsg}
                  </div>
                )}
                {error && (
                  <div className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                    {error}
                  </div>
                )}

                <button
                  type="submit"
                  disabled={saving}
                  className="rounded-xl bg-brand px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-hover disabled:opacity-50"
                >
                  {saving ? "Saving…" : "Save Preferences"}
                </button>
              </>
            )}
          </form>
        </div>

        {/* Settings section */}
        <section
          id="settings"
          className="rounded-panel border border-surface-border bg-white p-6 shadow-card"
        >
          <h3 className="text-sm font-bold text-ink">Settings & Integration</h3>
          <div className="mt-3 space-y-2 text-xs text-ink-secondary">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-canvas px-3 py-2.5">
              <span>API Base URL</span>
              <code className="font-mono text-[11px] text-ink">{API_BASE}</code>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-canvas px-3 py-2.5">
              <span>MCP Server Endpoint</span>
              <code className="font-mono text-[11px] text-ink">{API_BASE}/mcp</code>
            </div>
          </div>
        </section>
      </div>
    </MainLayout>
  );
}
