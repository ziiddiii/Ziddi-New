import { supabase } from "@/integrations/supabase/client";
import { getBackendConfig } from "@/lib/backend-config";


// Calls the app's FastAPI backend, forwarding the signed-in user's session token.
export async function callApi<T>(path: string, body?: unknown, method = "POST"): Promise<T> {
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  const BASE = getBackendConfig().apiBase;
  if (!BASE) throw new Error("Payments and email are not enabled on this domain yet");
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
