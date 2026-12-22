import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { playDepositChime } from "@/lib/alert-chime";

// Polls the number of deposits waiting for approval; chimes and toasts when new ones arrive.
export function usePendingDeposits(enabled: boolean) {
  const [count, setCount] = useState(0);
  const last = useRef<number | null>(null);

  useEffect(() => {
    if (!enabled) return;
    let stop = false;
    const tick = async () => {
      const { count: c } = await supabase
        .from("deposits")
        .select("id", { count: "exact", head: true })
        .eq("status", "pending");
      if (stop || c == null) return;
      if (last.current !== null && c > last.current) {
        const added = c - last.current;
        playDepositChime();
        toast.info(`${added} new deposit${added > 1 ? "s" : ""} waiting for approval`);
      }
      last.current = c;
      setCount(c);
    };
    tick();
    const t = setInterval(tick, 5000);
    return () => {
      stop = true;
      clearInterval(t);
    };
  }, [enabled]);

  return count;
}
