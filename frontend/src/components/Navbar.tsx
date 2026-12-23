"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { logout, UserProfile } from "@/lib/api";

export function Navbar({ user }: { user: UserProfile | null }) {
  const pathname = usePathname();
  const router = useRouter();

  async function handleLogout() {
    await logout();
    router.push("/auth");
  }

  const navLink = (href: string, label: string) => {
    const active = pathname === href;
    return (
      <Link
        href={href}
        className={`rounded-lg px-3 py-1.5 text-sm font-medium transition ${
          active
            ? "bg-orange-600 text-white"
            : "text-zinc-700 hover:bg-orange-100/70 hover:text-orange-900"
        }`}
      >
        {label}
      </Link>
    );
  };

  return (
    <header className="sticky top-0 z-20 border-b border-zinc-200 bg-white/95 backdrop-blur">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
        <div className="flex items-center gap-6">
          <Link href="/" className="flex items-center gap-2 font-bold text-zinc-900">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-orange-600 text-sm text-white">
              TG
            </span>
            <span>Twiggy Genie</span>
          </Link>
          {user && (
            <nav className="flex items-center gap-1">
              {navLink("/", "Chat & Cart")}
              {navLink("/orders", "Orders")}
              {navLink("/profile", "Profile")}
            </nav>
          )}
        </div>

        <div className="flex items-center gap-3">
          {user ? (
            <>
              <div className="hidden text-right text-xs text-zinc-500 sm:block">
                <div className="font-medium text-zinc-800">{user.email}</div>
                <div>
                  {user.city} · {user.diet}
                  {user.allergens.length > 0 ? ` · no ${user.allergens.join(", ")}` : ""}
                </div>
              </div>
              <button
                onClick={handleLogout}
                className="rounded-lg border border-zinc-300 px-3 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-100"
              >
                Log out
              </button>
            </>
          ) : (
            navLink("/auth", "Sign in")
          )}
        </div>
      </div>
    </header>
  );
}
