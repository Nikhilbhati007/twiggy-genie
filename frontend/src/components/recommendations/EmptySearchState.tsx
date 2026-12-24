"use client";

import { RestaurantRecommendationList } from "@/components/recommendations/RestaurantRecommendationList";
import { IconClock, IconShield } from "@/components/ui/Icons";
import type { RestaurantSummary, UserProfile } from "@/lib/api";

interface EmptySearchStateProps {
  emptyReason?: string | null;
  explanation?: string | null;
  alternatives?: RestaurantSummary[];
  user?: UserProfile | null;
  addingDishId?: string | null;
  favourites?: string[];
  onToggleFavourite?: (restaurantId: string) => void;
  onAddDish?: (dishId: string) => void;
  onExploreRestaurant?: (restaurant: RestaurantSummary) => void;
  onSendPrompt?: (prompt: string) => void;
}

export function EmptySearchState({
  emptyReason,
  explanation,
  alternatives = [],
  user,
  addingDishId,
  favourites,
  onToggleFavourite,
  onAddDish,
  onExploreRestaurant,
  onSendPrompt,
}: EmptySearchStateProps) {
  const isClosed = emptyReason === "closed_now";
  const isOverBudget = emptyReason === "budget_too_low";

  const minAltPrice = isOverBudget
    ? Math.min(
        ...alternatives.flatMap((r) => (r.dishes || []).map((d) => d.price)).filter((n) => Number.isFinite(n))
      )
    : null;

  const altHeading = isClosed
    ? "Matching Restaurants (Currently Closed)"
    : isOverBudget
    ? "Safe Alternatives Above Your Budget"
    : "Closest Open Safe Alternatives";

  const altSubtitle = isClosed
    ? "Shown for browsing only — ordering unlocks during open hours."
    : isOverBudget
    ? "Your budget was NOT changed automatically. Review prices before adding or raising your limit."
    : undefined;

  return (
    <div className="mt-3 max-w-[96%] space-y-2">
      <div className="rounded-card border border-surface-border bg-canvas/80 px-4 py-3 text-xs text-ink">
        <div className="flex items-start gap-2">
          <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-accent-soft text-accent">
            {isClosed ? <IconClock className="h-3.5 w-3.5" /> : <IconShield className="h-3.5 w-3.5" />}
          </span>
          <div className="min-w-0 flex-1 space-y-1">
            <p className="font-semibold text-ink">
              {explanation || "No exact restaurants matched your current filters."}
            </p>
            {user && (user.diet || (user.allergens && user.allergens.length > 0)) && (
              <p className="text-[11px] text-ink-secondary">
                Filtered by your saved profile preferences:{" "}
                <span className="font-medium capitalize text-ink">{user.diet}</span>
                {user.allergens && user.allergens.length > 0
                  ? `, excluding ${user.allergens.join(", ")}`
                  : ""}
                .
              </p>
            )}
            {isOverBudget && minAltPrice && Number.isFinite(minAltPrice) && onSendPrompt && (
              <button
                type="button"
                onClick={() => onSendPrompt(`Show safe options up to ₹${Math.ceil(minAltPrice / 50) * 50}`)}
                className="mt-1 inline-flex rounded-lg border border-accent/50 bg-white px-2.5 py-1 text-[11px] font-semibold text-accent transition hover:bg-accent-soft"
              >
                Allow up to ₹{Math.ceil(minAltPrice / 50) * 50} and search again
              </button>
            )}
          </div>
        </div>
      </div>

      {alternatives.length > 0 && (
        <RestaurantRecommendationList
          restaurants={alternatives}
          heading={altHeading}
          subtitle={altSubtitle}
          isAlternative
          addingDishId={addingDishId}
          favourites={favourites}
          onToggleFavourite={onToggleFavourite}
          onAddDish={onAddDish}
          onExploreRestaurant={onExploreRestaurant}
        />
      )}
    </div>
  );
}
