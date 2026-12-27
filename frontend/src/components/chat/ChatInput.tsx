"use client";

import { useEffect, useRef, useState } from "react";
import { IconMic, IconSend } from "@/components/ui/Icons";

interface SpeechRecognitionLike {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: ((ev: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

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
  const [listening, setListening] = useState(false);
  const [voiceNote, setVoiceNote] = useState<string | null>(null);
  const recRef = useRef<SpeechRecognitionLike | null>(null);

  useEffect(() => {
    return () => {
      try {
        recRef.current?.stop();
      } catch {
        // ignore cleanup errors
      }
    };
  }, []);

  function toggleVoice() {
    if (listening && recRef.current) {
      recRef.current.stop();
      setListening(false);
      return;
    }
    const w = typeof window !== "undefined" ? (window as unknown as Record<string, unknown>) : null;
    const Ctor = (w?.SpeechRecognition || w?.webkitSpeechRecognition) as
      | (new () => SpeechRecognitionLike)
      | undefined;
    if (!Ctor) {
      setVoiceNote("Voice input requires Chrome, Edge, or Safari with Speech Recognition.");
      return;
    }

    try {
      setVoiceNote(null);
      const rec = new Ctor();
      rec.lang = "en-IN";
      rec.interimResults = true;
      rec.continuous = false;
      rec.onresult = (ev) => {
        const parts: string[] = [];
        for (let i = 0; i < ev.results.length; i += 1) {
          parts.push(ev.results[i][0].transcript);
        }
        onChange(parts.join(" ").trim());
      };
      rec.onerror = (ev) => {
        setListening(false);
        setVoiceNote(
          ev.error === "not-allowed"
            ? "Microphone permission was denied."
            : `Voice error: ${ev.error}`
        );
      };
      rec.onend = () => {
        setListening(false);
      };
      recRef.current = rec;
      rec.start();
      setListening(true);
    } catch {
      setListening(false);
      setVoiceNote("Could not start microphone capture.");
    }
  }

  function handleFormSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!value.trim() || disabled || sending) return;
    if (listening && recRef.current) {
      recRef.current.stop();
      setListening(false);
    }
    setVoiceNote(null);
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
          placeholder={
            listening
              ? "Listening (English / Hinglish)… speak now"
              : "Ask Genie for a meal, cuisine, spice level, or budget (English or Hinglish)…"
          }
          className="min-w-0 flex-1 bg-transparent px-2 text-sm text-ink placeholder:text-ink-secondary focus:outline-none disabled:opacity-50"
        />
        <button
          type="button"
          onClick={toggleVoice}
          disabled={disabled || sending}
          aria-label={listening ? "Stop voice input" : "Start voice input"}
          title={listening ? "Stop listening" : "Voice order (en-IN / Hinglish)"}
          className={`inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border transition disabled:opacity-40 ${
            listening
              ? "animate-pulse border-accent bg-accent text-white"
              : "border-surface-border bg-white text-ink-secondary hover:border-brand/40 hover:text-brand"
          }`}
        >
          <IconMic className="h-4 w-4" />
        </button>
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
      {voiceNote ? (
        <p className="mx-auto mt-1.5 max-w-3xl text-center text-[10px] font-medium text-accent">
          {voiceNote}
        </p>
      ) : (
        <p className="mx-auto mt-1.5 max-w-3xl text-center text-[10px] text-ink-subtle">
          Type or speak (en-IN) — Genie validates every item against your diet, allergens, budget, and IST open hours before adding to cart.
        </p>
      )}
    </div>
  );
}
