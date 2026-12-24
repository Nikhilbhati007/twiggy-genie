"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { MainLayout } from "@/components/layout/MainLayout";
import { RestaurantCard } from "@/components/restaurants/RestaurantCard";
import { IconHeart } from "@/components/ui/Icons";
import { getProfile, getRestaurants, getStoredToken, RestaurantSummary, UserProfile } from "@/lib/api";
import { loadFavourites, toggleFavourite } from "@/lib/storage";

export default function FavouritesPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [favIds, setFavIds] = useState<string[]>([]);
  const [restaurants, setRestaurants] = useState<RestaurantSummary[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!getStoredToken()) {
      router.push("/auth");
      return;
    }
    getProfile()
      .then(async (prof) => {
        setUser(prof);
        const ids = loadFavourites(prof.email);
        setFavIds(ids);
        if (ids.length > 0) {
          const res = await getRestaurants();
          setRestaurants(res.restaurants.filter((r) => ids.includes(r.id)));
        }
      })
      .catch(() => router.push("/auth"))
      .finally(() => setLoading(false));
  }, [router]);

  function handleToggle(id: string) {
    if (!user) return;
    const next = toggleFavourite(user.email, id);
    setFavIds(next);
    setRestaurants((prev) => prev.filter((r) => next.includes(r.id)));
  }

  return (
    <MainLayout
      user={user}
      title="Favourites"
      subtitle="Saved restaurants (stored locally on this device, hydrated live from API)"
      onUserUpdate={(updated) => {
        setUser(updated);
        const ids = loadFavourites(updated.email);
        if (ids.length > 0) {
          getRestaurants()
            .then((res) => setRestaurants(res.restaurants.filter((r) => ids.includes(r.id))))
            .catch(() => {});
        }
      }}
    >
      <div className="mx-auto max-w-5xl px-4 py-6 lg:px-6">
        {loading ? (
          <div className="py-12 text-center text-sm text-ink-secondary">Loading favourites…</div>
        ) : restaurants.length === 0 ? (
          <div className="rounded-panel border border-dashed border-surface-border bg-white px-6 py-14 text-center">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-accent-soft text-accent">
              <IconHeart className="h-6 w-6" />
            </div>
            <h2 className="mt-4 text-base font-bold text-ink">No saved restaurants yet</h2>
            <p className="mt-1 text-xs text-ink-secondary">
              Tap the heart icon on any restaurant in Explore or Chat to pin it here.
            </p>
            <Link
              href="/explore"
              className="mt-4 inline-flex rounded-xl bg-brand px-4 py-2 text-xs font-semibold text-white hover:bg-brand-hover"
            >
              Explore Restaurants
            </Link>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {restaurants.map((rest) => (
              <RestaurantCard
                key={rest.id}
                restaurant={rest}
                isFavourite={favIds.includes(rest.id)}
                onToggleFavourite={handleToggle}
                onSelect={(r) => router.push(`/explore?restaurant=${encodeURIComponent(r.id)}`)}
              />
            ))}
          </div>
        )}
      </div>
    </MainLayout>
  );
}
