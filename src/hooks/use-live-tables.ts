import { useEffect, useRef } from "react";
import { supabase } from "@/integrations/supabase/client";

// Re-runs `onChange` (debounced) whenever any row in the given tables changes, so screens stay live.
export function useLiveTables(tables: string[], onChange: () => void, enabled = true) {
  const cb = useRef(onChange);
  cb.current = onChange;
  const key = tables.join(",");

  useEffect(() => {
    if (!enabled) return;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const fire = () => {
      clearTimeout(timer);
      timer = setTimeout(() => cb.current(), 400);
    };
    let ch = supabase.channel(`live:${key}:${crypto.randomUUID()}`);
    for (const table of key.split(",")) {
      ch = ch.on("postgres_changes", { event: "*", schema: "public", table }, fire);
    }
    ch.subscribe();
    return () => {
      clearTimeout(timer);
      supabase.removeChannel(ch);
    };
  }, [key, enabled]);
}
