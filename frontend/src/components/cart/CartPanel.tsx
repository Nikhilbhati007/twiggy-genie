"use client";

import { CartItemRow } from "@/components/cart/CartItemRow";
import { OrderPreview } from "@/components/checkout/OrderPreview";
import { IconCart, IconClock, IconRefresh, IconSpark } from "@/components/ui/Icons";
import type { CartView, PreviewOrder, UsualRestaurant } from "@/lib/api";

interface CartPanelProps {
  cart: CartView | null;
  usuals?: UsualRestaurant[];
  loading?: boolean;
  syncing?: boolean;
  pendingPreview: PreviewOrder | null;
  acksChecked: Record<string, boolean>;
  placingOrder?: boolean;
  onSync: () => void;
  onChangeQty: (dishId: string, qty: number) => void;
  onPreview: () => void;
  onCancelPreview: () => void;
  onToggleAck: (ackKey: string, checked: boolean) => void;
  onConfirmOrder: () => void;
  onAddUsual?: (restaurantId: string) => void;
  onChangeAddress?: () => void;
}

export function CartPanel({
  cart,
  usuals = [],
  loading = false,
  syncing = false,
  pendingPreview,
  acksChecked,
  placingOrder = false,
  onSync,
  onChangeQty,
  onPreview,
  onCancelPreview,
  onToggleAck,
  onConfirmOrder,
  onAddUsual,
  onChangeAddress,
}: CartPanelProps) {
  const itemCount = (cart?.items || []).reduce((sum, i) => sum + i.quantity, 0);

  return (
    <div className="flex h-full flex-col bg-white">
      {/* Header */}
      <div className="flex h-14 shrink-0 items-center justify-between border-b border-surface-border px-4">
        <div className="flex items-center gap-2">
          <IconCart className="h-4 w-4 text-brand" />
          <h2 className="text-sm font-bold text-ink">Live Cart</h2>
          {itemCount > 0 && (
            <span className="rounded-full bg-brand-soft px-2 py-0.5 text-[10px] font-bold text-brand">
              {itemCount}
            </span>
          )}
        </div>
        <button
          type="button"
          onClick={onSync}
          disabled={syncing}
          className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-medium text-ink-secondary transition hover:bg-surface-subtle hover:text-ink disabled:opacity-50"
        >
          <IconRefresh className={`h-3 w-3 ${syncing ? "animate-spin" : ""}`} />
          <span>{syncing ? "Syncing" : "Sync"}</span>
        </button>
      </div>

      {/* Body */}
      <div className="flex-1 space-y-4 overflow-y-auto p-4">
        {pendingPreview ? (
          <OrderPreview
            preview={pendingPreview}
            acksChecked={acksChecked}
            onToggleAck={onToggleAck}
            onConfirm={onConfirmOrder}
            onCancel={onCancelPreview}
            onChangeAddress={onChangeAddress}
            submitting={placingOrder}
          />
        ) : (
          <>
            {loading ? (
              <div className="py-12 text-center text-xs text-ink-secondary">
                Syncing cart from backend…
              </div>
            ) : !cart || cart.items.length === 0 ? (
              <div className="rounded-card border border-dashed border-surface-border bg-canvas/60 px-4 py-10 text-center">
                <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-full bg-brand-soft text-brand">
                  <IconCart className="h-5 w-5" />
                </div>
                <p className="mt-3 text-sm font-semibold text-ink">Your cart is empty</p>
                <p className="mt-1 text-xs text-ink-secondary">
                  Ask Genie or browse restaurants to add safe, policy-checked dishes.
                </p>
              </div>
            ) : (
              <div>
                <div className="flex items-center justify-between rounded-xl bg-brand-soft/60 px-3 py-2">
                  <div className="min-w-0">
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-brand">
                      Restaurant
                    </div>
                    <div className="truncate text-xs font-bold text-ink">
                      {cart.restaurant_name}
                    </div>
                  </div>
                  {cart.eta_minutes != null && (
                    <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-white px-2 py-0.5 text-[11px] font-semibold text-brand shadow-sm">
                      <IconClock className="h-3 w-3" />
                      {cart.eta_minutes}m
                    </span>
                  )}
                </div>

                <div className="mt-2 divide-y divide-surface-border">
                  {cart.items.map((item) => (
                    <CartItemRow
                      key={item.dish_id}
                      item={item}
                      disabled={syncing}
                      onChangeQty={onChangeQty}
                    />
                  ))}
                </div>

                {cart.warnings.length > 0 && (
                  <div className="mt-3 space-y-1 rounded-xl border border-accent/40 bg-accent-soft px-3 py-2 text-[11px] text-ink">
                    {cart.warnings.map((w, idx) => (
                      <div key={idx}>• {w}</div>
                    ))}
                  </div>
                )}

                <div className="mt-3 space-y-1.5 rounded-xl border border-surface-border bg-canvas/50 p-3 text-xs">
                  <div className="flex justify-between text-ink-secondary">
                    <span>Subtotal</span>
                    <span className="font-medium text-ink">₹{cart.total}</span>
                  </div>
                  <div className="flex justify-between text-ink-secondary">
                    <span>Est. delivery</span>
                    <span>{cart.eta_minutes != null ? `${cart.eta_minutes} min` : "—"}</span>
                  </div>
                  <div className="flex justify-between border-t border-surface-border pt-2 text-sm font-bold text-ink">
                    <span>Final total</span>
                    <span>₹{cart.total}</span>
                  </div>
                </div>
              </div>
            )}

            {/* Usual Order (real backend G2 history) */}
            {usuals.length > 0 && onAddUsual && (
              <div className="rounded-card border border-surface-border bg-canvas/60 p-3.5">
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-1 text-[11px] font-bold uppercase tracking-wider text-brand">
                    <IconSpark className="h-3 w-3 text-accent" />
                    Your Usual
                  </span>
                  <span className="text-[10px] text-ink-secondary">Policy re-checked</span>
                </div>
                <div className="mt-1.5 text-xs font-semibold text-ink">
                  {usuals[0].restaurant_name}
                </div>
                <div className="mt-0.5 text-[11px] text-ink-secondary">
                  {usuals[0].safe_items.map((i) => `${i.name} ×${i.quantity}`).join(", ") ||
                    "No safe usual items right now"}
                </div>
                <button
                  type="button"
                  onClick={() => onAddUsual(usuals[0].restaurant_id)}
                  disabled={syncing || usuals[0].safe_items.length === 0}
                  className="mt-2.5 w-full rounded-xl border border-brand/25 bg-white py-1.5 text-xs font-semibold text-brand transition hover:bg-brand hover:text-white disabled:opacity-40"
                >
                  Reorder usual
                </button>
              </div>
            )}
          </>
        )}
      </div>

      {/* Footer CTA */}
      {!pendingPreview && cart && cart.items.length > 0 && (
        <div className="shrink-0 border-t border-surface-border bg-white p-4">
          <button
            type="button"
            onClick={onPreview}
            disabled={syncing}
            className="w-full rounded-xl bg-brand py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-hover disabled:opacity-50"
          >
            {syncing ? "Preparing preview…" : `Preview Order · ₹${cart.total}`}
          </button>
        </div>
      )}
    </div>
  );
}
