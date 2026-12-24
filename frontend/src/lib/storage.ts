import type { ToolTraceStep } from "@/lib/api";

export interface StoredChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  trace?: ToolTraceStep[];
  metrics?: { tool_calls: number; latency_ms: number; cost_usd: number };
}

export interface StoredConversation {
  id: string;
  title: string;
  updatedAt: string;
  messages: StoredChatMessage[];
}

export interface SavedAddress {
  id: string;
  label: string;
  city: string;
  address: string;
}

export const CITY_LOCALITIES: Record<string, string[]> = {
  Bengaluru: [
    "Indiranagar, 100 Feet Road",
    "Koramangala 4th Block",
    "HSR Layout Sector 2",
    "MG Road",
    "Jayanagar 4th Block",
    "Whitefield Main Road",
    "Malleshwaram 8th Cross",
    "JP Nagar 6th Phase",
  ],
  Chennai: [
    "T. Nagar, Pondy Bazaar",
    "Adyar, Sardar Patel Road",
    "Anna Nagar 2nd Avenue",
    "Velachery Main Road",
    "Mylapore, Luz Corner",
    "Nungambakkam High Road",
  ],
  Delhi: [
    "Connaught Place",
    "Hauz Khas Village",
    "Saket, District Centre",
    "Karol Bagh, Ajmal Khan Road",
    "Lajpat Nagar Central Market",
    "Rajouri Garden",
  ],
  Hyderabad: [
    "Banjara Hills Road No. 12",
    "Jubilee Hills Road No. 36",
    "Hitech City, Madhapur",
    "Gachibowli",
    "Begumpet",
    "Kondapur",
  ],
  Mumbai: [
    "Bandra West, Pali Hill",
    "Andheri West, Lokhandwala",
    "Powai, Hiranandani Gardens",
    "Lower Parel",
    "Colaba Causeway",
    "Juhu Tara Road",
  ],
  Pune: [
    "Koregaon Park",
    "Viman Nagar",
    "Baner Main Road",
    "Kothrud",
    "Shivajinagar, FC Road",
    "Hinjawadi Phase 1",
  ],
};

const FAV_PREFIX = "twiggy_favs_";
const CONV_PREFIX = "twiggy_convs_";
const ADDR_PREFIX = "twiggy_addrs_";

export function loadSavedAddresses(userEmail?: string): SavedAddress[] {
  if (typeof window === "undefined" || !userEmail) return [];
  try {
    const raw = localStorage.getItem(`${ADDR_PREFIX}${userEmail}`);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function saveUserAddress(
  userEmail: string,
  entry: Omit<SavedAddress, "id"> & { id?: string }
): SavedAddress[] {
  const existing = loadSavedAddresses(userEmail);
  const normalizedAddr = entry.address.trim();
  const normalizedCity = entry.city.trim();
  const dupIdx = existing.findIndex(
    (a) =>
      a.id === entry.id ||
      (a.city.toLowerCase() === normalizedCity.toLowerCase() &&
        a.address.toLowerCase() === normalizedAddr.toLowerCase())
  );
  const record: SavedAddress = {
    id: entry.id || (dupIdx >= 0 ? existing[dupIdx].id : `addr_${Date.now().toString(36)}`),
    label: entry.label.trim() || "Other",
    city: normalizedCity,
    address: normalizedAddr,
  };
  const next = [record, ...existing.filter((_, idx) => idx !== dupIdx)].slice(0, 10);
  if (typeof window !== "undefined") {
    localStorage.setItem(`${ADDR_PREFIX}${userEmail}`, JSON.stringify(next));
  }
  return next;
}

export function removeSavedAddress(userEmail: string, addrId: string): SavedAddress[] {
  const updated = loadSavedAddresses(userEmail).filter((a) => a.id !== addrId);
  if (typeof window !== "undefined") {
    localStorage.setItem(`${ADDR_PREFIX}${userEmail}`, JSON.stringify(updated));
  }
  return updated;
}

export function loadFavourites(userEmail?: string): string[] {
  if (typeof window === "undefined" || !userEmail) return [];
  try {
    const raw = localStorage.getItem(`${FAV_PREFIX}${userEmail}`);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function toggleFavourite(userEmail: string, restaurantId: string): string[] {
  const current = loadFavourites(userEmail);
  const next = current.includes(restaurantId)
    ? current.filter((id) => id !== restaurantId)
    : [restaurantId, ...current];
  if (typeof window !== "undefined") {
    localStorage.setItem(`${FAV_PREFIX}${userEmail}`, JSON.stringify(next));
  }
  return next;
}

export function loadConversations(userEmail?: string): StoredConversation[] {
  if (typeof window === "undefined" || !userEmail) return [];
  try {
    const raw = localStorage.getItem(`${CONV_PREFIX}${userEmail}`);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function saveConversation(userEmail: string, conv: StoredConversation): StoredConversation[] {
  const list = loadConversations(userEmail).filter((c) => c.id !== conv.id);
  const updated = [conv, ...list].slice(0, 12);
  if (typeof window !== "undefined") {
    localStorage.setItem(`${CONV_PREFIX}${userEmail}`, JSON.stringify(updated));
  }
  return updated;
}

export function removeConversation(userEmail: string, convId: string): StoredConversation[] {
  const updated = loadConversations(userEmail).filter((c) => c.id !== convId);
  if (typeof window !== "undefined") {
    localStorage.setItem(`${CONV_PREFIX}${userEmail}`, JSON.stringify(updated));
  }
  return updated;
}
