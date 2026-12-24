"use client";

import { DishRecommendationCard } from "@/components/recommendations/DishRecommendationCard";
import { RestaurantRecommendationCard } from "@/components/recommendations/RestaurantRecommendationCard";
import type { RestaurantSummary } from "@/lib/api";

interface RestaurantRecommendationListProps {
  restaurants: RestaurantSummary[];
  heading?: string;
  subtitle?: string;
  isAlternative?: boolean;
  addingDishId?: string | null;
  favourites?: string[];
  onToggleFavourite?: (restaurantId: string) => void;
  onAddDish?: (dishId: string) => void;
  onExploreRestaurant?: (restaurant: RestaurantSummary) => void;
}

export function RestaurantRecommendationList({
  restaurants,
  heading = "Matching Safe Options",
  subtitle,
  isAlternative = false,
  addingDishId,
  favourites = [],
  onToggleFavourite,
  onAddDish,
  onExploreRestaurant,
}: RestaurantRecommendationListProps) {
  if (!restaurants || restaurants.length === 0) return null;

  // Flatten top dishes across ALL returned restaurants (not just restaurants[0])
  const dishEntries = restaurants.flatMap((rest) =>
    (rest.dishes || []).slice(0, 2).map((dish) => ({
      dish,
      restaurantName: rest.name,
      cuisine: rest.cuisine,
      closed: !(rest.is_open_now ?? rest.is_open),
    }))
  ).slice(0, 6);

  return (
    <div className="mt-3 max-w-[96%] space-y-3">
      <div>
        <div
          className={`text-[11px] font-semibold uppercase tracking-wider ${
            isAlternative ? "text-accent" : "text-ink-secondary"
          }`}
        >
          {heading}
        </div>
        {subtitle && <p className="mt-0.5 text-[11px] text-ink-secondary">{subtitle}</p>}
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {restaurants.slice(0, 6).map((rest) => (
          <RestaurantRecommendationCard
            key={rest.id}
            restaurant={rest}
            isFavourite={favourites.includes(rest.id)}
            onToggleFavourite={onToggleFavourite}
            onExplore={onExploreRestaurant}
          />
        ))}
      </div>

      {dishEntries.length > 0 && (
        <div className="space-y-2">
          <div className="text-[10px] font-semibold uppercase tracking-wider text-ink-secondary">
            {isAlternative ? "Alternative Dishes" : "Top Matching Dishes"}
          </div>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {dishEntries.map(({ dish, restaurantName, cuisine, closed }) => (
              <DishRecommendationCard
                key={dish.id}
                dish={dish}
                restaurantName={restaurantName}
                cuisine={cuisine}
                isRestaurantClosed={closed}
                adding={addingDishId === dish.id}
                onAdd={onAddDish}
              />
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
