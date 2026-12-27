// The shape of the vessel: where its centre line runs and how wide it is at each distance s.
// JavaScript owns the formula. Shaders read the same values from a small texture, so both always agree.
import { DataTexture, FloatType, NearestFilter, RGBAFormat, Vector3 } from "three";

export const VESSEL = { start: -6, end: 78 };
export const VALVE_S = 17;
export const RINGS_S = 44;
const CHAMBER = { centre: 42, half: 9.5 };
const FLARE_S = 68;
const SAMPLES = 1024;

const clamp01 = (x) => Math.min(1, Math.max(0, x));
export const smoothstep = (a, b, x) => {
  const t = clamp01((x - a) / (b - a));
  return t * t * (3 - 2 * t);
};
export const mix = (a, b, t) => a + (b - a) * t;

export function radiusAt(s) {
  const breathing = 1.55 + 0.07 * Math.sin(s * 0.9);
  const valveRing = -0.16 * Math.exp(-(((s - VALVE_S) / 0.5) ** 2));
  const afterChamber = 0.35 * smoothstep(48, 54, s);
  const x = (s - CHAMBER.centre) / CHAMBER.half;
  const chamber = Math.abs(x) < 1 ? 5.4 * (1 - x * x) ** 0.85 : 0;
  const flare = 7.5 * clamp01((s - FLARE_S) / (VESSEL.end - FLARE_S)) ** 2.4;
  return breathing + valveRing + afterChamber + chamber + flare;
}

// The world runs along -z, the direction a three.js camera looks. The line is straight through the chamber,
// so its rings look round, and level at the valve, so its leaflets face the visitor.
export function centreAt(s, target = new Vector3()) {
  const bend = 1 - smoothstep(24, 33, s) * (1 - smoothstep(51, 58, s));
  const x = 1.7 * Math.cos((s - VALVE_S) * 0.19) * bend;
  const y = 0.7 * Math.sin(s * 0.16 + 0.4) * bend;
  return target.set(x, y, -s);
}

export function createPathTexture() {
  const data = new Float32Array(SAMPLES * 4);
  const centre = new Vector3();
  for (let i = 0; i < SAMPLES; i++) {
    const s = mix(VESSEL.start, VESSEL.end, i / (SAMPLES - 1));
    centreAt(s, centre);
    data.set([centre.x, centre.y, radiusAt(s), 0], i * 4);
  }
  const texture = new DataTexture(data, SAMPLES, 1, RGBAFormat, FloatType);
  texture.minFilter = texture.magFilter = NearestFilter;
  texture.needsUpdate = true;
  return texture;
}

// Returns centre x, centre y and radius. The two samples are mixed by hand because many graphics chips
// cannot filter float textures.
export const pathGlsl = /* glsl */ `
uniform highp sampler2D uPath;
vec3 vesselAt(float s) {
  float x = clamp((s - ${VESSEL.start.toFixed(1)}) / ${(VESSEL.end - VESSEL.start).toFixed(1)}, 0.0, 1.0) * ${(SAMPLES - 1).toFixed(1)};
  int i = min(int(x), ${SAMPLES - 2});
  vec3 before = texelFetch(uPath, ivec2(i, 0), 0).xyz;
  vec3 after = texelFetch(uPath, ivec2(i + 1, 0), 0).xyz;
  return mix(before, after, x - float(i));
}`;
