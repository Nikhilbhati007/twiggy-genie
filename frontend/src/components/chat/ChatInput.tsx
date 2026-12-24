"use client";

import { IconSend } from "@/components/ui/Icons";

interface ChatInputProps {
  value: string;
  onChange: (val: string) => void;
  onSubmit: (text: string) => void;
  disabled?: boolean;
  sending?: boolean;
}

export function ChatInput({
  value,
  onChange,
  onSubmit,
  disabled = false,
  sending = false,
}: ChatInputProps) {
  function handleFormSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!value.trim() || disabled || sending) return;
    onSubmit(value);
  }

  return (
    <div className="shrink-0 border-t border-surface-border bg-white/95 px-4 py-3 backdrop-blur lg:px-6">
      <form
        onSubmit={handleFormSubmit}
        className="mx-auto flex max-w-3xl items-center gap-2 rounded-2xl border border-surface-border bg-canvas px-2.5 py-2 shadow-card transition focus-within:border-brand focus-within:ring-2 focus-within:ring-brand/10"
      >
        <label htmlFor="genie-chat-input" className="sr-only">
          Message Twiggy Genie
        </label>
        <input
          id="genie-chat-input"
          name="message"
          type="text"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          disabled={disabled}
          placeholder="Ask Genie for a meal, cuisine, spice level, or budget (English or Hinglish)…"
          className="min-w-0 flex-1 bg-transparent px-2 text-sm text-ink placeholder:text-ink-secondary focus:outline-none disabled:opacity-50"
        />
        <button
          type="submit"
          disabled={disabled || sending || !value.trim()}
          aria-label="Send message"
          className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-brand px-3.5 text-xs font-semibold text-white transition hover:bg-brand-hover disabled:opacity-40"
        >
          <span className="hidden sm:inline">{sending ? "Thinking…" : "Send"}</span>
          <IconSend className="h-3.5 w-3.5" />
        </button>
      </form>
      <p className="mx-auto mt-1.5 max-w-3xl text-center text-[10px] text-ink-subtle">
        Genie validates every item against your diet, allergens, budget, and IST open hours before adding to cart.
      </p>
    </div>
  );
}
