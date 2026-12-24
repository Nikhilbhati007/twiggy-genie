"use client";

import { FoodImage } from "@/components/recommendations/FoodImage";
import { IconPlus } from "@/components/ui/Icons";
import type { DishSummary } from "@/lib/api";

interface DishRecommendationCardProps {
  dish: DishSummary;
  restaurantName?: string;
  cuisine?: string | null;
  isRestaurantClosed?: boolean;
  adding?: boolean;
  onAdd?: (dishId: string) => void;
}

export function DishRecommendationCard({
  dish,
  restaurantName,
  cuisine,
  isRestaurantClosed = false,
  adding = false,
  onAdd,
}: DishRecommendationCardProps) {
  const isBlocked = dish.allowed === false;
  const disableAdd = isBlocked || isRestaurantClosed || adding;
  const vegDotColor =
    dish.veg_type === "veg"
      ? "border-emerald-700 text-emerald-700"
      : dish.veg_type === "egg"
      ? "border-amber-600 text-amber-600"
      : "border-red-700 text-red-700";
  const vegLabel =
    dish.veg_type === "veg" ? "Veg" : dish.veg_type === "egg" ? "Egg" : "Non-veg";

  return (
    <article
      className={`flex gap-3 rounded-card border bg-white p-3 shadow-card transition ${
        isBlocked || isRestaurantClosed
          ? "border-surface-border bg-surface-subtle/50 opacity-85"
          : "border-surface-border hover:border-brand/35"
      }`}
    >
      <FoodImage cuisine={cuisine || dish.name} alt={dish.name} compact />

      <div className="min-w-0 flex-1">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="flex items-center gap-1.5">
              <span
                title={vegLabel}
                className={`inline-flex h-3.5 w-3.5 shrink-0 items-center justify-center rounded-[3px] border ${vegDotColor}`}
              >
                <span className="h-1.5 w-1.5 rounded-full bg-current" />
              </span>
              <h4 className="truncate text-sm font-semibold text-ink">{dish.name}</h4>
            </div>
            {restaurantName && (
              <p className="mt-0.5 truncate text-[11px] font-medium text-ink-secondary">
                {restaurantName}
              </p>
            )}
            <div className="mt-1 flex flex-wrap items-center gap-1.5">
              <span className="text-xs font-bold text-ink">₹{dish.price}</span>
              <span className="text-[11px] text-ink-secondary">· {dish.eta_minutes} min</span>
              {dish.spice_level > 0 && (
                <span className="rounded-full bg-accent-soft px-1.5 py-0.5 text-[10px] font-medium text-accent">
                  Spice {dish.spice_level}/5
                </span>
              )}
              {dish.jain_friendly && (
                <span className="rounded-full bg-brand-soft px-1.5 py-0.5 text-[10px] font-semibold text-brand">
                  Jain-friendly
                </span>
              )}
              {dish.exceeds_budget && (
                <span className="rounded-full bg-accent px-1.5 py-0.5 text-[10px] font-semibold text-white">
                  Above budget
                </span>
              )}
              {isRestaurantClosed && (
                <span className="rounded-full bg-red-50 px-1.5 py-0.5 text-[10px] font-semibold text-red-700">
                  Closed now
                </span>
              )}
              {dish.allergens && dish.allergens.length > 0 && (
                <span className="rounded-full bg-surface-subtle px-1.5 py-0.5 text-[10px] text-ink-secondary">
                  Allergens: {dish.allergens.join(", ")}
                </span>
              )}
              {dish.match_reason && !isBlocked && !isRestaurantClosed && (
                <span className="rounded-full bg-brand-soft/65 px-1.5 py-0.5 text-[10px] font-medium text-brand">
                  {dish.match_reason}
                </span>
              )}
            </div>
          </div>

          {onAdd && !isBlocked && (
            <button
              type="button"
              onClick={() => onAdd(dish.id)}
              disabled={disableAdd}
              title={
                isRestaurantClosed
                  ? "Restaurant is currently closed"
                  : dish.exceeds_budget
                  ? "Above your stated budget — click only if you want to raise your spend"
                  : "Add to cart"
              }
              className={`inline-flex shrink-0 items-center gap-1 rounded-xl px-2.5 py-1.5 text-xs font-semibold transition disabled:opacity-45 ${
                isRestaurantClosed
                  ? "bg-surface-subtle text-ink-secondary"
                  : dish.exceeds_budget
                  ? "border border-accent bg-accent-soft text-accent hover:bg-accent hover:text-white"
                  : "bg-brand text-white hover:bg-brand-hover"
              }`}
            >
              <IconPlus className="h-3 w-3" />
              {adding ? "Adding…" : isRestaurantClosed ? "Closed" : "Add"}
            </button>
          )}
        </div>

        {isBlocked && dish.blocked_reason && (
          <p className="mt-1.5 rounded-lg bg-red-50 px-2 py-1 text-[10px] font-medium text-red-700">
            Blocked by policy: {dish.blocked_reason}
          </p>
        )}
      </div>
    </article>
  );
}
