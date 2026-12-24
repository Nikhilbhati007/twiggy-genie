"use client";

import { CuisineArtwork } from "@/components/ui/Icons";

interface FoodImageProps {
  cuisine?: string | null;
  alt: string;
  src?: string | null;
  compact?: boolean;
}

/**
 * Displays a real image URL when provided by backend data; otherwise renders
 * the offline geometric CuisineArtwork emblem (zero broken external URLs).
 */
export function FoodImage({ cuisine, alt, src, compact = false }: FoodImageProps) {
  if (src) {
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img
        src={src}
        alt={alt}
        className={
          compact
            ? "h-12 w-12 shrink-0 rounded-xl object-cover"
            : "h-28 w-full rounded-[14px] object-cover"
        }
      />
    );
  }
  return <CuisineArtwork cuisine={cuisine} compact={compact} />;
}
