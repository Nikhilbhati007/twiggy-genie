"use client";

import { CuisineArtwork, IconClock, IconHeart, IconStar } from "@/components/ui/Icons";
import type { RestaurantSummary } from "@/lib/api";

interface RestaurantCardProps {
  restaurant: RestaurantSummary;
  isFavourite?: boolean;
  onToggleFavourite?: (restaurantId: string) => void;
  onSelect?: (restaurant: RestaurantSummary) => void;
  compact?: boolean;
}

export function RestaurantCard({
  restaurant,
  isFavourite = false,
  onToggleFavourite,
  onSelect,
  compact = false,
}: RestaurantCardProps) {
  const openStatus =
    typeof restaurant.is_open_now === "boolean" ? restaurant.is_open_now : restaurant.is_open;
  const priceBandStr = "₹".repeat(Math.max(1, Math.min(4, restaurant.price_band || 1)));

  return (
    <article className="group flex flex-col overflow-hidden rounded-card border border-surface-border bg-white shadow-card transition hover:-translate-y-0.5 hover:border-brand/30 hover:shadow-panel">
      <div className="relative p-3 pb-0">
        <CuisineArtwork cuisine={restaurant.cuisine} compact={compact} />
        <span
          className={`absolute top-5 left-5 rounded-full px-2 py-0.5 text-[10px] font-semibold shadow-sm ${
            openStatus ? "bg-white/95 text-brand" : "bg-white/95 text-red-700"
          }`}
        >
          {openStatus ? "Open" : "Closed"}
        </span>
        {onToggleFavourite && (
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              onToggleFavourite(restaurant.id);
            }}
            aria-label={isFavourite ? "Remove from favourites" : "Save to favourites"}
            className={`absolute top-5 right-5 flex h-7 w-7 items-center justify-center rounded-full bg-white/95 shadow-sm transition ${
              isFavourite ? "text-accent" : "text-ink-secondary hover:text-accent"
            }`}
          >
            <IconHeart className="h-3.5 w-3.5" filled={isFavourite} />
          </button>
        )}
      </div>

      <div className="flex flex-1 flex-col p-3.5">
        <div className="flex items-start justify-between gap-2">
          <h3 className="truncate text-sm font-bold text-ink">{restaurant.name}</h3>
          <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-brand-soft px-2 py-0.5 text-[11px] font-bold text-brand">
            <IconStar className="h-3 w-3 text-accent" />
            {restaurant.rating.toFixed(1)}
          </span>
        </div>

        <p className="mt-1 text-xs text-ink-secondary">
          {restaurant.cuisine} · {priceBandStr}
        </p>

        <div className="mt-2.5 flex items-center justify-between text-[11px] text-ink-secondary">
          <span className="inline-flex items-center gap-1">
            <IconClock className="h-3.5 w-3.5" />
            {restaurant.eta_minutes != null ? `${restaurant.eta_minutes} min` : restaurant.open_hours}
          </span>
          <span className="truncate">{restaurant.open_hours}</span>
        </div>

        {onSelect && (
          <button
            type="button"
            onClick={() => onSelect(restaurant)}
            className="mt-3 w-full rounded-xl bg-brand-soft py-2 text-xs font-semibold text-brand transition hover:bg-brand hover:text-white"
          >
            Explore Menu
          </button>
        )}
      </div>
    </article>
  );
}
