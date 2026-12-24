"use client";

import { useEffect, useRef } from "react";
import Link from "next/link";
import { ToolActivity } from "@/components/agent/ToolActivity";
import { MessageBubble } from "@/components/chat/MessageBubble";
import { SuggestedPrompts } from "@/components/chat/SuggestedPrompts";
import { RecommendationLoadingState } from "@/components/recommendations/RecommendationLoadingState";
import { BrandMark } from "@/components/ui/Icons";
import type { OrderRecord, RestaurantSummary, ToolTraceStep, UserProfile } from "@/lib/api";
import type { StoredChatMessage } from "@/lib/storage";

const ORDER_STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"] as const;

interface ChatWindowProps {
  user?: UserProfile | null;
  messages: StoredChatMessage[];
  loading?: boolean;
  sending?: boolean;
  liveTrace: ToolTraceStep[];
  allergenOffer: string[];
  onSaveAllergens: () => void;
  onDismissAllergens: () => void;
  onSelectPrompt: (prompt: string) => void;
  latestOrder: OrderRecord | null;
  cancellingOrder?: boolean;
  onCancelOrder?: () => void;
  error: string | null;
  onDismissError: () => void;
  addingDishId?: string | null;
  favourites?: string[];
  onToggleFavourite?: (restaurantId: string) => void;
  onAddDish?: (dishId: string) => void;
  onExploreRestaurant?: (restaurant: RestaurantSummary) => void;
}

export function ChatWindow({
  user,
  messages,
  loading = false,
  sending = false,
  liveTrace,
  allergenOffer,
  onSaveAllergens,
  onDismissAllergens,
  onSelectPrompt,
  latestOrder,
  cancellingOrder = false,
  onCancelOrder,
  error,
  onDismissError,
  addingDishId,
  favourites = [],
  onToggleFavourite,
  onAddDish,
  onExploreRestaurant,
}: ChatWindowProps) {
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, sending, liveTrace.length]);

  const stageIdx = latestOrder
    ? ORDER_STAGES.indexOf(latestOrder.status as (typeof ORDER_STAGES)[number])
    : -1;

  return (
    <div className="flex flex-1 flex-col overflow-hidden">
      {/* Offer to save newly mentioned session allergens */}
      {allergenOffer.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-accent/30 bg-accent-soft px-4 py-2.5 text-xs text-ink lg:px-6">
          <span>
            Save <strong>{allergenOffer.join(", ")}</strong> to your profile allergens permanently?
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onSaveAllergens}
              className="rounded-lg bg-brand px-3 py-1 font-semibold text-white transition hover:bg-brand-hover"
            >
              Save to profile
            </button>
            <button
              type="button"
              onClick={onDismissAllergens}
              className="rounded-lg px-2 py-1 text-ink-secondary hover:bg-white/70"
            >
              Dismiss
            </button>
          </div>
        </div>
      )}

      {/* Scrollable conversation thread */}
      <div className="flex-1 overflow-y-auto px-4 py-6 lg:px-6">
        <div className="mx-auto max-w-3xl space-y-5">
          {loading ? (
            <div className="py-20 text-center text-sm text-ink-secondary">
              Loading your preferences and syncing cart…
            </div>
          ) : messages.length === 0 ? (
            <div className="py-8 sm:py-14">
              <div className="mx-auto max-w-xl text-center">
                <BrandMark className="mx-auto h-12 w-12 shadow-card" />
                <h2 className="mt-5 text-2xl font-bold tracking-tight text-ink sm:text-3xl">
                  Good evening! What are you craving today?
                </h2>
                <p className="mt-2.5 text-sm leading-relaxed text-ink-secondary">
                  Tell me what you&apos;re in the mood for. I&apos;ll find the right food while respecting your preferences.
                </p>
              </div>
              <div className="mt-8">
                <SuggestedPrompts onSelect={onSelectPrompt} disabled={sending} />
              </div>
            </div>
          ) : (
            messages.map((m) => (
              <MessageBubble
                key={m.id}
                message={m}
                user={user}
                addingDishId={addingDishId}
                favourites={favourites}
                onToggleFavourite={onToggleFavourite}
                onAddDish={onAddDish}
                onExploreRestaurant={onExploreRestaurant}
                onSendPrompt={onSelectPrompt}
              />
            ))
          )}

          {/* Live MCP Activity while streaming */}
          {sending && (
            <div className="flex items-start gap-2.5">
              <BrandMark className="mt-0.5 h-7 w-7 shrink-0" />
              <div className="min-w-0 flex-1">
                <div className="inline-flex items-center gap-1.5 rounded-[18px] rounded-tl-md border border-surface-border bg-white px-4 py-3 shadow-card">
                  <span className="typing-dot h-2 w-2 rounded-full bg-brand" />
                  <span className="typing-dot h-2 w-2 rounded-full bg-brand" />
                  <span className="typing-dot h-2 w-2 rounded-full bg-brand" />
                </div>
                <ToolActivity trace={liveTrace} isRunning defaultExpanded />
                {liveTrace.some(
                  (t) => t.tool === "search_restaurants" || t.tool === "get_menu"
                ) && <RecommendationLoadingState />}
              </div>
            </div>
          )}

          {/* Inline Live Order Status */}
          {latestOrder && (
            <div className="animate-fade-up space-y-2.5 rounded-card border border-brand/25 bg-brand-soft/60 p-4 text-xs text-ink">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="font-bold text-brand">
                    Order {latestOrder.order_id} · {latestOrder.status.replaceAll("_", " ")}
                  </div>
                  <div className="mt-0.5 text-[11px] text-ink-secondary">
                    ETA {latestOrder.eta_minutes} min · Delivering to {latestOrder.address}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  {latestOrder.cancellable && onCancelOrder && (
                    <button
                      type="button"
                      onClick={onCancelOrder}
                      disabled={cancellingOrder}
                      className="rounded-lg border border-red-300 bg-white px-2.5 py-1 font-semibold text-red-700 hover:bg-red-50 disabled:opacity-50"
                    >
                      {cancellingOrder ? "Cancelling…" : "Cancel"}
                    </button>
                  )}
                  <Link
                    href="/orders"
                    className="rounded-lg bg-brand px-3 py-1 font-semibold text-white hover:bg-brand-hover"
                  >
                    Track Order
                  </Link>
                </div>
              </div>
              {latestOrder.status !== "CANCELLED" && (
                <div className="grid grid-cols-5 gap-1.5">
                  {ORDER_STAGES.map((stage, idx) => (
                    <div key={stage} className="space-y-1">
                      <div
                        className={`h-1.5 rounded-full ${
                          stageIdx >= idx ? "bg-brand" : "bg-brand/15"
                        }`}
                      />
                      <span
                        className={`hidden text-[9px] font-semibold sm:block ${
                          stageIdx >= idx ? "text-brand" : "text-ink-subtle"
                        }`}
                      >
                        {stage.replaceAll("_", " ")}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {error && (
            <div className="flex items-start justify-between gap-3 rounded-card border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800">
              <span>{error}</span>
              <button
                type="button"
                onClick={onDismissError}
                className="shrink-0 font-semibold text-red-900 hover:underline"
              >
                Dismiss
              </button>
            </div>
          )}

          <div ref={bottomRef} />
        </div>
      </div>
    </div>
  );
}
