import { supabase } from "@/integrations/supabase/client";

const BASE = import.meta.env.VITE_API_URL || import.meta.env.REACT_APP_BACKEND_URL || "";

// Calls the app's FastAPI backend, forwarding the signed-in user's session token.
export async function callApi<T>(path: string, body?: unknown, method = "POST"): Promise<T> {
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  const res = await fetch(`${BASE}/api/fn/${path}`, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: method === "GET" ? undefined : JSON.stringify(body ?? {}),
  });
  const json = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof json?.detail === "string" ? json.detail : "Request failed");
  return json as T;
}
