"use client";

import { ToolActivity } from "@/components/agent/ToolActivity";
import { DishRecommendationCard } from "@/components/recommendations/DishRecommendationCard";
import { EmptySearchState } from "@/components/recommendations/EmptySearchState";
import { RestaurantRecommendationList } from "@/components/recommendations/RestaurantRecommendationList";
import { BrandMark } from "@/components/ui/Icons";
import type { DishSummary, RestaurantSummary, UserProfile } from "@/lib/api";
import type { StoredChatMessage } from "@/lib/storage";

interface MessageBubbleProps {
  message: StoredChatMessage;
  user?: UserProfile | null;
  addingDishId?: string | null;
  favourites?: string[];
  onToggleFavourite?: (restaurantId: string) => void;
  onAddDish?: (dishId: string) => void;
  onExploreRestaurant?: (restaurant: RestaurantSummary) => void;
  onSendPrompt?: (prompt: string) => void;
}

interface ExtractedDiscovery {
  restaurants: RestaurantSummary[];
  menuDishes: Array<{ dish: DishSummary; cuisine?: string; restaurantName?: string; closed?: boolean }>;
  emptySearch: {
    emptyReason?: string | null;
    explanation?: string | null;
    alternatives: RestaurantSummary[];
  } | null;
}

function extractDiscoveryResults(message: StoredChatMessage): ExtractedDiscovery {
  const restaurants: RestaurantSummary[] = [];
  const menuDishes: Array<{ dish: DishSummary; cuisine?: string; restaurantName?: string; closed?: boolean }> = [];
  let emptySearch: ExtractedDiscovery["emptySearch"] = null;
  if (!message.trace) return { restaurants, menuDishes, emptySearch };

  for (const step of message.trace) {
    if (!step.ok || !step.result) continue;
    if (step.tool === "search_restaurants") {
      const list = Array.isArray(step.result.restaurants)
        ? (step.result.restaurants as unknown as RestaurantSummary[])
        : [];
      if (list.length > 0) {
        for (const r of list.slice(0, 6)) {
          if (r && r.id && !restaurants.some((x) => x.id === r.id)) {
            restaurants.push(r);
          }
        }
        emptySearch = null;
      } else if (restaurants.length === 0) {
        const alts = Array.isArray(step.result.alternatives)
          ? (step.result.alternatives as unknown as RestaurantSummary[])
          : [];
        emptySearch = {
          emptyReason:
            typeof step.result.empty_reason === "string" ? step.result.empty_reason : null,
          explanation:
            typeof step.result.explanation === "string" ? step.result.explanation : null,
          alternatives: alts,
        };
      }
    } else if (step.tool === "get_menu" && Array.isArray(step.result.dishes)) {
      const cuisine = typeof step.result.cuisine === "string" ? step.result.cuisine : undefined;
      const restaurantName =
        typeof step.result.name === "string" ? step.result.name : undefined;
      const closed = step.result.open_now === false;
      const list = step.result.dishes as unknown as DishSummary[];
      for (const d of list.slice(0, 6)) {
        if (d && d.id && !menuDishes.some((x) => x.dish.id === d.id)) {
          menuDishes.push({ dish: d, cuisine, restaurantName, closed });
        }
      }
    }
  }
  return { restaurants, menuDishes, emptySearch };
}

export function MessageBubble({
  message,
  user,
  addingDishId,
  favourites = [],
  onToggleFavourite,
  onAddDish,
  onExploreRestaurant,
  onSendPrompt,
}: MessageBubbleProps) {
  const isUser = message.role === "user";
  const { restaurants, menuDishes, emptySearch } = extractDiscoveryResults(message);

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

        {/* Exact Matching Restaurants & Dishes returned by MCP search_restaurants */}
        {restaurants.length > 0 && (
          <RestaurantRecommendationList
            restaurants={restaurants}
            addingDishId={addingDishId}
            favourites={favourites}
            onToggleFavourite={onToggleFavourite}
            onAddDish={onAddDish}
            onExploreRestaurant={onExploreRestaurant}
          />
        )}

        {/* Transparent Empty Search Explanation & Real Alternatives */}
        {restaurants.length === 0 && emptySearch && (
          <EmptySearchState
            emptyReason={emptySearch.emptyReason}
            explanation={emptySearch.explanation}
            alternatives={emptySearch.alternatives}
            user={user}
            addingDishId={addingDishId}
            favourites={favourites}
            onToggleFavourite={onToggleFavourite}
            onAddDish={onAddDish}
            onExploreRestaurant={onExploreRestaurant}
            onSendPrompt={onSendPrompt}
          />
        )}

        {/* Real Menu Dishes returned by MCP get_menu */}
        {menuDishes.length > 0 && (
          <div className="mt-3 grid max-w-[96%] grid-cols-1 gap-2 sm:grid-cols-2">
            {menuDishes.map(({ dish, cuisine, restaurantName, closed }) => (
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
