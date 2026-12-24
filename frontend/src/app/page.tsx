"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { CartPanel } from "@/components/cart/CartPanel";
import { ChatInput } from "@/components/chat/ChatInput";
import { ChatWindow } from "@/components/chat/ChatWindow";
import { MainLayout } from "@/components/layout/MainLayout";
import { AddressPickerModal } from "@/components/location/AddressPickerModal";
import {
  addUsualToCart,
  cancelOrder,
  CartView,
  getCart,
  getProfile,
  getStoredToken,
  getUsuals,
  mutateCartItem,
  OrderRecord,
  PreviewOrder,
  previewOrderApi,
  resetChatSession,
  RestaurantSummary,
  saveSessionAllergens,
  streamChat,
  ToolTraceStep,
  trackOrder,
  UserProfile,
  UsualRestaurant,
} from "@/lib/api";
import {
  loadConversations,
  loadFavourites,
  saveConversation,
  StoredChatMessage,
  StoredConversation,
  toggleFavourite,
} from "@/lib/storage";

function makeSessionId(): string {
  return `web_${Date.now().toString(36)}`;
}

export default function DashboardChatPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [cart, setCart] = useState<CartView | null>(null);
  const [usuals, setUsuals] = useState<UsualRestaurant[]>([]);
  const [favourites, setFavourites] = useState<string[]>([]);
  const [conversations, setConversations] = useState<StoredConversation[]>([]);
  const [sessionId, setSessionId] = useState<string>("web");
  const [messages, setMessages] = useState<StoredChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [bootLoading, setBootLoading] = useState(true);
  const [syncingCart, setSyncingCart] = useState(false);
  const [addingDishId, setAddingDishId] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [liveTrace, setLiveTrace] = useState<ToolTraceStep[]>([]);
  const [pendingPreview, setPendingPreview] = useState<PreviewOrder | null>(null);
  const [acksChecked, setAcksChecked] = useState<Record<string, boolean>>({});
  const [allergenOffer, setAllergenOffer] = useState<string[]>([]);
  const [latestOrder, setLatestOrder] = useState<OrderRecord | null>(null);
  const [cancellingOrder, setCancellingOrder] = useState(false);
  const [addressModalOpen, setAddressModalOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const syncCartFromBackend = useCallback(async () => {
    setSyncingCart(true);
    try {
      const freshCart = await getCart();
      setCart(freshCart);
    } catch {
      // Leave active request errors intact
    } finally {
      setSyncingCart(false);
    }
  }, []);

  const refreshState = useCallback(async () => {
    const [c, u] = await Promise.all([
      getCart(),
      getUsuals().catch(() => ({ has_history: false, restaurants: [] })),
    ]);
    setCart(c);
    setUsuals(u.restaurants || []);
  }, []);

  useEffect(() => {
    if (!getStoredToken()) {
      router.push("/auth");
      return;
    }
    getProfile()
      .then((prof) => {
        setUser(prof);
        setFavourites(loadFavourites(prof.email));
        setConversations(loadConversations(prof.email));
        return refreshState();
      })
      .catch(() => router.push("/auth"))
      .finally(() => setBootLoading(false));
  }, [router, refreshState]);

  useEffect(() => {
    const onFocus = () => {
      if (getStoredToken()) syncCartFromBackend();
    };
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
  }, [syncCartFromBackend]);

  useEffect(() => {
    if (!latestOrder || latestOrder.status === "DELIVERED" || latestOrder.status === "CANCELLED") {
      return;
    }
    const timer = setInterval(() => {
      trackOrder(latestOrder.order_id)
        .then((fresh) => setLatestOrder(fresh))
        .catch(() => {});
    }, 5000);
    return () => clearInterval(timer);
  }, [latestOrder]);

  function persistMessages(nextMessages: StoredChatMessage[], activeId: string) {
    if (!user || nextMessages.length === 0) return;
    const firstUser = nextMessages.find((m) => m.role === "user");
    const title = firstUser ? firstUser.content.slice(0, 42) : "Genie Conversation";
    const updated = saveConversation(user.email, {
      id: activeId,
      title,
      updatedAt: new Date().toISOString(),
      messages: nextMessages,
    });
    setConversations(updated);
  }

  async function handleNewChat() {
    try {
      await resetChatSession(sessionId);
    } catch {
      // ignore if backend reset unavailable
    }
    setSessionId(makeSessionId());
    setMessages([]);
    setPendingPreview(null);
    setLiveTrace([]);
    setError(null);
    setAllergenOffer([]);
  }

  function handleSelectConversation(conv: StoredConversation) {
    setSessionId(conv.id);
    setMessages(conv.messages);
    setPendingPreview(null);
    setError(null);
  }

  function handleToggleFav(restaurantId: string) {
    if (!user) return;
    setFavourites(toggleFavourite(user.email, restaurantId));
  }

  async function sendMessage(text: string) {
    const trimmed = text.trim();
    if (!trimmed || sending) return;
    setInput("");
    setError(null);
    setSending(true);
    setLiveTrace([]);

    const activeId = sessionId;
    const userMsg: StoredChatMessage = { id: `u_${Date.now()}`, role: "user", content: trimmed };
    const withUser = [...messages, userMsg];
    setMessages(withUser);

    const collectedTrace: ToolTraceStep[] = [];
    let turnMetrics: { tool_calls: number; latency_ms: number; cost_usd: number } | undefined;

    try {
      await streamChat(
        { message: trimmed, session_id: activeId },
        {
          onTrace: (step) => {
            collectedTrace.push(step);
            setLiveTrace([...collectedTrace]);
          },
          onCart: (c) => setCart(c),
          onPreview: (p) => {
            setPendingPreview(p);
            const initAcks: Record<string, boolean> = {};
            for (const key of p.required_acknowledgements || []) initAcks[key] = false;
            setAcksChecked(initAcks);
          },
          onOrder: (o) => {
            setLatestOrder(o);
            setPendingPreview(null);
            refreshState();
          },
          onAllergenOffer: (list) => setAllergenOffer(list),
          onDone: (metrics) => {
            turnMetrics = metrics;
          },
          onMessage: ({ reply }) => {
            const assistantMsg: StoredChatMessage = {
              id: `a_${Date.now()}`,
              role: "assistant",
              content: reply,
              trace: collectedTrace.length > 0 ? [...collectedTrace] : undefined,
              metrics: turnMetrics,
            };
            const nextMsgs = [...withUser, assistantMsg];
            setMessages(nextMsgs);
            persistMessages(nextMsgs, activeId);
          },
        }
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to reach Genie backend";
      setError(msg);
      const errMsg: StoredChatMessage = {
        id: `err_${Date.now()}`,
        role: "assistant",
        content: `I couldn't complete that request: ${msg}`,
        trace: collectedTrace.length > 0 ? [...collectedTrace] : undefined,
      };
      const nextMsgs = [...withUser, errMsg];
      setMessages(nextMsgs);
      persistMessages(nextMsgs, activeId);
    } finally {
      setLiveTrace([]);
      setSending(false);
      await syncCartFromBackend();
    }
  }

  async function handleConfirmOrder() {
    if (!pendingPreview || sending) return;
    const reqAcks = pendingPreview.required_acknowledgements || [];
    const selectedAcks = reqAcks.filter((k) => acksChecked[k]);
    if (selectedAcks.length < reqAcks.length) {
      setError("Please check all required budget/high-value acknowledgements before confirming.");
      return;
    }

    setSending(true);
    setError(null);
    const collectedTrace: ToolTraceStep[] = [];
    try {
      await streamChat(
        {
          message: "yes",
          session_id: sessionId,
          confirm_preview_id: pendingPreview.confirmation_id,
          acknowledgements: selectedAcks,
        },
        {
          onTrace: (step) => {
            collectedTrace.push(step);
            setLiveTrace([...collectedTrace]);
          },
          onCart: (c) => setCart(c),
          onOrder: (o) => {
            setLatestOrder(o);
            setPendingPreview(null);
            refreshState();
          },
          onMessage: ({ reply }) => {
            const nextMsgs: StoredChatMessage[] = [
              ...messages,
              {
                id: `a_${Date.now()}`,
                role: "assistant",
                content: reply,
                trace: collectedTrace,
              },
            ];
            setMessages(nextMsgs);
            persistMessages(nextMsgs, sessionId);
          },
        }
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Order confirmation failed");
    } finally {
      setLiveTrace([]);
      setSending(false);
      await syncCartFromBackend();
    }
  }

  async function handleAddDish(dishId: string) {
    setError(null);
    setAddingDishId(dishId);
    setSyncingCart(true);
    try {
      const updated = await mutateCartItem(dishId, 1, "add");
      setCart(updated);
      setPendingPreview(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add dish to cart");
    } finally {
      setAddingDishId(null);
      setSyncingCart(false);
    }
  }

  async function handleCartQty(dishId: string, quantity: number) {
    setError(null);
    setSyncingCart(true);
    try {
      const updated = await mutateCartItem(dishId, Math.max(0, quantity), "set");
      setCart(updated);
      setPendingPreview(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cart update failed");
      await syncCartFromBackend();
    } finally {
      setSyncingCart(false);
    }
  }

  async function handleManualPreview() {
    setError(null);
    setSyncingCart(true);
    try {
      const prev = await previewOrderApi();
      setPendingPreview(prev);
      const initAcks: Record<string, boolean> = {};
      for (const key of prev.required_acknowledgements || []) initAcks[key] = false;
      setAcksChecked(initAcks);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Preview failed");
    } finally {
      setSyncingCart(false);
    }
  }

  async function handleAddUsual(restaurantId: string) {
    setError(null);
    setSyncingCart(true);
    try {
      const res = await addUsualToCart(restaurantId);
      setCart(res.cart);
      const skippedNote =
        res.skipped_items?.length > 0
          ? ` (Skipped ${res.skipped_items.length} item(s) blocked by current policy.)`
          : "";
      const nextMsgs: StoredChatMessage[] = [
        ...messages,
        {
          id: `usual_${Date.now()}`,
          role: "assistant",
          content: `Added your usual items from ${res.restaurant_name} after re-checking all dietary, allergen, and open-hours rules${skippedNote}. Review your cart and click Preview Order when ready.`,
        },
      ];
      setMessages(nextMsgs);
      persistMessages(nextMsgs, sessionId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load usual order");
    } finally {
      setSyncingCart(false);
    }
  }

  async function handleCancelOrder() {
    if (!latestOrder || !latestOrder.cancellable || cancellingOrder) return;
    setCancellingOrder(true);
    setError(null);
    try {
      const updated = await cancelOrder(latestOrder.order_id);
      setLatestOrder(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to cancel order");
    } finally {
      setCancellingOrder(false);
    }
  }

  async function handleSaveAllergens() {
    if (allergenOffer.length === 0) return;
    try {
      const res = await saveSessionAllergens(allergenOffer);
      setUser((prev) => (prev ? { ...prev, allergens: res.allergens } : prev));
      setAllergenOffer([]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save allergens");
    }
  }

  function handleExploreRestaurant(rest: RestaurantSummary) {
    router.push(`/explore?restaurant=${encodeURIComponent(rest.id)}`);
  }

  const cartCount = (cart?.items || []).reduce((sum, i) => sum + i.quantity, 0);

  function handleUserUpdate(updated: UserProfile) {
    setUser(updated);
    setPendingPreview(null);
    setAcksChecked({});
    syncCartFromBackend();
  }

  return (
    <MainLayout
      user={user}
      cartCount={cartCount}
      title="Genie Concierge"
      subtitle="MCP-backed food discovery, policy checks & live cart"
      conversations={conversations}
      activeConversationId={sessionId}
      onNewChat={handleNewChat}
      onSelectConversation={handleSelectConversation}
      onUserUpdate={handleUserUpdate}
      rightPanel={
        <CartPanel
          cart={cart}
          usuals={usuals}
          loading={bootLoading}
          syncing={syncingCart}
          pendingPreview={pendingPreview}
          acksChecked={acksChecked}
          placingOrder={sending}
          onSync={syncCartFromBackend}
          onChangeQty={handleCartQty}
          onPreview={handleManualPreview}
          onCancelPreview={() => setPendingPreview(null)}
          onToggleAck={(k, checked) => setAcksChecked((prev) => ({ ...prev, [k]: checked }))}
          onConfirmOrder={handleConfirmOrder}
          onAddUsual={handleAddUsual}
          onChangeAddress={() => setAddressModalOpen(true)}
        />
      }
    >
      <div className="flex h-full flex-col">
        <ChatWindow
          user={user}
          messages={messages}
          loading={bootLoading}
          sending={sending}
          liveTrace={liveTrace}
          allergenOffer={allergenOffer}
          onSaveAllergens={handleSaveAllergens}
          onDismissAllergens={() => setAllergenOffer([])}
          onSelectPrompt={(p) => sendMessage(p)}
          latestOrder={latestOrder}
          cancellingOrder={cancellingOrder}
          onCancelOrder={handleCancelOrder}
          error={error}
          onDismissError={() => setError(null)}
          addingDishId={addingDishId}
          favourites={favourites}
          onToggleFavourite={handleToggleFav}
          onAddDish={handleAddDish}
          onExploreRestaurant={handleExploreRestaurant}
        />
        <ChatInput
          value={input}
          onChange={setInput}
          onSubmit={sendMessage}
          disabled={bootLoading}
          sending={sending}
        />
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
