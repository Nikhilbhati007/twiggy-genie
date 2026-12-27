export const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"] as const;
export const DIETS = ["veg", "jain", "eggetarian", "nonveg"] as const;
export const CANONICAL_ALLERGENS = [
  "dairy",
  "egg",
  "gluten",
  "peanut",
  "shellfish",
  "soy",
  "tree_nut",
] as const;

export interface UserProfile {
  id: number;
  email: string;
  city: string;
  address: string;
  lat: number | null;
  lng: number | null;
  diet: string;
  allergens: string[];
  budget: number | null;
  is_eval: boolean;
}

export interface DishSummary {
  id: string;
  restaurant_id: string;
  name: string;
  veg_type: "veg" | "egg" | "nonveg" | string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  prep_minutes: number;
  rating: number;
  eta_minutes: number;
  allowed?: boolean;
  blocked_reason?: string | null;
  score?: number;
  match_reason?: string;
  exceeds_budget?: boolean;
}

export interface RestaurantSummary {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  rating: number;
  open_hours: string;
  is_open: boolean;
  is_open_now?: boolean;
  closed_reason?: string | null;
  exceeds_budget?: boolean;
  price_band: number;
  eta_minutes: number | null;
  dishes: DishSummary[];
}

export interface SearchRestaurantsResponse {
  city: string;
  count: number;
  restaurants: RestaurantSummary[];
  empty_reason?: "budget_too_low" | "closest_match" | "closed_now" | "no_matching_dish" | string | null;
  explanation?: string | null;
  alternatives?: RestaurantSummary[];
}

export interface CartItem {
  dish_id: string;
  name: string;
  unit_price: number;
  quantity: number;
  line_total: number;
  prep_minutes: number;
}

export interface CartView {
  restaurant_id: string | null;
  restaurant_name: string | null;
  version: number;
  items: CartItem[];
  total: number;
  eta_minutes: number | null;
  warnings: string[];
  needs_ack: string[];
}

export interface ToolTraceStep {
  step: number;
  tool: string;
  args: Record<string, unknown>;
  ok: boolean;
  summary: string;
  result: Record<string, unknown>;
  duration_ms?: number;
}

export interface PreviewOrder {
  ok: boolean;
  confirmation_id: string;
  expires_at: string;
  address: string;
  restaurant_id: string;
  restaurant_name: string;
  items: Array<{
    dish_id: string;
    name: string;
    unit_price: number;
    quantity: number;
    line_total: number;
  }>;
  total: number;
  eta_minutes: number;
  required_acknowledgements: string[];
  warnings: string[];
}

export interface OrderRecord {
  order_id: string;
  restaurant_id?: string;
  restaurant_name?: string | null;
  status: string;
  cancellable?: boolean;
  total: number;
  eta_minutes: number;
  address: string;
  placed_at: string;
  cancelled_at?: string | null;
  items?: Array<{
    dish_id: string;
    name: string;
    unit_price: number;
    quantity: number;
    line_total: number;
  }>;
}

export interface UsualRestaurant {
  restaurant_id: string;
  restaurant_name: string;
  city: string;
  cuisine: string;
  eta_minutes: number;
  score: number;
  safe_items: Array<{
    dish_id: string;
    name: string;
    price: number;
    quantity: number;
    times_ordered: number;
  }>;
  blocked_items: Array<{
    dish_id: string;
    name: string;
    blocked_reason: string | null;
  }>;
}

const TOKEN_KEY = "twiggy_token";
const DEMO_DAYTIME_KEY = "twiggy_demo_daytime";

export function getDemoDaytime(): boolean {
  if (typeof window === "undefined") return false;
  return sessionStorage.getItem(DEMO_DAYTIME_KEY) === "1";
}

export function setDemoDaytime(enabled: boolean): void {
  if (typeof window === "undefined") return;
  if (enabled) sessionStorage.setItem(DEMO_DAYTIME_KEY, "1");
  else sessionStorage.removeItem(DEMO_DAYTIME_KEY);
}

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg =
      typeof data?.detail === "string"
        ? data.detail
        : data?.detail?.reason || data?.detail?.message || `Request failed (${res.status})`;
    throw new Error(msg);
  }
  return data as T;
}

export async function signup(payload: {
  email: string;
  password: string;
  city: string;
  address: string;
  diet: string;
  allergens: string[];
  budget?: number | null;
}) {
  const res = await apiFetch<{ token: string; user: UserProfile }>("/auth/signup", {
    method: "POST",
    body: JSON.stringify({ ...payload, simulate_daytime: getDemoDaytime() }),
  });
  setStoredToken(res.token);
  return res;
}

export async function login(email: string, password: string) {
  const res = await apiFetch<{ token: string; user: UserProfile }>("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  setStoredToken(res.token);
  return res;
}

export async function startDemoSession() {
  const res = await apiFetch<{ token: string; user: UserProfile }>("/auth/demo", {
    method: "POST",
  });
  setStoredToken(res.token);
  return res;
}

export async function logout() {
  try {
    await apiFetch("/auth/logout", { method: "POST" });
  } finally {
    setStoredToken(null);
  }
}

export const getProfile = () => apiFetch<UserProfile>("/profile");

export const updateProfile = (payload: Partial<UserProfile>) =>
  apiFetch<UserProfile>("/profile", { method: "PUT", body: JSON.stringify(payload) });

export interface MetricsSummary {
  scope: "user" | "global";
  total_events_sampled: number;
  mcp_tools: {
    total_calls: number;
    ok: number;
    failed: number;
    error_rate_pct: number;
    avg_latency_ms: number;
    breakdown: Array<{
      tool: string;
      calls: number;
      ok: number;
      failed: number;
      error_rate_pct: number;
      avg_latency_ms: number;
    }>;
  };
  llm: {
    total_calls: number;
    failed: number;
    total_input_tokens: number;
    total_output_tokens: number;
    total_cost_usd: number;
    avg_latency_ms: number;
    breakdown: Array<{
      provider: string;
      model: string;
      calls: number;
      failed: number;
      input_tokens: number;
      output_tokens: number;
      cost_usd: number;
      avg_latency_ms: number;
    }>;
  };
  orders: {
    total_attempts: number;
    succeeded: number;
    failed: number;
    success_rate_pct: number;
  };
  recent_events: Array<{
    id: number;
    request_id: string;
    event_type: string;
    name: string;
    provider: string | null;
    model: string | null;
    ok: boolean;
    error_code: string | null;
    latency_ms: number;
    cost_usd: number;
    created_at: string;
  }>;
}

export const getMetricsSummary = () => apiFetch<MetricsSummary>("/metrics/summary");

export interface GroupOrderView {
  code: string;
  share_path: string;
  host_user_id: number;
  restaurant_id: string;
  restaurant_name: string;
  cuisine: string;
  open_hours: string;
  status: string;
  effective_diet: string;
  effective_allergens: string[];
  members: Array<{ id: number; name: string; diet: string; allergens: string[] }>;
  items: Array<{
    id: number;
    dish_id: string;
    name: string;
    unit_price: number;
    quantity: number;
    line_total: number;
    added_by: string;
    allowed: boolean;
    blocked_reason: string | null;
  }>;
  conflicts: string[];
  total: number;
  menu: DishSummary[];
}

export const createGroupOrder = (restaurant_id: string, host_name: string) =>
  apiFetch<GroupOrderView>("/groups", {
    method: "POST",
    body: JSON.stringify({ restaurant_id, host_name, simulate_daytime: getDemoDaytime() }),
  });

export async function getGroupOrder(code: string): Promise<GroupOrderView> {
  const qs = getDemoDaytime() ? "?simulate_daytime=true" : "";
  const res = await fetch(`${API_BASE}/groups/${encodeURIComponent(code)}${qs}`);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data?.detail || `Group not found (${res.status})`);
  return data as GroupOrderView;
}

export async function joinGroupOrder(
  code: string,
  payload: { name: string; diet: string; allergens: string[] }
): Promise<GroupOrderView> {
  const res = await fetch(`${API_BASE}/groups/${encodeURIComponent(code)}/join`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data?.detail || `Could not join group (${res.status})`);
  return data as GroupOrderView;
}

export async function addGroupOrderItem(
  code: string,
  payload: { dish_id: string; quantity: number; added_by: string }
): Promise<GroupOrderView> {
  const res = await fetch(`${API_BASE}/groups/${encodeURIComponent(code)}/items`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...payload, simulate_daytime: getDemoDaytime() }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data?.detail?.reason || data?.detail || `Could not add item (${res.status})`);
  }
  return data as GroupOrderView;
}

export const checkoutGroupOrder = (code: string) =>
  apiFetch<{ ok: boolean; group_code: string; cart: CartView }>(
    `/groups/${encodeURIComponent(code)}/checkout`,
    { method: "POST", body: JSON.stringify({ simulate_daytime: getDemoDaytime() }) }
  );

export const getRestaurants = (params?: {
  query?: string;
  cuisine?: string;
  veg?: boolean;
  max_price?: number;
  min_rating?: number;
  max_eta?: number;
  min_spice?: number;
}) => {
  const search = new URLSearchParams();
  if (params?.query) search.set("query", params.query);
  if (params?.cuisine) search.set("cuisine", params.cuisine);
  if (params?.veg) search.set("veg", "true");
  if (params?.max_price) search.set("max_price", String(params.max_price));
  if (params?.min_rating) search.set("min_rating", String(params.min_rating));
  if (params?.max_eta) search.set("max_eta", String(params.max_eta));
  if (params?.min_spice) search.set("min_spice", String(params.min_spice));
  if (getDemoDaytime()) search.set("simulate_daytime", "true");
  const qs = search.toString();
  return apiFetch<SearchRestaurantsResponse>(`/restaurants${qs ? `?${qs}` : ""}`);
};

export const getRestaurantMenu = (restaurantId: string) =>
  apiFetch<RestaurantSummary>(
    `/restaurants/${restaurantId}/menu${getDemoDaytime() ? "?simulate_daytime=true" : ""}`
  );

export const getCart = () =>
  apiFetch<CartView>(`/cart${getDemoDaytime() ? "?simulate_daytime=true" : ""}`);

export const mutateCartItem = (dish_id: string, quantity: number, mode: "add" | "set" = "set") =>
  apiFetch<CartView>("/cart/items", {
    method: "POST",
    body: JSON.stringify({ dish_id, quantity, mode, simulate_daytime: getDemoDaytime() }),
  });

export const previewOrderApi = () =>
  apiFetch<PreviewOrder>("/orders/preview", {
    method: "POST",
    body: JSON.stringify({ simulate_daytime: getDemoDaytime() }),
  });

export const placeOrderApi = (confirmation_id: string, acknowledgements: string[] = []) =>
  apiFetch<OrderRecord>("/orders", {
    method: "POST",
    body: JSON.stringify({
      confirmation_id,
      acknowledgements,
      simulate_daytime: getDemoDaytime(),
    }),
  });

export const listOrders = () => apiFetch<{ orders: OrderRecord[] }>("/orders");
export const trackOrder = (orderId: string) => apiFetch<OrderRecord>(`/orders/${orderId}`);
export const cancelOrder = (orderId: string) =>
  apiFetch<OrderRecord>(`/orders/${orderId}/cancel`, { method: "POST" });

export const getUsuals = () =>
  apiFetch<{ has_history: boolean; restaurants: UsualRestaurant[] }>("/orders/usuals");

export const addUsualToCart = (restaurant_id?: string) =>
  apiFetch<{
    ok: boolean;
    restaurant_name: string;
    cart: CartView;
    skipped_items: Array<{ name: string; blocked_reason?: string }>;
  }>("/orders/usuals/add", {
    method: "POST",
    body: JSON.stringify(restaurant_id ? { restaurant_id } : {}),
  });

export const saveSessionAllergens = (allergens: string[]) =>
  apiFetch<{ allergens: string[] }>("/chat/save-allergens", {
    method: "POST",
    body: JSON.stringify({ allergens }),
  });

export const resetChatSession = (session_id = "web") =>
  apiFetch<{ reset: boolean }>(`/chat/reset?session_id=${encodeURIComponent(session_id)}`, {
    method: "POST",
  });

export interface StreamCallbacks {
  onTrace?: (step: ToolTraceStep) => void;
  onCart?: (cart: CartView) => void;
  onPreview?: (preview: PreviewOrder) => void;
  onOrder?: (order: OrderRecord) => void;
  onAllergenOffer?: (allergens: string[]) => void;
  onMessage?: (payload: { reply: string; asked_clarification: boolean }) => void;
  onDone?: (metrics: { tool_calls: number; latency_ms: number; cost_usd: number }) => void;
}

export async function streamChat(
  payload: {
    message: string;
    session_id?: string;
    confirm_preview_id?: string;
    acknowledgements?: string[];
  },
  callbacks: StreamCallbacks
): Promise<void> {
  const token = getStoredToken();
  const res = await fetch(`${API_BASE}/chat/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ ...payload, simulate_daytime: getDemoDaytime() }),
  });
  if (!res.ok || !res.body) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err?.detail || `Chat error (${res.status})`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const chunks = buffer.split("\n\n");
    buffer = chunks.pop() || "";

    for (const chunk of chunks) {
      let eventName = "message";
      let dataStr = "";
      for (const line of chunk.split("\n")) {
        if (line.startsWith("event: ")) eventName = line.slice(7).trim();
        else if (line.startsWith("data: ")) dataStr += line.slice(6);
      }
      if (!dataStr) continue;
      const parsed = JSON.parse(dataStr);
      if (eventName === "error") throw new Error(parsed.error || "Stream error");
      if (eventName === "trace") callbacks.onTrace?.(parsed);
      else if (eventName === "cart") callbacks.onCart?.(parsed);
      else if (eventName === "preview") callbacks.onPreview?.(parsed);
      else if (eventName === "order") callbacks.onOrder?.(parsed);
      else if (eventName === "allergen_offer") callbacks.onAllergenOffer?.(parsed.allergens || []);
      else if (eventName === "message") callbacks.onMessage?.(parsed);
      else if (eventName === "done") callbacks.onDone?.(parsed);
    }
  }
}
