"use client";

import { CuisineArtwork, IconMinus, IconPlus } from "@/components/ui/Icons";
import type { CartItem } from "@/lib/api";

interface CartItemRowProps {
  item: CartItem;
  restaurantCuisine?: string | null;
  disabled?: boolean;
  onChangeQty: (dishId: string, newQty: number) => void;
}

export function CartItemRow({
  item,
  restaurantCuisine,
  disabled = false,
  onChangeQty,
}: CartItemRowProps) {
  return (
    <div className="flex items-center gap-3 py-3">
      <CuisineArtwork cuisine={restaurantCuisine || item.name} compact />
      <div className="min-w-0 flex-1">
        <div className="truncate text-xs font-semibold text-ink">{item.name}</div>
        <div className="mt-0.5 text-[11px] text-ink-secondary">
          ₹{item.unit_price} each · ₹{item.line_total}
        </div>
      </div>
      <div className="flex items-center gap-1 rounded-xl border border-surface-border bg-canvas p-0.5">
        <button
          type="button"
          onClick={() => onChangeQty(item.dish_id, item.quantity - 1)}
          disabled={disabled}
          aria-label={`Decrease ${item.name} quantity`}
          className="flex h-6 w-6 items-center justify-center rounded-lg text-ink transition hover:bg-white disabled:opacity-40"
        >
          <IconMinus className="h-3 w-3" />
        </button>
        <span className="w-5 text-center text-xs font-bold text-ink">{item.quantity}</span>
        <button
          type="button"
          onClick={() => onChangeQty(item.dish_id, item.quantity + 1)}
          disabled={disabled}
          aria-label={`Increase ${item.name} quantity`}
          className="flex h-6 w-6 items-center justify-center rounded-lg text-ink transition hover:bg-white disabled:opacity-40"
        >
          <IconPlus className="h-3 w-3" />
        </button>
      </div>
    </div>
  );
}
