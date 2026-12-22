import { getCtx } from "@/lib/sell-bell";

// Pre-recorded announcer voice clips (public/voice/*.mp3), played through the shared
// AudioContext that is unlocked on the user's first tap (works on iPhone too).
export type VoiceClip = "sell-now";

const buffers = new Map<VoiceClip, Promise<AudioBuffer>>();
let current: AudioBufferSourceNode | null = null;

function load(ctx: AudioContext, clip: VoiceClip) {
  if (!buffers.has(clip)) {
    buffers.set(
      clip,
      fetch(`/voice/${clip}.mp3`).then((r) => r.arrayBuffer()).then((b) => ctx.decodeAudioData(b)),
    );
  }
  return buffers.get(clip)!;
}

/** Plays a clip after delayMs. Returns a cancel function. */
export function speak(clip: VoiceClip, delayMs = 0): () => void {
  const ctx = getCtx();
  if (!ctx) return () => {};
  let cancelled = false;
  const pending = load(ctx, clip);
  const timer = window.setTimeout(async () => {
    try {
      const buffer = await pending;
      if (cancelled) return;
      try { current?.stop(); } catch { /* already stopped */ }
      const src = ctx.createBufferSource();
      const gain = ctx.createGain();
      gain.gain.value = 0.95;
      src.buffer = buffer;
      src.connect(gain).connect(ctx.destination);
      src.start();
      current = src;
    } catch {
      buffers.delete(clip);
    }
  }, delayMs);
  return () => {
    cancelled = true;
    window.clearTimeout(timer);
  };
}
