"use client";

import { FoodImage } from "@/components/recommendations/FoodImage";
import { IconClock, IconHeart, IconStar } from "@/components/ui/Icons";
import type { RestaurantSummary } from "@/lib/api";

interface RestaurantRecommendationCardProps {
  restaurant: RestaurantSummary;
  isFavourite?: boolean;
  onToggleFavourite?: (restaurantId: string) => void;
  onExplore?: (restaurant: RestaurantSummary) => void;
}

export function RestaurantRecommendationCard({
  restaurant,
  isFavourite = false,
  onToggleFavourite,
  onExplore,
}: RestaurantRecommendationCardProps) {
  const openNow = restaurant.is_open_now ?? restaurant.is_open;
  const priceLabel = "₹".repeat(Math.max(1, Math.min(4, restaurant.price_band || 2)));

  return (
    <article className="group flex flex-col overflow-hidden rounded-card border border-surface-border bg-white p-3 shadow-card transition hover:-translate-y-0.5 hover:border-brand/35 hover:shadow-panel">
      <div className="relative">
        <FoodImage cuisine={restaurant.cuisine} alt={restaurant.name} />
        <div className="absolute top-2 left-2 flex flex-wrap gap-1">
          <span
            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold shadow-sm ${
              openNow ? "bg-white/95 text-brand" : "bg-red-50/95 text-red-700"
            }`}
          >
            {openNow ? "Open" : "Closed"}
          </span>
          {restaurant.exceeds_budget && (
            <span className="rounded-full bg-accent px-2 py-0.5 text-[10px] font-semibold text-white shadow-sm">
              Above budget
            </span>
          )}
        </div>
        {onToggleFavourite && (
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              onToggleFavourite(restaurant.id);
            }}
            aria-label={isFavourite ? "Remove from favourites" : "Save to favourites"}
            className={`absolute top-2 right-2 flex h-7 w-7 items-center justify-center rounded-full bg-white/95 shadow-sm transition hover:scale-105 ${
              isFavourite ? "text-accent" : "text-ink-secondary hover:text-accent"
            }`}
          >
            <IconHeart className="h-3.5 w-3.5" filled={isFavourite} />
          </button>
        )}
      </div>

      <div className="mt-2.5 flex flex-1 flex-col">
        <div className="flex items-start justify-between gap-2">
          <h3 className="truncate text-sm font-bold text-ink">{restaurant.name}</h3>
          <span className="inline-flex shrink-0 items-center gap-0.5 rounded-full bg-brand-soft px-1.5 py-0.5 text-[11px] font-bold text-brand">
            <IconStar className="h-3 w-3 text-accent" />
            {restaurant.rating.toFixed(1)}
          </span>
        </div>

        <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-ink-secondary">
          <span>{restaurant.cuisine}</span>
          <span>·</span>
          <span className="font-semibold text-ink/80">{priceLabel}</span>
          {restaurant.eta_minutes != null && (
            <>
              <span>·</span>
              <span className="inline-flex items-center gap-0.5">
                <IconClock className="h-3 w-3" />
                {restaurant.eta_minutes} min
              </span>
            </>
          )}
        </div>

        <div className="mt-2 flex items-center justify-between border-t border-surface-border/70 pt-2">
          <span className="text-[10px] text-ink-secondary">
            {openNow ? `Open ${restaurant.open_hours} IST` : `Opens ${restaurant.open_hours} IST`}
          </span>
          {onExplore && (
            <button
              type="button"
              onClick={() => onExplore(restaurant)}
              className="text-[11px] font-semibold text-brand hover:underline"
            >
              View Menu →
            </button>
          )}
        </div>
      </div>
    </article>
  );
}
