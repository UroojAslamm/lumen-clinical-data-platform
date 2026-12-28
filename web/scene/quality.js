// Watches the time between frames. Slow frames first cost resolution, then pearls. Good frames give them back carefully.
const LEVELS = [
  { pixelRatio: 1.25, pearls: 1 },
  { pixelRatio: 1, pearls: 1 },
  { pixelRatio: 0.85, pearls: 0.75 },
  { pixelRatio: 0.7, pearls: 0.5 },
];
const SLOW_MS = 20;
const FAST_MS = 17.5;
const SAMPLE = 45;

// An adaptive scene starts one level below the best, so the first seconds are smooth on a weak chip too.
export function createQuality(onChange, adaptive) {
  let level = adaptive ? 1 : 0;
  let times = [];
  let goodSamples = 0;
  let patience = 6; // good samples needed before trying a higher level; doubles each time that fails

  const change = (next) => {
    level = next;
    goodSamples = 0;
    onChange(LEVELS[level]);
  };
  return {
    get level() {
      return level;
    },
    current: () => LEVELS[level],
    // Call after a pause or at start: the next frame times say nothing about speed.
    ignoreNextFrames() {
      times = [];
    },
    record(milliseconds) {
      times.push(milliseconds);
      if (times.length < SAMPLE) return;
      const median = times.sort((a, b) => a - b)[SAMPLE >> 1];
      times = [];
      if (median > SLOW_MS && level < LEVELS.length - 1) {
        patience *= 2;
        change(level + 1);
      } else if (median < FAST_MS && level > 0 && ++goodSamples >= patience) {
        change(level - 1);
      }
    },
  };
}
