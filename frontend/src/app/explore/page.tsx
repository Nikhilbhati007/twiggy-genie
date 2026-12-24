"use client";

import { Suspense, useCallback, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { CartPanel } from "@/components/cart/CartPanel";
import { MainLayout } from "@/components/layout/MainLayout";
import { AddressPickerModal } from "@/components/location/AddressPickerModal";
import { DishCard } from "@/components/restaurants/DishCard";
import { RestaurantCard } from "@/components/restaurants/RestaurantCard";
import { IconSearch, IconX } from "@/components/ui/Icons";
import {
  CartView,
  getCart,
  getProfile,
  getRestaurantMenu,
  getRestaurants,
  getStoredToken,
  mutateCartItem,
  placeOrderApi,
  PreviewOrder,
  previewOrderApi,
  RestaurantSummary,
  UserProfile,
} from "@/lib/api";
import { loadFavourites, toggleFavourite } from "@/lib/storage";

const CUISINE_FILTERS = ["All", "South Indian", "North Indian", "Biryani", "Chinese", "Desserts", "Seafood", "Healthy"];

function ExploreContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const initialRestId = searchParams.get("restaurant");

  const [user, setUser] = useState<UserProfile | null>(null);
  const [cart, setCart] = useState<CartView | null>(null);
  const [restaurants, setRestaurants] = useState<RestaurantSummary[]>([]);
  const [selectedMenu, setSelectedMenu] = useState<RestaurantSummary | null>(null);
  const [query, setQuery] = useState("");
  const [cuisine, setCuisine] = useState("All");
  const [spicyOnly, setSpicyOnly] = useState(false);
  const [maxPrice, setMaxPrice] = useState<string>("");
  const [favourites, setFavourites] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [menuLoading, setMenuLoading] = useState(false);
  const [syncingCart, setSyncingCart] = useState(false);
  const [addingDishId, setAddingDishId] = useState<string | null>(null);
  const [pendingPreview, setPendingPreview] = useState<PreviewOrder | null>(null);
  const [acksChecked, setAcksChecked] = useState<Record<string, boolean>>({});
  const [placingOrder, setPlacingOrder] = useState(false);
  const [addressModalOpen, setAddressModalOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchRestaurants = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getRestaurants({
        query: query.trim() || undefined,
        cuisine: cuisine === "All" ? undefined : cuisine,
        min_spice: spicyOnly ? 4 : undefined,
        max_price: maxPrice ? Number(maxPrice) : undefined,
      });
      setRestaurants(res.restaurants);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load restaurants");
    } finally {
      setLoading(false);
    }
  }, [query, cuisine, spicyOnly, maxPrice]);

  const openMenu = useCallback(async (restaurantId: string) => {
    setMenuLoading(true);
    setError(null);
    try {
      const menu = await getRestaurantMenu(restaurantId);
      setSelectedMenu(menu);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load menu");
    } finally {
      setMenuLoading(false);
    }
  }, []);

  const syncCart = useCallback(async () => {
    setSyncingCart(true);
    try {
      setCart(await getCart());
    } finally {
      setSyncingCart(false);
    }
  }, []);

  useEffect(() => {
    if (!getStoredToken()) {
      router.push("/auth");
      return;
    }
    getProfile()
      .then(async (prof) => {
        setUser(prof);
        setFavourites(loadFavourites(prof.email));
        setCart(await getCart());
        if (initialRestId) {
          await openMenu(initialRestId);
        }
      })
      .catch(() => router.push("/auth"));
  }, [router, initialRestId, openMenu]);

  useEffect(() => {
    if (user) {
      fetchRestaurants();
    }
  }, [user, fetchRestaurants]);

  async function handleAddDish(dishId: string) {
    setError(null);
    setAddingDishId(dishId);
    setSyncingCart(true);
    try {
      setCart(await mutateCartItem(dishId, 1, "add"));
      setPendingPreview(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add item");
    } finally {
      setAddingDishId(null);
      setSyncingCart(false);
    }
  }

  async function handleChangeQty(dishId: string, qty: number) {
    setError(null);
    setSyncingCart(true);
    try {
      setCart(await mutateCartItem(dishId, Math.max(0, qty), "set"));
      setPendingPreview(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cart update failed");
      await syncCart();
    } finally {
      setSyncingCart(false);
    }
  }

  async function handlePreview() {
    setError(null);
    setSyncingCart(true);
    try {
      const p = await previewOrderApi();
      setPendingPreview(p);
      const init: Record<string, boolean> = {};
      for (const k of p.required_acknowledgements || []) init[k] = false;
      setAcksChecked(init);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Preview failed");
    } finally {
      setSyncingCart(false);
    }
  }

  async function handleConfirmOrder() {
    if (!pendingPreview) return;
    const reqAcks = pendingPreview.required_acknowledgements || [];
    const selected = reqAcks.filter((k) => acksChecked[k]);
    if (selected.length < reqAcks.length) {
      setError("Please check all required acknowledgements before placing your order.");
      return;
    }
    setPlacingOrder(true);
    setError(null);
    try {
      await placeOrderApi(pendingPreview.confirmation_id, selected);
      setPendingPreview(null);
      await syncCart();
      router.push("/orders");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Order failed");
    } finally {
      setPlacingOrder(false);
    }
  }

  const cartCount = (cart?.items || []).reduce((sum, i) => sum + i.quantity, 0);

  function handleUserUpdate(updated: UserProfile) {
    const cityChanged = user && updated.city !== user.city;
    setUser(updated);
    setPendingPreview(null);
    setAcksChecked({});
    if (cityChanged) {
      setSelectedMenu(null);
    }
    syncCart();
  }

  return (
    <MainLayout
      user={user}
      cartCount={cartCount}
      title="Explore Restaurants"
      subtitle={user ? `Open restaurants & policy-checked dishes in ${user.city}` : undefined}
      onUserUpdate={handleUserUpdate}
      rightPanel={
        <CartPanel
          cart={cart}
          syncing={syncingCart}
          pendingPreview={pendingPreview}
          acksChecked={acksChecked}
          placingOrder={placingOrder}
          onSync={syncCart}
          onChangeQty={handleChangeQty}
          onPreview={handlePreview}
          onCancelPreview={() => setPendingPreview(null)}
          onToggleAck={(k, c) => setAcksChecked((prev) => ({ ...prev, [k]: c }))}
          onConfirmOrder={handleConfirmOrder}
          onChangeAddress={() => setAddressModalOpen(true)}
        />
      }
    >
      <div className="mx-auto max-w-5xl space-y-6 px-4 py-6 lg:px-6">
        {/* Search & Filters */}
        <div className="rounded-panel border border-surface-border bg-white p-4 shadow-card">
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative min-w-[220px] flex-1">
              <IconSearch className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-ink-secondary" />
              <label htmlFor="explore-search" className="sr-only">
                Search restaurants or dishes
              </label>
              <input
                id="explore-search"
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search restaurants or safe dishes…"
                className="w-full rounded-xl border border-surface-border bg-canvas py-2 pr-3 pl-9 text-sm focus:border-brand focus:outline-none"
              />
            </div>

            <label htmlFor="explore-max-price" className="sr-only">
              Max price
            </label>
            <input
              id="explore-max-price"
              type="number"
              min={50}
              value={maxPrice}
              onChange={(e) => setMaxPrice(e.target.value)}
              placeholder="Max ₹"
              className="w-24 rounded-xl border border-surface-border bg-canvas px-3 py-2 text-sm focus:border-brand focus:outline-none"
            />

            <button
              type="button"
              onClick={() => setSpicyOnly((v) => !v)}
              className={`rounded-xl border px-3 py-2 text-xs font-semibold transition ${
                spicyOnly
                  ? "border-accent bg-accent-soft text-accent"
                  : "border-surface-border bg-white text-ink-secondary hover:bg-surface-subtle"
              }`}
            >
              Spicy (4+)
            </button>
          </div>

          <div className="mt-3 flex flex-wrap gap-1.5">
            {CUISINE_FILTERS.map((c) => (
              <button
                key={c}
                type="button"
                onClick={() => setCuisine(c)}
                className={`rounded-full px-3 py-1 text-xs font-medium transition ${
                  cuisine === c
                    ? "bg-brand text-white"
                    : "bg-surface-subtle text-ink-secondary hover:bg-brand-soft hover:text-brand"
                }`}
              >
                {c}
              </button>
            ))}
          </div>
        </div>

        {error && (
          <div className="rounded-card border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800">
            {error}
          </div>
        )}

        {/* Selected Restaurant Menu View */}
        {(selectedMenu || menuLoading) && (
          <section className="rounded-panel border border-surface-border bg-white p-5 shadow-card">
            {menuLoading ? (
              <div className="py-8 text-center text-sm text-ink-secondary">
                Loading menu with dietary & allergen policy checks…
              </div>
            ) : selectedMenu ? (
              <>
                <div className="flex items-start justify-between gap-4 border-b border-surface-border pb-4">
                  <div>
                    <div className="flex items-center gap-2">
                      <h2 className="text-lg font-bold text-ink">{selectedMenu.name}</h2>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                          selectedMenu.is_open_now
                            ? "bg-brand-soft text-brand"
                            : "bg-red-100 text-red-700"
                        }`}
                      >
                        {selectedMenu.is_open_now ? "Open now" : "Closed"}
                      </span>
                    </div>
                    <p className="mt-0.5 text-xs text-ink-secondary">
                      {selectedMenu.cuisine} · {selectedMenu.city} · Hours {selectedMenu.open_hours} IST
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setSelectedMenu(null)}
                    aria-label="Close menu"
                    className="rounded-lg p-1.5 text-ink-secondary hover:bg-surface-subtle"
                  >
                    <IconX className="h-4 w-4" />
                  </button>
                </div>

                <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
                  {selectedMenu.dishes.map((dish) => (
                    <DishCard
                      key={dish.id}
                      dish={dish}
                      cuisine={selectedMenu.cuisine}
                      adding={addingDishId === dish.id}
                      onAdd={handleAddDish}
                    />
                  ))}
                </div>
              </>
            ) : null}
          </section>
        )}

        {/* Restaurant Grid */}
        {loading ? (
          <div className="py-12 text-center text-sm text-ink-secondary">
            Loading restaurants in your city…
          </div>
        ) : restaurants.length === 0 ? (
          <div className="rounded-panel border border-dashed border-surface-border bg-white px-6 py-12 text-center">
            <p className="text-sm font-semibold text-ink">No matching open restaurants found</p>
            <p className="mt-1 text-xs text-ink-secondary">
              Try relaxing your search query, spice level, or max price filter.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {restaurants.map((rest) => (
              <RestaurantCard
                key={rest.id}
                restaurant={rest}
                isFavourite={favourites.includes(rest.id)}
                onToggleFavourite={(id) => user && setFavourites(toggleFavourite(user.email, id))}
                onSelect={(r) => openMenu(r.id)}
              />
            ))}
          </div>
        )}
      </div>
      {user && (
        <AddressPickerModal
          open={addressModalOpen}
          user={user}
          onClose={() => setAddressModalOpen(false)}
          onUpdated={handleUserUpdate}
        />
      )}
    </MainLayout>
  );
}

export default function ExplorePage() {
  return (
    <Suspense fallback={<div className="p-8 text-center text-sm text-ink-secondary">Loading…</div>}>
      <ExploreContent />
    </Suspense>
  );
}
