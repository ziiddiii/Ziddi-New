import { useCallback, useEffect, useRef, useState } from "react";
import { supabase } from "@/integrations/supabase/client";

const BEAT_MS = 10_000;
const ONLINE_WINDOW_MS = 25_000;

/**
 * Online status over a broadcast topic. When `send` is true this tab announces `myKey` every few
 * seconds; returns a function telling whether a given key (or anyone else) was heard recently.
 */
export function usePresence(
  topic: string | null,
  myKey: string | null,
  send: boolean,
  onSync?: () => void,
) {
  const [seen, setSeen] = useState<Record<string, number>>({});
  const [, setNow] = useState(0);
  const chRef = useRef<ReturnType<typeof supabase.channel> | null>(null);
  const onSyncRef = useRef(onSync);
  onSyncRef.current = onSync;

  useEffect(() => {
    if (!topic) return;
    setSeen({});
    const ch = supabase.channel(topic, { config: { broadcast: { self: false } } });
    ch.on("broadcast", { event: "online" }, (msg) => {
      const key = (msg.payload as { key?: string })?.key;
      if (key) setSeen((prev) => ({ ...prev, [key]: Date.now() }));
    });
    ch.on("broadcast", { event: "offline" }, (msg) => {
      const key = (msg.payload as { key?: string })?.key;
      if (key) setSeen((prev) => ({ ...prev, [key]: 0 }));
    });
    const beat = () => {
      if (send && myKey) void ch.send({ type: "broadcast", event: "online", payload: { key: myKey } });
    };
    // A late joiner asks everyone to announce themselves right away.
    ch.on("broadcast", { event: "sync" }, () => {
      beat();
      onSyncRef.current?.();
    });
    chRef.current = ch;
    ch.subscribe((status) => {
      if (status !== "SUBSCRIBED") return;
      beat();
      if (send) void ch.send({ type: "broadcast", event: "sync", payload: { key: myKey } });
    });
    const t = setInterval(() => {
      beat();
      setNow(Date.now());
    }, BEAT_MS);
    const bye = () => {
      if (send && myKey) void ch.send({ type: "broadcast", event: "offline", payload: { key: myKey } });
    };
    window.addEventListener("beforeunload", bye);
    return () => {
      bye();
      window.removeEventListener("beforeunload", bye);
      clearInterval(t);
      chRef.current = null;
      supabase.removeChannel(ch);
    };
  }, [topic, myKey, send]);

  const beat = useCallback(() => {
    if (send && myKey) void chRef.current?.send({ type: "broadcast", event: "online", payload: { key: myKey } });
  }, [send, myKey]);
  const sync = useCallback(() => {
    if (send) void chRef.current?.send({ type: "broadcast", event: "sync", payload: { key: myKey } });
  }, [send, myKey]);

  // isOnline("admin") matches any "admin:<id>" key; no key = anyone other than me.
  const isOnline = (key?: string) => {
    const now = Date.now();
    return Object.entries(seen).some(
      ([k, at]) => now - at < ONLINE_WINDOW_MS && (key ? k === key || k.startsWith(`${key}:`) : k !== myKey),
    );
  };
  return { isOnline, beat, sync };
}

export function OnlineDot({ online, label, testId }: { online: boolean; label?: boolean; testId: string }) {
  return (
    <span data-testid={testId} data-online={online} className="inline-flex items-center gap-1 text-[11px] font-medium">
      <span className={`h-2.5 w-2.5 rounded-full ${online ? "bg-green-500 shadow-[0_0_0_3px_rgba(34,197,94,0.25)]" : "bg-slate-300"}`} />
      {label && <span>{online ? "Online" : "Offline"}</span>}
    </span>
  );
}
