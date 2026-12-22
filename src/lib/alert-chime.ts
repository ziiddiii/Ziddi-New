import { getCtx } from "@/lib/sell-bell";

// Short two-tone "ding-dong" used to alert admins about new pending deposits.
export function playDepositChime() {
  const ctx = getCtx();
  if (!ctx) return;
  [
    { freq: 1318.5, at: 0 },
    { freq: 987.8, at: 0.28 },
  ].forEach(({ freq, at }) => {
    const start = ctx.currentTime + 0.05 + at;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "triangle";
    osc.frequency.value = freq;
    gain.gain.setValueAtTime(0.0001, start);
    gain.gain.exponentialRampToValueAtTime(0.35, start + 0.015);
    gain.gain.exponentialRampToValueAtTime(0.0001, start + 0.9);
    osc.connect(gain).connect(ctx.destination);
    osc.start(start);
    osc.stop(start + 1);
  });
}
