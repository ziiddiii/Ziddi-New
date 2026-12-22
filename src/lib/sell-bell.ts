// Synthesised "selling time" bell (like a trading-floor bell), played with the Web Audio API.
type Ctor = typeof AudioContext;
let shared: AudioContext | null = null;

export function getCtx(): AudioContext | null {
  if (typeof window === "undefined") return null;
  const Ctx: Ctor | undefined = window.AudioContext || (window as unknown as { webkitAudioContext?: Ctor }).webkitAudioContext;
  if (!Ctx) return null;
  if (!shared) shared = new Ctx();
  if (shared.state === "suspended") void shared.resume();
  return shared;
}

// Browsers only allow sound after a tap/keypress, so unlock audio on the first interaction.
if (typeof window !== "undefined") {
  const unlock = () => getCtx();
  window.addEventListener("pointerdown", unlock, { once: true });
  window.addEventListener("keydown", unlock, { once: true });
}

export function playSellBell(rings = 3) {
  const ctx = getCtx();
  if (!ctx) return;
  const partials = [
    { ratio: 1, gain: 0.5 },
    { ratio: 2.76, gain: 0.25 },
    { ratio: 5.4, gain: 0.12 },
    { ratio: 8.93, gain: 0.06 },
  ];
  const base = 880;
  for (let r = 0; r < rings; r++) {
    const start = ctx.currentTime + 0.05 + r * 0.45;
    for (const p of partials) {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.value = base * p.ratio;
      gain.gain.setValueAtTime(0.0001, start);
      gain.gain.exponentialRampToValueAtTime(p.gain, start + 0.01);
      gain.gain.exponentialRampToValueAtTime(0.0001, start + 1.6 / p.ratio + 0.4);
      osc.connect(gain).connect(ctx.destination);
      osc.start(start);
      osc.stop(start + 2.2);
    }
  }
}
