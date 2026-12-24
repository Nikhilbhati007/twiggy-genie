"use client";

import { useEffect, useState } from "react";
import { IconCheck, IconMapPin, IconPlus, IconX } from "@/components/ui/Icons";
import { CITIES, updateProfile, UserProfile } from "@/lib/api";
import {
  CITY_LOCALITIES,
  loadSavedAddresses,
  removeSavedAddress,
  SavedAddress,
  saveUserAddress,
} from "@/lib/storage";

interface AddressPickerModalProps {
  open: boolean;
  user: UserProfile;
  onClose: () => void;
  onUpdated: (updated: UserProfile) => void;
}

const ADDRESS_LABELS = ["Home", "Work", "Other"];

export function AddressPickerModal({
  open,
  user,
  onClose,
  onUpdated,
}: AddressPickerModalProps) {
  const [saved, setSaved] = useState<SavedAddress[]>([]);
  const [showForm, setShowForm] = useState(false);
  const [label, setLabel] = useState("Home");
  const [customLabel, setCustomLabel] = useState("");
  const [city, setCity] = useState(user.city);
  const [address, setAddress] = useState(user.address);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    const loaded = loadSavedAddresses(user.email);
    setSaved(loaded);
    setCity(user.city);
    setAddress("");
    setError(null);
    setShowForm(loaded.length === 0);
  }, [open, user.email, user.city]);

  if (!open) return null;

  const localities = CITY_LOCALITIES[city] || [];
  const effectiveLabel = label === "Other" && customLabel.trim() ? customLabel.trim() : label;

  async function applyAddress(targetCity: string, targetAddress: string, persistLabel?: string) {
    const trimmed = targetAddress.trim();
    if (!trimmed) {
      setError("Please enter a delivery address.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const updated = await updateProfile({ city: targetCity, address: trimmed });
      if (persistLabel) {
        const nextSaved = saveUserAddress(user.email, {
          label: persistLabel,
          city: updated.city,
          address: updated.address,
        });
        setSaved(nextSaved);
      }
      onUpdated(updated);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update delivery address");
    } finally {
      setBusy(false);
    }
  }

  function handleDelete(id: string) {
    setSaved(removeSavedAddress(user.email, id));
  }

  return (
    <div
      className="fixed inset-0 z-[60] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="address-modal-title"
    >
      <div
        className="fixed inset-0 bg-ink/35 backdrop-blur-[1px]"
        onClick={() => !busy && onClose()}
      />
      <div className="relative z-10 max-h-[88vh] w-full max-w-lg overflow-y-auto rounded-panel border border-surface-border bg-white p-5 shadow-float">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-brand-soft text-brand">
              <IconMapPin className="h-4.5 w-4.5" />
            </span>
            <div>
              <h2 id="address-modal-title" className="text-sm font-bold text-ink">
                Delivery City & Address
              </h2>
              <p className="text-[11px] text-ink-secondary">
                Saved locally per account · updates your active profile server-side
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={busy}
            aria-label="Close address picker"
            className="rounded-lg p-1 text-ink-secondary hover:bg-surface-subtle"
          >
            <IconX className="h-4 w-4" />
          </button>
        </div>

        {/* Active address summary */}
        <div className="mt-4 rounded-xl border border-brand/20 bg-brand-soft/45 px-3 py-2.5">
          <div className="text-[10px] font-bold uppercase tracking-wider text-brand">
            Current Delivery Location
          </div>
          <div className="mt-0.5 text-xs font-semibold text-ink">
            {user.city} — {user.address || "No address set"}
          </div>
        </div>

        {/* Saved addresses list */}
        {saved.length > 0 && (
          <div className="mt-4 space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-ink">Saved Addresses</span>
              <button
                type="button"
                onClick={() => setShowForm((v) => !v)}
                className="inline-flex items-center gap-1 text-[11px] font-semibold text-brand hover:underline"
              >
                <IconPlus className="h-3 w-3" />
                {showForm ? "Hide form" : "Add new"}
              </button>
            </div>
            <div className="space-y-1.5">
              {saved.map((item) => {
                const isActive =
                  item.city === user.city &&
                  item.address.toLowerCase() === user.address.toLowerCase();
                return (
                  <div
                    key={item.id}
                    className={`flex items-center justify-between gap-2 rounded-xl border px-3 py-2.5 transition ${
                      isActive
                        ? "border-brand bg-brand-soft/35"
                        : "border-surface-border bg-canvas/50 hover:border-brand/40"
                    }`}
                  >
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => applyAddress(item.city, item.address)}
                      className="min-w-0 flex-1 text-left"
                    >
                      <div className="flex items-center gap-1.5">
                        <span className="rounded-md bg-white px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wide text-brand border border-surface-border">
                          {item.label}
                        </span>
                        <span className="text-[11px] font-semibold text-ink">{item.city}</span>
                        {isActive && (
                          <span className="inline-flex items-center gap-0.5 text-[10px] font-semibold text-brand">
                            <IconCheck className="h-3 w-3" /> Active
                          </span>
                        )}
                      </div>
                      <p className="mt-1 truncate text-xs text-ink-secondary">{item.address}</p>
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDelete(item.id)}
                      disabled={busy}
                      aria-label={`Remove ${item.label} address`}
                      className="rounded-lg p-1 text-ink-secondary hover:bg-red-50 hover:text-red-600"
                    >
                      <IconX className="h-3.5 w-3.5" />
                    </button>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* Add / switch city + custom address form */}
        {showForm && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              applyAddress(city, address, effectiveLabel);
            }}
            className="mt-4 space-y-3.5 rounded-xl border border-surface-border bg-canvas/60 p-3.5"
          >
            <div>
              <label htmlFor="modal-city" className="mb-1 block text-xs font-semibold text-ink">
                City
              </label>
              <select
                id="modal-city"
                value={city}
                onChange={(e) => setCity(e.target.value)}
                className="w-full rounded-xl border border-surface-border bg-white px-3 py-2 text-sm focus:border-brand focus:outline-none"
              >
                {CITIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
              <p className="mt-1 text-[10px] text-ink-secondary">
                6 supported cities with 20 restaurants each in the current dataset.
              </p>
            </div>

            {localities.length > 0 && (
              <div>
                <span className="mb-1.5 block text-[11px] font-semibold text-ink">
                  Popular areas in {city}
                </span>
                <div className="flex flex-wrap gap-1.5">
                  {localities.map((loc) => (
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
              </div>
            )}

            <div>
              <label htmlFor="modal-address" className="mb-1 block text-xs font-semibold text-ink">
                Street / Flat / Full Delivery Address
              </label>
              <input
                id="modal-address"
                type="text"
                required
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                placeholder="e.g., Flat 4B, Palm Residency, Indiranagar"
                className="w-full rounded-xl border border-surface-border bg-white px-3 py-2 text-sm focus:border-brand focus:outline-none"
              />
            </div>

            <div>
              <span className="mb-1.5 block text-[11px] font-semibold text-ink">Save as</span>
              <div className="flex flex-wrap items-center gap-1.5">
                {ADDRESS_LABELS.map((l) => (
                  <button
                    type="button"
                    key={l}
                    onClick={() => setLabel(l)}
                    className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
                      label === l
                        ? "border-brand bg-brand-soft text-brand"
                        : "border-surface-border bg-white text-ink-secondary hover:border-brand/40"
                    }`}
                  >
                    {l}
                  </button>
                ))}
                {label === "Other" && (
                  <input
                    type="text"
                    value={customLabel}
                    onChange={(e) => setCustomLabel(e.target.value)}
                    placeholder="Custom label (e.g. Hostel)"
                    className="min-w-[140px] flex-1 rounded-xl border border-surface-border bg-white px-2.5 py-1 text-xs focus:border-brand focus:outline-none"
                  />
                )}
              </div>
            </div>

            <button
              type="submit"
              disabled={busy}
              className="w-full rounded-xl bg-brand py-2 text-xs font-semibold text-white transition hover:bg-brand-hover disabled:opacity-50"
            >
              {busy ? "Saving…" : "Save & Deliver Here"}
            </button>
          </form>
        )}

        <p className="mt-3 text-[10px] text-ink-secondary">
          Note: Changing your delivery address or city automatically invalidates any pending order confirmation ID.
        </p>

        {error && (
          <div className="mt-3 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {error}
          </div>
        )}
      </div>
    </div>
  );
}
