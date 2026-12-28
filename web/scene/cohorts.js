// Turns cohort steps into rings: each ring is a rope of pearls, and its number of pearls follows the step's share.
import { mix } from "./path.js";

export const MAX_RINGS = 9;
const OUTER = 3.85;
const INNER = 1.95;
const SPACING = 0.115;
const FULL_RING = 1150; // pearls on a ring with share 1
const HIDDEN_PEARLS = 240; // the same for every hidden step, so the picture gives no hint about its size

export function ringRadius(k, count) {
  return count === 1 ? (OUTER + INNER) / 2 : mix(OUTER, INNER, k / (count - 1));
}

// Writes one target per pearl: angle, radius, depth, kind (0 = free, 1 = on a ring, 2 = behind frosted glass).
export function layOutRings(steps, target, available) {
  target.fill(0);
  const rings = steps.slice(0, MAX_RINGS);
  const wanted = rings.map(({ share, dense = 1 }) =>
    share === null ? HIDDEN_PEARLS : share && Math.max(1, Math.round(Math.min(1, share) * FULL_RING * dense)));
  const total = wanted.reduce((sum, n) => sum + n, 0);
  const fit = Math.min(1, available / Math.max(1, total)); // all rings shrink alike, so their proportions stay true

  let pearl = 0;
  rings.forEach(({ share }, k) => {
    const radius = ringRadius(k, rings.length);
    const count = wanted[k] && Math.max(1, Math.floor(wanted[k] * fit)); // share 0 leaves only the thread
    const strands = Math.ceil(count / ((2 * Math.PI * radius) / SPACING));
    const thickness = strands < 2 ? 0 : SPACING / (2 * Math.sin(Math.PI / strands));
    for (let i = 0; i < count; i++, pearl++) {
      const angle = (i / count) * Math.PI * 2;
      const around = ((i % strands) / strands) * Math.PI * 2 + angle * 9; // the strands are twisted like a rope
      target[pearl * 4] = angle;
      target[pearl * 4 + 1] = radius + Math.cos(around) * thickness;
      target[pearl * 4 + 2] = Math.sin(around) * thickness;
      target[pearl * 4 + 3] = share === null ? 2 : 1;
    }
  });
}
