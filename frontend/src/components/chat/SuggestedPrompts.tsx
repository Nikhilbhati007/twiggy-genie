"use client";

import { IconSpark } from "@/components/ui/Icons";

const PROMPTS = [
  { label: "Find spicy vegetarian food under ₹300", tag: "Spicy · Budget" },
  { label: "Show highly rated restaurants nearby", tag: "Top rated" },
  { label: "Find Jain-friendly meals", tag: "Dietary safe" },
  { label: "Find something healthy", tag: "Light" },
  { label: "Reorder my usual meal", tag: "Usual" },
];

export function SuggestedPrompts({
  onSelect,
  disabled = false,
}: {
  onSelect: (prompt: string) => void;
  disabled?: boolean;
}) {
  return (
    <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
      {PROMPTS.map((item) => (
        <button
          key={item.label}
          type="button"
          onClick={() => onSelect(item.label)}
          disabled={disabled}
          className="group flex flex-col items-start rounded-card border border-surface-border bg-white p-3.5 text-left shadow-card transition hover:-translate-y-0.5 hover:border-brand/40 hover:bg-brand-soft/30 disabled:opacity-50"
        >
          <span className="inline-flex items-center gap-1 rounded-full bg-brand-soft px-2 py-0.5 text-[10px] font-semibold text-brand">
            <IconSpark className="h-2.5 w-2.5 text-accent" />
            {item.tag}
          </span>
          <span className="mt-2 text-xs font-semibold leading-snug text-ink group-hover:text-brand">
            {item.label}
          </span>
        </button>
      ))}
    </div>
  );
}
