// Picks which backend (database + API) the site talks to, based on the domain it is opened on.
// Only public values live here (the anon/publishable key is already visible in any browser).
// Secret keys (service_role etc.) must never be added to this file.

export type BackendConfig = {
  supabaseUrl: string;
  supabaseKey: string;
  projectId: string;
  /** Base URL of the API (M-Pesa, crypto, email). Empty = same domain (Vercel function). */
  apiBase: string;
};

const EMERGENT: BackendConfig = {
  supabaseUrl: "https://file-unpacker-17--5mpkkpx3.preview.emergentagent.com/api",
  supabaseKey: "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoiYW5vbiIsImlzcyI6InN1cGFiYXNlIiwiaWF0IjoxNzk3ODU1MzMyLCJleHAiOjIxMTMyMTUzMzJ9.8VoYWmSzsFHAqbsx3WszejOMamL_Ot1peGLw8cxogd4",
  projectId: "local",
  apiBase: "https://file-unpacker-17--5mpkkpx3.preview.emergentagent.com",
};

const INDEPENDENT: BackendConfig = {
  supabaseUrl: "https://useckolliamzrfyctjks.supabase.co",
  supabaseKey: "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InVzZWNrb2xsaWFtenJmeWN0amtzIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTc5NjEzOTEsImV4cCI6MjExMzUzNzM5MX0.Du2kFor22QESXhi2lOPA53a3qVsC4cZ99j6hjHVjDjY",
  projectId: "useckolliamzrfyctjks",
  apiBase: "", // same domain: the API runs as a Vercel function at /api
};

// Domains that use the Emergent database. Every other domain uses the independent Supabase project.
const EMERGENT_HOSTS = ["ziiditraders.market", "ziiditraders.online"];

export function getBackendConfig(): BackendConfig {
  if (typeof window === "undefined") return INDEPENDENT;
  const host = window.location.hostname.toLowerCase().replace(/^www\./, "");
  return EMERGENT_HOSTS.includes(host) ? EMERGENT : INDEPENDENT;
}
