// Thousands of pearls, each one a small square that always faces the camera and is shaded like a ball.
// Their positions are pure functions of time, scroll position and a few random numbers, computed on the graphics chip.
import {
  DynamicDrawUsage, InstancedBufferAttribute, InstancedBufferGeometry, Mesh, PlaneGeometry, ShaderMaterial,
} from "three";
import { layOutRings } from "./cohorts.js";
import { nacreGlsl } from "./nacre.js";
import { RINGS_S, VALVE_S } from "./path.js";
import { commonGlsl, surfaceGlsl } from "./shading.js";
import { sideVesselGlsl } from "./side-vessels.js";

export const PEARL_COUNT = 14000;
export const WINDOW = 30; // length of vessel around the camera that is filled with pearls
const MORPH_SECONDS = 1.5;

const vertexShader = /* glsl */ `
${commonGlsl}
${sideVesselGlsl}
const float WINDOW = ${WINDOW.toFixed(1)};
attribute vec4 aSeed, aRingFrom, aRingTo;
uniform float uGather, uMorph, uRejected, uRingScale;
varying vec2 vCorner;
varying vec3 vWorld, vColour;
varying float vSoft;

float ease(float t) { return t * t * (3.0 - 2.0 * t); }

// One of four strands that enter through their side vessel and wind around each other.
vec3 strandPosition(float s, vec2 jitter) {
  vec3 intake = INTAKES[int(aSeed.z * 4.0)];
  float past = s - intake.x;
  vec3 place;
  if (past < 0.0) {
    place = sidePoint(intake, -past) + vec3(jitter * 0.26, jitter.x * 0.26);
  } else {
    vec3 main = vesselAt(s);
    float angle = intake.y + past * 0.42;
    float reach = main.z * mix(1.0, 0.52, smoothstep(0.0, 2.6, past));
    float spread = mix(0.26, 0.36, smoothstep(0.0, 7.0, past)) * main.z / 1.55;
    place = vec3(main.xy + vec2(cos(angle), sin(angle)) * reach + jitter * spread, -s);
  }
  return place;
}

vec3 freePosition(float s) {
  vec3 main = vesselAt(s);
  float angle = aSeed.y * 6.2832 + sin(uTime * 0.2 + aSeed.x * 40.0) * 0.12;
  float wide = smoothstep(2.2, 5.0, main.z);
  float reach = main.z * mix(sqrt(aSeed.w) * 0.84, 0.66 + 0.2 * aSeed.w, wide);
  // Around the immune response the middle stays free.
  reach = mix(reach, main.z * (0.6 + 0.26 * aSeed.w), smoothstep(49.0, 53.0, s) * smoothstep(66.0, 62.0, s));
  reach *= 1.0 - 0.42 * exp(-pow(s - ${VALVE_S.toFixed(1)}, 2.0)); // the valve is narrower than the vessel
  return vec3(main.xy + vec2(cos(angle), sin(angle)) * reach, -s);
}

void main() {
  float hash = fract(aSeed.w * 57.31 + aSeed.x * 13.7);
  // A pearl that leaves the window at one end comes back at the other, where it is too small to be noticed.
  float travelled = aSeed.x * WINDOW + uFlow * (0.85 + 0.3 * aSeed.y);
  float inWindow = mod(travelled - uWindowStart, WINDOW);
  float s = uWindowStart + inWindow;
  float windowEdge = smoothstep(0.0, 1.5, inWindow) * smoothstep(WINDOW, WINDOW - 3.0, inWindow);

  float spin = aSeed.y * 6.2832;
  vec2 jitter = vec2(cos(spin), sin(spin)) * sqrt(aSeed.w);
  // Most pearls stay in the four strands until the white light has passed; a few always wander.
  float loose = max(step(0.9, aSeed.y), smoothstep(26.0, 33.0, s)) * smoothstep(7.5, 12.0, s);
  vec3 position3 = mix(strandPosition(s, jitter), freePosition(s), loose);
  float size = mix(0.017, 0.045, hash * hash * hash) * windowEdge;

  size *= mix(1.3, 1.0, smoothstep(7.0, 11.0, s)) * mix(1.0, 1.5, smoothstep(62.0, 68.0, s));
  // Fewer pearls where something else must be seen: around the valve, and in the calm water of the defence.
  float aroundValve = smoothstep(9.5, 12.0, s) * smoothstep(18.5, 17.0, s);
  float calm = smoothstep(48.0, 51.0, s) * smoothstep(66.0, 62.0, s);
  size *= 1.0 - step(0.35, fract(hash * 7.0)) * max(aroundValve * 0.75, calm);

  int stream = int(aSeed.z * 4.0);
  vec3 dye = stream == 0 ? AQUA : stream == 1 ? LEAF : stream == 2 ? AMBER : BLUE;

  // Rejected pearls flush coral, drift to the opening before the valve and leave through the side vessel.
  float past = s - REJECT.x;
  if (hash < uRejected) {
    vec3 opening = sidePoint(REJECT, max(past, 0.0)) + vec3(jitter * 0.34, jitter.x * 0.3);
    float pull = ease(clamp(1.0 + past / 3.2, 0.0, 1.0));
    position3 = mix(position3, opening, pull);
    dye = mix(dye, CORAL, smoothstep(-4.2, -2.6, past));
    size = mix(size, max(size, 0.046), pull) * smoothstep(4.0, 3.0, past);
  } else {
    // Pearls between the visitor and the opening shrink away, so the rejected ones can be followed.
    vec3 sight = sidePoint(REJECT, 0.0) - cameraPosition;
    vec3 toPearl = position3 - cameraPosition;
    float along = clamp(dot(toPearl, sight) / dot(sight, sight), 0.0, 1.15);
    size *= smoothstep(0.12, 0.7, length(toPearl - sight * along) + smoothstep(14.0, 15.5, uCameraS));
  }

  // Passing the white light removes the colour. Afterwards all pearls look the same.
  float pale = anonymity(s + (hash - 0.5) * 0.8);
  vColour = mix(mix(dye, PORCELAIN, 0.12) * 1.15, IVORY, pale);
  vColour += exp(-pow((s - uFront) / 0.8, 2.0)) * 0.5;

  // No pearl may cross the lens: the ones near the camera slide around it.
  vec2 aside = position3.xy - cameraPosition.xy;
  float near = exp(-pow((position3.z - cameraPosition.z) / 1.3, 2.0));
  position3.xy += normalize(aside + 1e-4) * near * max(0.0, 0.62 - length(aside));

  // In the chamber the pearls swirl to their place on a ring.
  vec4 ring = mix(aRingFrom, aRingTo, ease(clamp(uMorph * 1.4 - aSeed.y * 0.4, 0.0, 1.0)));
  float onRing = min(ring.w, 1.0);
  float gather = ease(clamp(uGather * 1.6 - aSeed.w * 0.6, 0.0, 1.0));
  float turn = ring.x + uTime * 0.05 + (1.0 - gather) * 2.4;
  float swell = 1.0 + 0.012 * uPulse;
  vec3 ringPosition = orbit(vec3(vec2(cos(turn), sin(turn)) * ring.y * swell, ring.z), ring.y) * uRingScale;
  ringPosition.z -= ${RINGS_S.toFixed(1)};
  position3 = mix(position3, ringPosition, gather * onRing);
  float ringSize = 0.058 * uRingScale * step(0.01, onRing) * onRing;
  float freeSize = size * mix(1.0, step(hash, 0.3) * smoothstep(46.0, 43.0, s), gather);
  size = mix(freeSize, ringSize, gather * onRing);
  vColour *= 1.0 + clamp(ring.z * 1.6, -0.3, 0.1) * gather * onRing; // pearls at the back of a rope lie in shade
  vSoft = clamp(ring.w - 1.0, 0.0, 1.0) * gather;

  vec4 view = viewMatrix * vec4(position3, 1.0);
  float depth = max(-view.z, 0.05);

  // The pointer parts the stream like a finger in water: pearls slip aside, swirl, and light up.
  vec2 lens = vec2(projectionMatrix[2][0], projectionMatrix[2][1]);
  vec2 finger = depth * (uPointer.xy + lens) / vec2(projectionMatrix[0][0], projectionMatrix[1][1]);
  vec2 away = view.xy - finger;
  float reach = 0.34 * depth / projectionMatrix[1][1];
  float touch = uPointer.z * exp(-dot(away, away) / (reach * reach));
  vec2 outwards = away / max(length(away), 1e-4);
  view.xy += (outwards * 0.8 + vec2(-outwards.y, outwards.x) * 0.5) * reach * touch;
  vColour *= 1.0 + 0.45 * touch;
  size *= 1.0 + 0.55 * touch;

  // A fast ride draws each pearl out along its path.
  vec3 before = (viewMatrix * vec4(position3 + vec3(0.0, 0.0, 1.0), 1.0)).xyz;
  vec2 path = view.xy / depth - before.xy / max(-before.z, 0.05);
  float pathLength = min(length(path), 0.8);
  vec2 along = pathLength > 1e-4 ? normalize(path) : vec2(0.0, 1.0);
  float stretch = 1.0 + min(5.0, abs(uRush) * 0.2 * pathLength * depth / max(size, 0.004));
  vec2 corner = position.xy * 2.0;
  vec2 across = vec2(along.y, -along.x);
  vCorner = across * corner.x + along * corner.y;
  view.xy += (across * corner.x + along * corner.y * stretch) * size;
  vWorld = position3;
  gl_Position = projectionMatrix * view;
}`;

const fragmentShader = /* glsl */ `
${commonGlsl}
${surfaceGlsl}
${nacreGlsl}
varying vec2 vCorner;
varying vec3 vWorld, vColour;
varying float vSoft;
void main() {
  float r = length(vCorner);
  float edge = fwidth(r);
  float alpha = 1.0 - smoothstep(1.0 - edge * 1.5, 1.0, r);
  if (alpha < 0.02) discard;
  vec3 colour = nacre(vColour, vec3(vCorner, sqrt(max(0.0, 1.0 - r * r))));
  colour = mix(colour, mix(GLASS, PORCELAIN, 0.55), vSoft * 0.75);
  gl_FragColor = finish(colour, alpha, vWorld);
}`;

// A fixed random sequence, so every visit and every screenshot shows the same pearls.
function createRandom(seed) {
  return () => {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    return seed / 4294967296;
  };
}

export function createPearls(shared) {
  const geometry = new InstancedBufferGeometry();
  const square = new PlaneGeometry(1, 1);
  geometry.index = square.index;
  geometry.attributes.position = square.attributes.position;
  const random = createRandom(7);
  const seeds = Float32Array.from({ length: PEARL_COUNT * 4 }, random);
  const ringFrom = new InstancedBufferAttribute(new Float32Array(PEARL_COUNT * 4), 4).setUsage(DynamicDrawUsage);
  const ringTo = new InstancedBufferAttribute(new Float32Array(PEARL_COUNT * 4), 4).setUsage(DynamicDrawUsage);
  geometry.setAttribute("aSeed", new InstancedBufferAttribute(seeds, 4));
  geometry.setAttribute("aRingFrom", ringFrom);
  geometry.setAttribute("aRingTo", ringTo);
  geometry.instanceCount = PEARL_COUNT;

  const uniforms = {
    ...shared,
    uGather: { value: 0 },
    uMorph: { value: 1 },
    uRejected: { value: 0 },
    uRingScale: { value: 1 },
  };
  const material = new ShaderMaterial({ vertexShader, fragmentShader, uniforms, alphaToCoverage: true });
  const mesh = new Mesh(geometry, material);
  mesh.frustumCulled = false;
  let steps = [];

  // Freezes a running morph at its present state, so a new one can start from there without a jump.
  // The formula is the same as in the vertex shader.
  function captureCurrentRings() {
    for (let i = 0; i < PEARL_COUNT; i++) {
      const t = Math.min(1, Math.max(0, uniforms.uMorph.value * 1.4 - seeds[i * 4 + 1] * 0.4));
      const eased = t * t * (3 - 2 * t);
      for (let c = i * 4; c < i * 4 + 4; c++) ringFrom.array[c] += (ringTo.array[c] - ringFrom.array[c]) * eased;
    }
  }

  function morphTo(newSteps, instant) {
    steps = newSteps;
    captureCurrentRings();
    layOutRings(steps, ringTo.array, geometry.instanceCount);
    ringFrom.needsUpdate = ringTo.needsUpdate = true;
    uniforms.uMorph.value = instant ? 1 : 0;
  }

  return {
    mesh,
    uniforms,
    setCohorts: morphTo,
    setCount(count) {
      geometry.instanceCount = count;
      morphTo(steps, false);
    },
    update(dt) {
      uniforms.uMorph.value = Math.min(1, uniforms.uMorph.value + dt / MORPH_SECONDS);
    },
    dispose() {
      geometry.dispose();
      material.dispose();
    },
  };
}
