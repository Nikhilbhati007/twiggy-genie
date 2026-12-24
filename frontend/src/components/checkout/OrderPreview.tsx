"use client";

import { IconClock, IconMapPin, IconShield } from "@/components/ui/Icons";
import type { PreviewOrder } from "@/lib/api";

interface OrderPreviewProps {
  preview: PreviewOrder;
  acksChecked: Record<string, boolean>;
  onToggleAck: (ackKey: string, checked: boolean) => void;
  onConfirm: () => void;
  onCancel?: () => void;
  onChangeAddress?: () => void;
  submitting?: boolean;
}

export function OrderPreview({
  preview,
  acksChecked,
  onToggleAck,
  onConfirm,
  onCancel,
  onChangeAddress,
  submitting = false,
}: OrderPreviewProps) {
  const reqAcks = preview.required_acknowledgements || [];
  const expiryTime = new Date(preview.expires_at).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  });

  return (
    <section className="animate-fade-up rounded-panel border-2 border-brand bg-white p-4 shadow-panel">
      <div className="flex items-start justify-between gap-2">
        <div>
          <div className="inline-flex items-center gap-1 text-[10px] font-bold uppercase tracking-wider text-brand">
            <IconShield className="h-3.5 w-3.5" />
            Order Confirmation
          </div>
          <h3 className="mt-0.5 text-sm font-bold text-ink">{preview.restaurant_name}</h3>
        </div>
        <span className="rounded-full bg-brand-soft px-2 py-0.5 text-[10px] font-semibold text-brand">
          Valid until {expiryTime}
        </span>
      </div>

      {/* Itemized pricing */}
      <div className="mt-3 divide-y divide-surface-border rounded-xl border border-surface-border bg-canvas/50">
        {preview.items.map((item) => (
          <div key={item.dish_id} className="flex items-center justify-between px-3 py-2 text-xs">
            <span className="text-ink">
              {item.name} <span className="text-ink-secondary">×{item.quantity}</span>
            </span>
            <span className="font-semibold text-ink">₹{item.line_total}</span>
          </div>
        ))}
        <div className="flex items-center justify-between px-3 py-2.5 text-sm font-bold text-ink">
          <span>Final Payable</span>
          <span>₹{preview.total}</span>
        </div>
      </div>

      <div className="mt-3 space-y-1 text-[11px] text-ink-secondary">
        <div className="flex items-start justify-between gap-2">
          <div className="flex items-start gap-1.5 min-w-0">
            <IconMapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-brand" />
            <span className="break-words">{preview.address}</span>
          </div>
          {onChangeAddress && (
            <button
              type="button"
              onClick={onChangeAddress}
              disabled={submitting}
              className="shrink-0 text-[11px] font-semibold text-brand hover:underline"
            >
              Change
            </button>
          )}
        </div>
        <div className="flex items-center gap-1.5">
          <IconClock className="h-3.5 w-3.5 shrink-0 text-brand" />
          <span>Estimated arrival in {preview.eta_minutes} minutes</span>
        </div>
      </div>

      {preview.warnings && preview.warnings.length > 0 && (
        <div className="mt-3 rounded-xl border border-accent/30 bg-accent-soft px-3 py-2 text-[11px] text-ink">
          {preview.warnings.map((w, idx) => (
            <div key={idx}>• {w}</div>
          ))}
        </div>
      )}

      {reqAcks.length > 0 && (
        <div className="mt-3 space-y-2 rounded-xl border border-accent/40 bg-accent-soft/70 p-3 text-xs text-ink">
          {reqAcks.map((ack) => (
            <label key={ack} className="flex cursor-pointer items-start gap-2">
              <input
                type="checkbox"
                checked={Boolean(acksChecked[ack])}
                onChange={(e) => onToggleAck(ack, e.target.checked)}
                className="mt-0.5 accent-brand"
              />
              <span>
                {ack === "over_2000"
                  ? "Second confirmation: I explicitly approve placing an order above ₹2,000."
                  : "I acknowledge this order exceeds my saved profile budget."}
              </span>
            </label>
          ))}
        </div>
      )}

      <div className="mt-4 flex flex-col gap-2">
        <button
          type="button"
          onClick={onConfirm}
          disabled={submitting}
          className="w-full rounded-xl bg-brand py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-hover disabled:opacity-50"
        >
          {submitting ? "Placing Order…" : "Confirm & Place Order"}
        </button>
        <p className="text-center text-[10px] text-ink-secondary">
          Simulated checkout — no real payment or delivery is triggered.
        </p>
        {onCancel && (
          <button
            type="button"
            onClick={onCancel}
            disabled={submitting}
            className="w-full rounded-xl border border-surface-border py-1.5 text-xs font-medium text-ink-secondary transition hover:bg-surface-subtle"
          >
            Back to Cart
          </button>
        )}
      </div>
    </section>
  );
}
