// The wrong-looking body: a coral ball with clubbed spikes. It can lose its spikes, dissolve, or become a pearl.
import {
  BufferAttribute, BufferGeometry, Group, IcosahedronGeometry, LatheGeometry, Mesh, Points, Quaternion, ShaderMaterial,
  TorusGeometry, Vector2, Vector3,
} from "three";
import { nacreGlsl } from "./nacre.js";
import { commonGlsl, surfaceGlsl } from "./shading.js";

export const INVADER_RADIUS = 0.27;
const SPIKES = 34;
const MIST = 420;

const vertexShader = /* glsl */ `
${commonGlsl}
attribute vec4 aSpike; // xyz = axis of the spike, w = height above the ball (0 on the ball itself)
uniform float uHeal;
varying vec3 vWorld, vNormalV, vLocal;
varying float vHeight;
void main() {
  float grow = 1.0 - uHeal;
  vec3 aside = position - aSpike.xyz * dot(position, aSpike.xyz);
  vec3 onSpike = aSpike.xyz * (0.96 + aSpike.w * grow * (1.0 + 0.10 * sin(uTime * 7.0 + aSpike.x * 9.0))) + aside * grow;
  float isSpike = step(0.5, dot(aSpike.xyz, aSpike.xyz));
  float lumps = 0.06 * sin(position.x * 7.0 + 1.0) * sin(position.y * 6.0) * sin(position.z * 8.0 + uTime) * grow;
  vec3 local = mix(position * (1.0 + lumps * 3.0), onSpike, isSpike);
  vLocal = local;
  vHeight = aSpike.w * isSpike;
  vec4 world = modelMatrix * vec4(local, 1.0);
  vWorld = world.xyz;
  vNormalV = normalize(normalMatrix * normal);
  gl_Position = projectionMatrix * viewMatrix * world;
}`;

const fragmentShader = /* glsl */ `
${commonGlsl}
${surfaceGlsl}
${nacreGlsl}
uniform sampler2D uTile;
uniform float uHeal, uDissolve, uCalm;
varying vec3 vWorld, vNormalV, vLocal;
varying float vHeight;
void main() {
  float grain = texture2D(uTile, vLocal.xy * 0.45 + vLocal.z * 0.2).b;
  float hole = clamp((grain - 0.3) / 0.4, 0.02, 0.98);
  if (uDissolve > 0.001 && hole < uDissolve) discard;
  vec3 n = normalize(vNormalV);
  vec3 skin = mix(CORAL * 0.80, CORAL * 1.12, smoothstep(0.0, 0.5, vHeight)) * (0.75 + 0.5 * grain);
  skin = mix(skin, mix(AMBER, IVORY, 0.45), uCalm);
  vec3 colour = nacre(mix(skin, IVORY, uHeal), n);
  colour += BLUSH * smoothstep(0.12, 0.0, hole - uDissolve) * step(0.001, uDissolve);
  gl_FragColor = finish(colour, 1.0, vWorld);
}`;

const mistVertex = /* glsl */ `
${commonGlsl}
uniform float uDissolve;
uniform vec2 uResolution;
varying float vFade;
void main() {
  float age = clamp(uDissolve * 1.3 - fract(position.x * 91.7) * 0.3, 0.0, 1.0);
  vec3 drift = vec3(sin(position.y * 9.0 + age * 3.0), cos(position.z * 8.0 + age * 2.0) + 0.6, -1.2) * age * 0.32;
  vec4 view = modelViewMatrix * vec4(position * (1.0 + age * 1.9) + drift, 1.0);
  vFade = smoothstep(0.0, 0.12, age) * (1.0 - smoothstep(0.35, 1.0, age));
  gl_PointSize = mix(0.10, 0.40, age) * projectionMatrix[1][1] * uResolution.y * 0.5 / -view.z * vFade;
  gl_Position = projectionMatrix * view;
}`;
const mistFragment = /* glsl */ `
${commonGlsl}
${surfaceGlsl}
uniform float uDissolve;
varying float vFade;
void main() {
  float soft = smoothstep(0.5, 0.0, length(gl_PointCoord - 0.5));
  vec3 colour = mix(mix(CORAL, BLUSH, 0.35), vec3(1.0), smoothstep(0.3, 1.0, uDissolve));
  gl_FragColor = finish(colour, soft * soft * vFade * 0.42, cameraPosition + vec3(0.0, 0.0, -1.0));
}`;

const haloVertex = /* glsl */ `
varying vec3 vWorld;
void main() {
  vWorld = (modelMatrix * vec4(position, 1.0)).xyz;
  gl_Position = projectionMatrix * viewMatrix * vec4(vWorld, 1.0);
}`;
const haloFragment = /* glsl */ `
${commonGlsl}
${surfaceGlsl}
uniform float uHalo;
varying vec3 vWorld;
void main() { gl_FragColor = finish(AMBER * 1.02, uHalo, vWorld); }`;

// Points spread evenly over a ball (golden spiral).
function evenDirection(i, count) {
  const y = 1 - ((i + 0.5) / count) * 2;
  const angle = i * Math.PI * (3 - Math.sqrt(5));
  const r = Math.sqrt(1 - y * y);
  return new Vector3(Math.cos(angle) * r, y, Math.sin(angle) * r);
}

function createBodyGeometry() {
  const ball = new IcosahedronGeometry(1, 14);
  // Outline of one spike as [radius, height]: a thin stem with a round club at the end.
  const profile = [[0.1, 0], [0.055, 0.12], [0.05, 0.3], [0.12, 0.38], [0.14, 0.46], [0.1, 0.54], [0.001, 0.57]];
  const spike = new LatheGeometry(profile.map(([x, y]) => new Vector2(x, y)), 10).toNonIndexed();
  const spikeSize = spike.attributes.position.count;
  const total = ball.attributes.position.count + spikeSize * SPIKES;
  const positions = new Float32Array(total * 3);
  const normals = new Float32Array(total * 3);
  const spikes = new Float32Array(total * 4);
  positions.set(ball.attributes.position.array);
  normals.set(ball.attributes.position.array); // on a unit ball the normal equals the position

  const up = new Vector3(0, 1, 0);
  const point = new Vector3();
  let at = ball.attributes.position.count;
  for (let k = 0; k < SPIKES; k++) {
    const axis = evenDirection(k, SPIKES);
    const turn = new Quaternion().setFromUnitVectors(up, axis);
    const length = 0.75 + 0.5 * ((k * 0.618) % 1);
    for (let i = 0; i < spikeSize; i++, at++) {
      point.fromBufferAttribute(spike.attributes.position, i);
      const height = point.y * length + 0.04;
      point.setY(0).applyQuaternion(turn).toArray(positions, at * 3);
      point.fromBufferAttribute(spike.attributes.normal, i).applyQuaternion(turn).toArray(normals, at * 3);
      spikes.set([axis.x, axis.y, axis.z, height], at * 4);
    }
  }
  ball.dispose();
  spike.dispose();
  const geometry = new BufferGeometry();
  geometry.setAttribute("position", new BufferAttribute(positions, 3));
  geometry.setAttribute("normal", new BufferAttribute(normals, 3));
  geometry.setAttribute("aSpike", new BufferAttribute(spikes, 4));
  return geometry;
}

function createMistGeometry() {
  const positions = new Float32Array(MIST * 3);
  for (let i = 0; i < MIST; i++) {
    evenDirection(i, MIST).multiplyScalar(0.7 + 0.6 * ((i * 0.618) % 1)).toArray(positions, i * 3);
  }
  return new BufferGeometry().setAttribute("position", new BufferAttribute(positions, 3));
}

export function createInvader(shared, tile) {
  const group = new Group();
  const uniforms = {
    ...shared, uTile: { value: tile }, uHeal: { value: 0 }, uDissolve: { value: 0 }, uCalm: { value: 0 }, uHalo: { value: 0 },
  };
  const body = new Mesh(createBodyGeometry(), new ShaderMaterial({ vertexShader, fragmentShader, uniforms }));
  const mist = new Points(createMistGeometry(), new ShaderMaterial({
    vertexShader: mistVertex, fragmentShader: mistFragment, uniforms, transparent: true, depthWrite: false,
  }));
  const halo = new Mesh(new TorusGeometry(1.95, 0.035, 10, 90), new ShaderMaterial({
    vertexShader: haloVertex, fragmentShader: haloFragment, uniforms, transparent: true,
  }));
  mist.renderOrder = 4;
  group.add(body, mist, halo);
  for (const part of group.children) part.frustumCulled = false;

  return {
    group,
    // look: { heal, dissolve, calm, halo }, each from 0 to 1
    show(look, time, camera) {
      uniforms.uHeal.value = look.heal;
      uniforms.uDissolve.value = look.dissolve;
      uniforms.uCalm.value = look.calm;
      uniforms.uHalo.value = look.halo;
      body.rotation.set(time * 0.5, time * 0.8, 0);
      halo.quaternion.copy(camera.quaternion);
      halo.scale.setScalar(1.5 - 0.5 * look.halo);
      halo.visible = look.halo > 0.01;
      mist.visible = look.dissolve > 0.001;
      body.visible = look.dissolve < 1;
    },
    dispose() {
      for (const part of group.children) {
        part.geometry.dispose();
        part.material.dispose();
      }
    },
  };
}
