"use client";

import { ToolActivity } from "@/components/agent/ToolActivity";
import { DishCard } from "@/components/restaurants/DishCard";
import { RestaurantCard } from "@/components/restaurants/RestaurantCard";
import { BrandMark } from "@/components/ui/Icons";
import type { DishSummary, RestaurantSummary } from "@/lib/api";
import type { StoredChatMessage } from "@/lib/storage";

interface MessageBubbleProps {
  message: StoredChatMessage;
  addingDishId?: string | null;
  favourites?: string[];
  onToggleFavourite?: (restaurantId: string) => void;
  onAddDish?: (dishId: string) => void;
  onExploreRestaurant?: (restaurant: RestaurantSummary) => void;
}

function extractDiscoveryResults(message: StoredChatMessage): {
  restaurants: RestaurantSummary[];
  menuDishes: Array<{ dish: DishSummary; cuisine?: string }>;
} {
  const restaurants: RestaurantSummary[] = [];
  const menuDishes: Array<{ dish: DishSummary; cuisine?: string }> = [];
  if (!message.trace) return { restaurants, menuDishes };

  for (const step of message.trace) {
    if (!step.ok || !step.result) continue;
    if (step.tool === "search_restaurants" && Array.isArray(step.result.restaurants)) {
      const list = step.result.restaurants as unknown as RestaurantSummary[];
      for (const r of list.slice(0, 3)) {
        if (r && r.id && !restaurants.some((x) => x.id === r.id)) {
          restaurants.push(r);
        }
      }
    } else if (step.tool === "get_menu" && Array.isArray(step.result.dishes)) {
      const cuisine = typeof step.result.cuisine === "string" ? step.result.cuisine : undefined;
      const list = step.result.dishes as unknown as DishSummary[];
      for (const d of list.slice(0, 4)) {
        if (d && d.id && !menuDishes.some((x) => x.dish.id === d.id)) {
          menuDishes.push({ dish: d, cuisine });
        }
      }
    }
  }
  return { restaurants, menuDishes };
}

export function MessageBubble({
  message,
  addingDishId,
  favourites = [],
  onToggleFavourite,
  onAddDish,
  onExploreRestaurant,
}: MessageBubbleProps) {
  const isUser = message.role === "user";
  const { restaurants, menuDishes } = extractDiscoveryResults(message);

  if (isUser) {
    return (
      <div className="animate-fade-up flex justify-end">
        <div className="max-w-[82%] rounded-[18px] rounded-br-md bg-brand px-4 py-2.5 text-sm leading-relaxed text-white shadow-sm">
          {message.content}
        </div>
      </div>
    );
  }

  return (
    <div className="animate-fade-up flex items-start gap-2.5">
      <BrandMark className="mt-0.5 h-7 w-7 shrink-0" />
      <div className="min-w-0 flex-1">
        <div className="max-w-[92%] whitespace-pre-wrap rounded-[18px] rounded-tl-md border border-surface-border bg-white px-4 py-3 text-sm leading-relaxed text-ink shadow-card">
          {message.content}
        </div>

        {/* Real MCP Tool Activity */}
        {message.trace && message.trace.length > 0 && (
          <ToolActivity trace={message.trace} />
        )}

        {/* Real Restaurant Recommendations returned by MCP search_restaurants */}
        {restaurants.length > 0 && (
          <div className="mt-3 max-w-[96%] space-y-2.5">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-secondary">
              Matching Safe Options
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {restaurants.map((rest) => (
                <RestaurantCard
                  key={rest.id}
                  restaurant={rest}
                  compact
                  isFavourite={favourites.includes(rest.id)}
                  onToggleFavourite={onToggleFavourite}
                  onSelect={onExploreRestaurant}
                />
              ))}
            </div>
            {restaurants[0].dishes && restaurants[0].dishes.length > 0 && (
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {restaurants[0].dishes.slice(0, 2).map((dish) => (
                  <DishCard
                    key={dish.id}
                    dish={dish}
                    cuisine={restaurants[0].cuisine}
                    adding={addingDishId === dish.id}
                    onAdd={onAddDish}
                  />
                ))}
              </div>
            )}
          </div>
        )}

        {/* Real Menu Dishes returned by MCP get_menu */}
        {menuDishes.length > 0 && (
          <div className="mt-3 grid max-w-[96%] grid-cols-1 gap-2 sm:grid-cols-2">
            {menuDishes.map(({ dish, cuisine }) => (
              <DishCard
                key={dish.id}
                dish={dish}
                cuisine={cuisine}
                adding={addingDishId === dish.id}
                onAdd={onAddDish}
              />
            ))}
          </div>
        )}

        {message.metrics && message.metrics.tool_calls > 0 && (
          <div className="mt-1.5 text-[10px] text-ink-subtle">
            {message.metrics.tool_calls} MCP call{message.metrics.tool_calls > 1 ? "s" : ""} ·{" "}
            {message.metrics.latency_ms} ms
          </div>
        )}
      </div>
    </div>
  );
}
