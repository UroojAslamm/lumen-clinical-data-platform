// Glass parts of the rose window: a fine thread that guides every ring, and frosted glass in front of hidden rings.
import { DoubleSide, Group, Mesh, PlaneGeometry, ShaderMaterial, TorusGeometry } from "three";
import { MAX_RINGS, ringRadius } from "./cohorts.js";
import { mix, RINGS_S } from "./path.js";
import { surfaceGlsl, commonGlsl } from "./shading.js";

const MORPH_SPEED = 3.2;

const threadVertex = /* glsl */ `
${commonGlsl}
uniform float uRadius, uRingScale;
varying vec3 vWorld, vNormalW;
void main() {
  // The torus has radius 1. Only its centre line is scaled, so the thread keeps its thickness.
  vec2 outward = normalize(position.xy);
  vec2 xy = outward * (length(position.xy) - 1.0 + uRadius) * uRingScale;
  vWorld = orbit(vec3(xy / uRingScale, position.z), uRadius) * uRingScale - vec3(0.0, 0.0, ${RINGS_S.toFixed(1)});
  vNormalW = normal;
  gl_Position = projectionMatrix * viewMatrix * vec4(vWorld, 1.0);
}`;
const threadFragment = /* glsl */ `
${commonGlsl}
${surfaceGlsl}
uniform float uShow;
varying vec3 vWorld, vNormalW;
void main() {
  vec3 v = normalize(cameraPosition - vWorld);
  vec3 colour = mix(AQUA, studio(reflect(-v, normalize(vNormalW))), 0.35);
  gl_FragColor = finish(colour, uShow * 0.7, vWorld);
}`;

const frostVertex = /* glsl */ `
${commonGlsl}
uniform float uRadius, uRingScale;
varying vec2 vPlane;
varying vec3 vWorld;
void main() {
  vPlane = position.xy * 2.0 * (uRadius + 0.3);
  vWorld = orbit(vec3(vPlane, 0.26), uRadius) * uRingScale - vec3(0.0, 0.0, ${RINGS_S.toFixed(1)});
  gl_Position = projectionMatrix * viewMatrix * vec4(vWorld, 1.0);
}`;
const frostFragment = /* glsl */ `
${commonGlsl}
${surfaceGlsl}
uniform sampler2D uTile;
uniform float uShow, uRadius;
varying vec2 vPlane;
varying vec3 vWorld;
void main() {
  float across = (length(vPlane) - uRadius) / 0.155; // -1 to 1 over the width of the glass
  float edge = fwidth(across);
  float inside = 1.0 - smoothstep(1.0 - edge, 1.0, abs(across));
  if (inside < 0.01) discard;
  vec4 grain = texture2D(uTile, vPlane * 0.9);
  float crystals = grain.r * 0.6 + abs(grain.b - 0.5) * 1.6;
  vec3 colour = mix(GLASS, vec3(1.0), 0.62 + 0.4 * crystals);
  colour = mix(colour, mix(AQUA, GLASS, 0.4), smoothstep(0.80, 0.97, abs(across)) * 0.6);
  gl_FragColor = finish(colour, inside * uShow * (0.74 + 0.16 * crystals), vWorld);
}`;

export function createChamber(shared, tile, ringScale) {
  const group = new Group();
  const threadGeometry = new TorusGeometry(1, 0.011, 6, 160);
  const frostGeometry = new PlaneGeometry(1, 1);
  const slots = Array.from({ length: MAX_RINGS }, () => {
    const uniforms = { ...shared, uRingScale: ringScale, uRadius: { value: 3 } };
    const thread = new Mesh(threadGeometry, new ShaderMaterial({
      vertexShader: threadVertex, fragmentShader: threadFragment, transparent: true,
      uniforms: { ...uniforms, uShow: { value: 0 } },
    }));
    const frost = new Mesh(frostGeometry, new ShaderMaterial({
      vertexShader: frostVertex, fragmentShader: frostFragment, transparent: true, depthWrite: false, side: DoubleSide,
      uniforms: { ...uniforms, uShow: { value: 0 }, uTile: { value: tile } },
    }));
    thread.frustumCulled = frost.frustumCulled = false;
    frost.renderOrder = 2;
    group.add(thread, frost);
    return { thread, frost, radius: uniforms.uRadius, target: { radius: 3, exists: 0, hidden: 0 } };
  });

  return {
    group,
    setCohorts(steps, instant) {
      const count = Math.min(steps.length, MAX_RINGS);
      slots.forEach((slot, k) => {
        const exists = k < count;
        slot.target = {
          radius: exists ? ringRadius(k, count) : slot.radius.value,
          exists: exists ? 1 : 0,
          hidden: exists && steps[k].share === null ? 1 : 0,
        };
        if (instant || slot.thread.material.uniforms.uShow.value === 0) slot.radius.value = slot.target.radius;
      });
    },
    update(dt, gather) {
      const blend = 1 - Math.exp(-dt * MORPH_SPEED);
      group.visible = gather > 0.01;
      for (const { thread, frost, radius, target } of slots) {
        const threadShow = thread.material.uniforms.uShow;
        const frostShow = frost.material.uniforms.uShow;
        radius.value = mix(radius.value, target.radius, blend);
        threadShow.value = mix(threadShow.value, target.exists * gather, blend);
        frostShow.value = mix(frostShow.value, target.hidden * gather, blend);
        thread.visible = threadShow.value > 0.01;
        frost.visible = frostShow.value > 0.01;
      }
    },
    dispose() {
      threadGeometry.dispose();
      frostGeometry.dispose();
      for (const { thread, frost } of slots) {
        thread.material.dispose();
        frost.material.dispose();
      }
    },
  };
}
