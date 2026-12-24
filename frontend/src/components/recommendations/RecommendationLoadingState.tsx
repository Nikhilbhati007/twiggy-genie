"use client";

export function RecommendationLoadingState() {
  return (
    <div className="mt-3 max-w-[96%] space-y-2.5" aria-label="Loading restaurant recommendations">
      <div className="h-3 w-40 animate-pulse rounded bg-surface-border/70" />
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {[0, 1, 2].map((i) => (
          <div
            key={i}
            className="overflow-hidden rounded-card border border-surface-border bg-white p-3 shadow-card"
          >
            <div className="h-24 w-full animate-pulse rounded-[14px] bg-surface-subtle" />
            <div className="mt-2.5 h-3.5 w-3/4 animate-pulse rounded bg-surface-subtle" />
            <div className="mt-1.5 h-3 w-1/2 animate-pulse rounded bg-surface-subtle" />
          </div>
        ))}
      </div>
    </div>
  );
}
