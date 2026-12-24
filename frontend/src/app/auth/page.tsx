"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { BrandMark, IconShield, IconSpark } from "@/components/ui/Icons";
import { CANONICAL_ALLERGENS, CITIES, DIETS, login, signup, startDemoSession } from "@/lib/api";
import { CITY_LOCALITIES } from "@/lib/storage";

export default function AuthPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [city, setCity] = useState<string>("Bengaluru");
  const [address, setAddress] = useState("100 Feet Road, Indiranagar");
  const [diet, setDiet] = useState<string>("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [budget, setBudget] = useState<string>("500");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [demoLoading, setDemoLoading] = useState(false);

  async function handleDemo() {
    setError(null);
    setDemoLoading(true);
    try {
      await startDemoSession();
      router.push("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start demo session");
    } finally {
      setDemoLoading(false);
    }
  }

  function toggleAllergen(item: string) {
    setAllergens((prev) =>
      prev.includes(item) ? prev.filter((a) => a !== item) : [...prev, item]
    );
  }

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      if (mode === "login") {
        await login(email, password);
      } else {
        await signup({
          email,
          password,
          city,
          address,
          diet,
          allergens,
          budget: budget ? Number(budget) : null,
        });
      }
      router.push("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="grid min-h-screen grid-cols-1 bg-canvas lg:grid-cols-2">
      {/* Brand showcase panel */}
      <div className="hidden flex-col justify-between bg-brand p-12 text-white lg:flex">
        <div className="flex items-center gap-3">
          <BrandMark className="h-10 w-10" />
          <div>
            <div className="text-lg font-bold tracking-tight">Twiggy Genie</div>
            <div className="text-xs text-brand-soft/80">Your Food. Your AI. Your Order.</div>
          </div>
        </div>

        <div className="max-w-md space-y-6">
          <h1 className="text-4xl font-bold leading-tight tracking-tight">
            Order food in plain language, backed by strict safety checks.
          </h1>
          <p className="text-sm leading-relaxed text-brand-soft/90">
            Genie searches menus, manages your cart, and prepares previews through MCP tools — while
            code guarantees your diet, allergen, budget, and confirmation rules are never bypassed.
          </p>
          <div className="space-y-3 pt-2 text-xs text-brand-soft">
            {[
              "Diet & allergen blocking enforced server-side on every action",
              "Transparent MCP tool execution timeline in real time",
              "Two-step confirmation above ₹2,000 & race-safe order placement",
            ].map((item) => (
              <div key={item} className="flex items-center gap-2.5">
                <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-white/15 text-accent">
                  <IconShield className="h-3 w-3" />
                </span>
                <span>{item}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="text-xs text-brand-soft/70">
          Model Context Protocol · Streamable HTTP · Deterministic Commerce Policy
        </div>
      </div>

      {/* Form panel */}
      <div className="flex items-center justify-center px-4 py-12">
        <div className="w-full max-w-md rounded-panel border border-surface-border bg-white p-7 shadow-panel">
          <div className="mb-6 flex items-center gap-3 lg:hidden">
            <BrandMark className="h-10 w-10" />
            <div>
              <h1 className="text-xl font-bold text-brand">Twiggy Genie</h1>
              <p className="text-xs text-ink-secondary">Your Food. Your AI. Your Order.</p>
            </div>
          </div>

          <h2 className="text-lg font-bold text-ink">
            {mode === "login" ? "Welcome back" : "Create your account"}
          </h2>
          <p className="mt-1 text-xs text-ink-secondary">
            {mode === "login"
              ? "Sign in to chat with Genie and access your live cart."
              : "Set your dietary and delivery preferences to get started."}
          </p>

          <div className="my-5 grid grid-cols-2 rounded-xl bg-surface-subtle p-1">
            <button
              type="button"
              onClick={() => setMode("login")}
              className={`rounded-lg py-1.5 text-sm font-semibold transition ${
                mode === "login" ? "bg-white text-brand shadow-sm" : "text-ink-secondary"
              }`}
            >
              Log in
            </button>
            <button
              type="button"
              onClick={() => setMode("signup")}
              className={`rounded-lg py-1.5 text-sm font-semibold transition ${
                mode === "signup" ? "bg-white text-brand shadow-sm" : "text-ink-secondary"
              }`}
            >
              Sign up
            </button>
          </div>

          <form onSubmit={onSubmit} className="space-y-4">
            <div>
              <label htmlFor="auth-email" className="mb-1 block text-xs font-semibold text-ink">
                Email
              </label>
              <input
                id="auth-email"
                name="email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full rounded-xl border border-surface-border bg-canvas px-3 py-2 text-sm focus:border-brand focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="auth-password" className="mb-1 block text-xs font-semibold text-ink">
                Password
              </label>
              <input
                id="auth-password"
                name="password"
                type="password"
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                required
                minLength={6}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="At least 6 characters"
                className="w-full rounded-xl border border-surface-border bg-canvas px-3 py-2 text-sm focus:border-brand focus:outline-none"
              />
            </div>

            {mode === "signup" && (
              <>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label htmlFor="auth-city" className="mb-1 block text-xs font-semibold text-ink">
                      City
                    </label>
                    <select
                      id="auth-city"
                      name="city"
                      value={city}
                      onChange={(e) => setCity(e.target.value)}
                      className="w-full rounded-xl border border-surface-border bg-canvas px-3 py-2 text-sm"
                    >
                      {CITIES.map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label htmlFor="auth-diet" className="mb-1 block text-xs font-semibold text-ink">
                      Diet
                    </label>
                    <select
                      id="auth-diet"
                      name="diet"
                      value={diet}
                      onChange={(e) => setDiet(e.target.value)}
                      className="w-full rounded-xl border border-surface-border bg-canvas px-3 py-2 text-sm capitalize"
                    >
                      {DIETS.map((d) => (
                        <option key={d} value={d}>
                          {d}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div>
                  <label htmlFor="auth-address" className="mb-1 block text-xs font-semibold text-ink">
                    Delivery Address
                  </label>
                  <input
                    id="auth-address"
                    name="address"
                    type="text"
                    required
                    value={address}
                    onChange={(e) => setAddress(e.target.value)}
                    placeholder="Street, flat, or landmark"
                    className="w-full rounded-xl border border-surface-border bg-canvas px-3 py-2 text-sm focus:border-brand focus:outline-none"
                  />
                  {(CITY_LOCALITIES[city] || []).length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {(CITY_LOCALITIES[city] || []).slice(0, 5).map((loc) => (
                        <button
                          type="button"
                          key={loc}
                          onClick={() => setAddress(loc)}
                          className={`rounded-full border px-2 py-0.5 text-[10px] font-medium transition ${
                            address === loc
                              ? "border-brand bg-brand text-white"
                              : "border-surface-border bg-white text-ink-secondary hover:border-brand/40"
                          }`}
                        >
                          {loc}
                        </button>
                      ))}
                    </div>
                  )}
                </div>

                <div>
                  <label htmlFor="auth-budget" className="mb-1 block text-xs font-semibold text-ink">
                    Default Budget (₹, optional)
                  </label>
                  <input
                    id="auth-budget"
                    name="budget"
                    type="number"
                    min={1}
                    value={budget}
                    onChange={(e) => setBudget(e.target.value)}
                    className="w-full rounded-xl border border-surface-border bg-canvas px-3 py-2 text-sm"
                  />
                </div>

                <div>
                  <span className="mb-1.5 block text-xs font-semibold text-ink">Allergens</span>
                  <div className="flex flex-wrap gap-1.5">
                    {CANONICAL_ALLERGENS.map((item) => {
                      const active = allergens.includes(item);
                      return (
                        <button
                          type="button"
                          key={item}
                          onClick={() => toggleAllergen(item)}
                          className={`rounded-full border px-2.5 py-1 text-xs font-medium transition ${
                            active
                              ? "border-red-400 bg-red-50 text-red-700"
                              : "border-surface-border bg-canvas text-ink-secondary hover:border-brand/40"
                          }`}
                        >
                          {item}
                        </button>
                      );
                    })}
                  </div>
                </div>
              </>
            )}

            {error && (
              <div className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading || demoLoading}
              className="w-full rounded-xl bg-brand py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-hover disabled:opacity-50"
            >
              {loading ? "Please wait…" : mode === "login" ? "Log in" : "Create Account"}
            </button>
          </form>

          <div className="mt-4 border-t border-surface-border pt-4">
            <button
              type="button"
              onClick={handleDemo}
              disabled={loading || demoLoading}
              className="flex w-full items-center justify-center gap-2 rounded-xl border border-accent/50 bg-accent-soft/70 py-2.5 text-xs font-semibold text-ink transition hover:bg-accent-soft disabled:opacity-50"
            >
              <IconSpark className="h-3.5 w-3.5 text-accent" />
              {demoLoading ? "Starting sandbox…" : "Try Live Demo (No Signup)"}
            </button>
            <p className="mt-1.5 text-center text-[10px] text-ink-secondary">
              Opens an isolated sandbox account (veg, peanut-free, ₹600 budget) with simulated orders.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
