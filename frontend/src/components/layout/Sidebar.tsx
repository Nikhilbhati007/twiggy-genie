"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BrandMark,
  IconActivity,
  IconChat,
  IconCompass,
  IconHeart,
  IconLogout,
  IconPlus,
  IconReceipt,
  IconSettings,
  IconUser,
  IconUsers,
  IconX,
} from "@/components/ui/Icons";
import { logout, UserProfile } from "@/lib/api";
import type { StoredConversation } from "@/lib/storage";

interface SidebarProps {
  user: UserProfile | null;
  conversations?: StoredConversation[];
  activeConversationId?: string;
  onNewChat?: () => void;
  onSelectConversation?: (conv: StoredConversation) => void;
  onCloseMobile?: () => void;
}

export function Sidebar({
  user,
  conversations = [],
  activeConversationId,
  onNewChat,
  onSelectConversation,
  onCloseMobile,
}: SidebarProps) {
  const pathname = usePathname();
  const router = useRouter();

  async function handleLogout() {
    await logout();
    router.push("/auth");
  }

  function handleNewChatClick() {
    if (onNewChat) {
      onNewChat();
    } else {
      router.push("/");
    }
    onCloseMobile?.();
  }

  const navItem = (href: string, label: string, icon: React.ReactNode, matchExact = false) => {
    const active = matchExact ? pathname === href : pathname.startsWith(href);
    return (
      <Link
        href={href}
        onClick={() => onCloseMobile?.()}
        className={`flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm font-medium transition ${
          active
            ? "bg-brand-soft text-brand"
            : "text-ink/80 hover:bg-surface-subtle hover:text-ink"
        }`}
      >
        {icon}
        <span className="truncate">{label}</span>
      </Link>
    );
  };

  return (
    <aside className="flex h-full w-[228px] shrink-0 flex-col border-r border-surface-border bg-white">
      {/* Brand header */}
      <div className="flex items-start justify-between px-4 pt-5 pb-4">
        <Link href="/" onClick={() => onCloseMobile?.()} className="flex items-center gap-2.5">
          <BrandMark className="h-9 w-9 shrink-0" />
          <div className="min-w-0">
            <div className="truncate text-[15px] font-bold tracking-tight text-brand">
              Twiggy Genie
            </div>
            <div className="truncate text-[10px] font-medium text-ink-secondary">
              Your Food. Your AI. Your Order.
            </div>
          </div>
        </Link>
        {onCloseMobile && (
          <button
            type="button"
            onClick={onCloseMobile}
            aria-label="Close navigation"
            className="rounded-lg p-1 text-ink-secondary hover:bg-surface-subtle lg:hidden"
          >
            <IconX className="h-4 w-4" />
          </button>
        )}
      </div>

      {/* Primary New Chat CTA */}
      <div className="px-3 pb-3">
        <button
          type="button"
          onClick={handleNewChatClick}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-brand px-3 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-hover"
        >
          <IconPlus className="h-4 w-4" />
          New Chat
        </button>
      </div>

      {/* Main Navigation */}
      <nav className="flex-1 space-y-5 overflow-y-auto px-3 pb-4">
        <div className="space-y-1">
          {navItem("/", "Chat", <IconChat />, true)}
          {navItem("/explore", "Explore Restaurants", <IconCompass />)}
          {navItem("/orders", "Your Orders", <IconReceipt />)}
          {navItem("/group", "Group Order", <IconUsers />)}
          {navItem("/favourites", "Favourites", <IconHeart />)}
        </div>

        {/* Recent Conversations (Real stored local sessions only) */}
        {conversations.length > 0 && (
          <div className="space-y-1.5">
            <div className="px-3 text-[10px] font-semibold uppercase tracking-wider text-ink-secondary">
              Recent Conversations
            </div>
            <div className="space-y-0.5">
              {conversations.slice(0, 5).map((conv) => {
                const isActive = pathname === "/" && activeConversationId === conv.id;
                return (
                  <button
                    key={conv.id}
                    type="button"
                    onClick={() => {
                      if (onSelectConversation) {
                        onSelectConversation(conv);
                      } else {
                        router.push("/");
                      }
                      onCloseMobile?.();
                    }}
                    className={`flex w-full items-center gap-2 rounded-lg px-3 py-1.5 text-left text-xs transition ${
                      isActive
                        ? "bg-surface-subtle font-semibold text-ink"
                        : "text-ink-secondary hover:bg-surface-subtle hover:text-ink"
                    }`}
                  >
                    <IconChat className="h-3.5 w-3.5 shrink-0 opacity-70" />
                    <span className="truncate">{conv.title}</span>
                  </button>
                );
              })}
            </div>
          </div>
        )}

        <div className="space-y-1 border-t border-surface-border pt-4">
          {navItem("/monitoring", "Monitoring", <IconActivity />)}
          {navItem("/profile", "Profile & Preferences", <IconUser />)}
          {navItem("/profile#settings", "Settings", <IconSettings />)}
        </div>
      </nav>

      {/* Account footer */}
      {user && (
        <div className="border-t border-surface-border p-3">
          <div className="mb-2 rounded-xl bg-canvas px-3 py-2">
            <div className="truncate text-xs font-semibold text-ink">{user.email}</div>
            <div className="truncate text-[11px] text-ink-secondary">
              {user.city} · <span className="capitalize">{user.diet}</span>
              {user.allergens.length > 0 ? ` · no ${user.allergens.join(", ")}` : ""}
            </div>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            className="flex w-full items-center justify-center gap-2 rounded-xl border border-surface-border px-3 py-1.5 text-xs font-medium text-ink-secondary transition hover:bg-surface-subtle hover:text-ink"
          >
            <IconLogout className="h-3.5 w-3.5" />
            Log out
          </button>
        </div>
      )}
    </aside>
  );
}

export function MobileBottomNav({
  cartCount = 0,
  onOpenCart,
}: {
  cartCount?: number;
  onOpenCart?: () => void;
}) {
  const pathname = usePathname();
  const linkCls = (active: boolean) =>
    `flex flex-1 flex-col items-center gap-0.5 py-2 text-[10px] font-medium transition ${
      active ? "text-brand" : "text-ink-secondary"
    }`;

  return (
    <nav className="fixed inset-x-0 bottom-0 z-30 flex items-center border-t border-surface-border bg-white/95 backdrop-blur md:hidden">
      <Link href="/" className={linkCls(pathname === "/")}>
        <IconChat className="h-5 w-5" />
        <span>Chat</span>
      </Link>
      <Link href="/explore" className={linkCls(pathname.startsWith("/explore"))}>
        <IconCompass className="h-5 w-5" />
        <span>Explore</span>
      </Link>
      <Link href="/orders" className={linkCls(pathname.startsWith("/orders"))}>
        <IconReceipt className="h-5 w-5" />
        <span>Orders</span>
      </Link>
      <Link href="/profile" className={linkCls(pathname.startsWith("/profile"))}>
        <IconUser className="h-5 w-5" />
        <span>Profile</span>
      </Link>
      {onOpenCart && (
        <button type="button" onClick={onOpenCart} className={linkCls(false)}>
          <span className="relative">
            <IconReceipt className="hidden" />
            <span className="inline-flex h-5 items-center justify-center rounded-full bg-brand px-2 text-[10px] font-bold text-white">
              Cart {cartCount > 0 ? `(${cartCount})` : ""}
            </span>
          </span>
          <span>Checkout</span>
        </button>
      )}
    </nav>
  );
}
