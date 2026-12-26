"use client";

import { useEffect, useState } from "react";
import { BrandMark, IconCart, IconChevronDown, IconClock, IconMapPin, IconMenu, IconX } from "@/components/ui/Icons";
import { MobileBottomNav, Sidebar } from "@/components/layout/Sidebar";
import { AddressPickerModal } from "@/components/location/AddressPickerModal";
import { getDemoDaytime, setDemoDaytime, UserProfile } from "@/lib/api";
import type { StoredConversation } from "@/lib/storage";

interface MainLayoutProps {
  user: UserProfile | null;
  cartCount?: number;
  title?: string;
  subtitle?: string;
  rightPanel?: React.ReactNode;
  conversations?: StoredConversation[];
  activeConversationId?: string;
  onNewChat?: () => void;
  onSelectConversation?: (conv: StoredConversation) => void;
  onUserUpdate?: (updated: UserProfile) => void;
  children: React.ReactNode;
}

export function MainLayout({
  user,
  cartCount = 0,
  title,
  subtitle,
  rightPanel,
  conversations,
  activeConversationId,
  onNewChat,
  onSelectConversation,
  onUserUpdate,
  children,
}: MainLayoutProps) {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [cartDrawerOpen, setCartDrawerOpen] = useState(false);
  const [addressModalOpen, setAddressModalOpen] = useState(false);
  const [demoDaytime, setDemoDaytimeState] = useState(false);
  const isSandboxDemo = Boolean(user?.email.endsWith("@demo.twiggy.local"));

  useEffect(() => {
    setDemoDaytimeState(getDemoDaytime());
  }, []);

  function toggleDemoDaytime() {
    const next = !demoDaytime;
    setDemoDaytime(next);
    setDemoDaytimeState(next);
    if (typeof window !== "undefined") {
      window.location.reload();
    }
  }

  return (
    <div className="flex h-screen w-full overflow-hidden bg-canvas">
      {/* Desktop Left Sidebar */}
      <div className="hidden lg:flex">
        <Sidebar
          user={user}
          conversations={conversations}
          activeConversationId={activeConversationId}
          onNewChat={onNewChat}
          onSelectConversation={onSelectConversation}
        />
      </div>

      {/* Tablet/Mobile Slide-Over Sidebar */}
      {sidebarOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-ink/30 backdrop-blur-[1px]"
            onClick={() => setSidebarOpen(false)}
          />
          <div className="relative z-10 h-full shadow-float">
            <Sidebar
              user={user}
              conversations={conversations}
              activeConversationId={activeConversationId}
              onNewChat={onNewChat}
              onSelectConversation={onSelectConversation}
              onCloseMobile={() => setSidebarOpen(false)}
            />
          </div>
        </div>
      )}

      {/* Centre Content Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Compact Top Bar for Tablet/Mobile & Contextual Header */}
        <header className="flex h-14 shrink-0 items-center justify-between border-b border-surface-border bg-white/90 px-4 backdrop-blur lg:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open navigation menu"
              className="rounded-lg p-1.5 text-ink hover:bg-surface-subtle lg:hidden"
            >
              <IconMenu className="h-5 w-5" />
            </button>
            <div className="flex items-center gap-2 lg:hidden">
              <BrandMark className="h-7 w-7" />
            </div>
            <div className="min-w-0">
              <h1 className="truncate text-sm font-bold text-ink">{title || "Twiggy Genie"}</h1>
              {subtitle && (
                <p className="hidden truncate text-[11px] text-ink-secondary sm:block">
                  {subtitle}
                </p>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2">
            {user && (
              <>
                <button
                  type="button"
                  onClick={() => setAddressModalOpen(true)}
                  title={`${user.city} — ${user.address || "Set delivery address"}`}
                  className="inline-flex max-w-[180px] items-center gap-1 rounded-full border border-surface-border bg-canvas px-2.5 py-1 text-[11px] font-semibold text-ink transition hover:border-brand/50 hover:bg-brand-soft/40 sm:max-w-[240px]"
                >
                  <IconMapPin className="h-3.5 w-3.5 shrink-0 text-brand" />
                  <span className="truncate">{user.city}</span>
                  {user.address && (
                    <span className="hidden truncate font-normal text-ink-secondary md:inline">
                      · {user.address}
                    </span>
                  )}
                  <IconChevronDown className="h-3 w-3 shrink-0 text-ink-secondary" />
                </button>
                {isSandboxDemo && (
                  <button
                    type="button"
                    onClick={toggleDemoDaytime}
                    title="Demo accounts only: simulate 1:00 PM IST to test ordering after 11 PM IST"
                    className={`hidden items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide transition sm:inline-flex ${
                      demoDaytime
                        ? "border-brand bg-brand text-white"
                        : "border-accent/40 bg-accent-soft text-accent hover:bg-accent hover:text-white"
                    }`}
                  >
                    <IconClock className="h-3 w-3" />
                    {demoDaytime ? "Sim 1 PM IST" : "Sandbox"}
                  </button>
                )}
                {!isSandboxDemo && user.is_eval && (
                  <span
                    title="Isolated sandbox account — orders are simulated"
                    className="hidden rounded-full border border-accent/40 bg-accent-soft px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-accent sm:inline-flex"
                  >
                    Sandbox
                  </span>
                )}
                <span className="hidden rounded-full bg-brand-soft px-2.5 py-1 text-[11px] font-semibold capitalize text-brand sm:inline-flex">
                  {user.diet}
                </span>
              </>
            )}
            {rightPanel && (
              <button
                type="button"
                onClick={() => setCartDrawerOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-xl bg-brand px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-brand-hover xl:hidden"
              >
                <IconCart className="h-3.5 w-3.5" />
                <span>Cart</span>
                {cartCount > 0 && (
                  <span className="rounded-full bg-accent px-1.5 py-0.5 text-[10px] font-bold text-white">
                    {cartCount}
                  </span>
                )}
              </button>
            )}
          </div>
        </header>

        {/* Main Workspace Body */}
        <div className="flex-1 overflow-y-auto pb-16 md:pb-0">{children}</div>
      </div>

      {/* Desktop Persistent Right Cart Panel */}
      {rightPanel && (
        <div className="hidden h-full w-[328px] shrink-0 flex-col border-l border-surface-border bg-white xl:flex">
          {rightPanel}
        </div>
      )}

      {/* Tablet / Mobile Cart Drawer */}
      {rightPanel && cartDrawerOpen && (
        <div className="fixed inset-0 z-50 flex justify-end xl:hidden">
          <div
            className="fixed inset-0 bg-ink/30 backdrop-blur-[1px]"
            onClick={() => setCartDrawerOpen(false)}
          />
          <div className="relative z-10 flex h-full w-full max-w-[360px] flex-col bg-white shadow-float">
            <div className="flex items-center justify-between border-b border-surface-border px-4 py-3">
              <span className="text-sm font-bold text-ink">Your Cart</span>
              <button
                type="button"
                onClick={() => setCartDrawerOpen(false)}
                aria-label="Close cart drawer"
                className="rounded-lg p-1 text-ink-secondary hover:bg-surface-subtle"
              >
                <IconX className="h-4 w-4" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto">{rightPanel}</div>
          </div>
        </div>
      )}

      <MobileBottomNav
        cartCount={cartCount}
        onOpenCart={rightPanel ? () => setCartDrawerOpen(true) : undefined}
      />

      {user && (
        <AddressPickerModal
          open={addressModalOpen}
          user={user}
          onClose={() => setAddressModalOpen(false)}
          onUpdated={(updated) => onUserUpdate?.(updated)}
        />
      )}
    </div>
  );
}
