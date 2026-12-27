// The living glass wall: one long tube with folds and funnels, five side tubes, and one shader for all of them.
import {
  BackSide, BufferAttribute, BufferGeometry, Curve, DoubleSide, Group, MathUtils, Mesh, ShaderMaterial, TubeGeometry, Vector3,
} from "three";
import { centreAt, mix, radiusAt, smoothstep, VESSEL } from "./path.js";
import { commonGlsl, surfaceGlsl } from "./shading.js";
import { REJECT, SIDE_LENGTH, SIDE_VESSELS, sidePoint } from "./side-vessels.js";

const AROUND = 192;
const ROWS = 560;
const FOLDS = 12;
const OPENING = 0.78; // part of a side vessel's radius that is really cut out of the wall

const vertexShader = /* glsl */ `
${commonGlsl}
uniform float uBehind;
attribute vec2 aWall; // distance to the nearest opening, height of the fold
varying vec3 vWorld, vNormalW;
varying vec2 vUvw;
varying float vOpening, vFold, vS, vWave;
void main() {
  vS = -position.z;
  // A slow peristaltic wave runs along the wall once per heartbeat.
  vWave = pow(0.5 + 0.5 * cos(6.2832 * (vS / 11.0 - uHeart)), 5.0);
  vWorld = position - normal * vWave * 0.075;
  vNormalW = normal;
  vUvw = uv;
  vOpening = aWall.x;
  vFold = aWall.y;
  vec4 view = viewMatrix * vec4(vWorld, 1.0);
  gl_Position = projectionMatrix * view;
  // The wall is soft. It gives way where the visitor points.
  vec2 finger = gl_Position.xy / max(gl_Position.w, 0.1) - uPointer.xy;
  finger.x *= projectionMatrix[1][1] / projectionMatrix[0][0];
  vWorld -= normal * uPointer.z * 0.3 * exp(-dot(finger, finger) * 6.0) * step(0.1, gl_Position.w);
  view = viewMatrix * vec4(vWorld, 1.0);
  gl_Position = projectionMatrix * view;
  // Side vessels are sorted as if they lay further back, so they only show through the hole in the wall.
  vec4 pushed = projectionMatrix * (view - vec4(0.0, 0.0, uBehind, 0.0));
  gl_Position.z = pushed.z / pushed.w * gl_Position.w;
}`;

const fragmentShader = /* glsl */ `
${commonGlsl}
${surfaceGlsl}
uniform sampler2D uTile;
uniform vec4 uRipple; // xyz = where something passed through the wall, w = age of the ring
uniform float uBehind; // above 0 for side vessels
uniform float uFlushed; // 1 for the vessel that carries rejected pearls
varying vec3 vWorld, vNormalW;
varying vec2 vUvw;
varying float vOpening, vFold, vS, vWave;

// Overlapping petals around the exit of the chamber, like a lotus seen from inside. x = edge light, y = shadow, z = height.
vec3 petals(vec2 p) {
  float row = floor(p.y);
  float x = fract(p.x + 0.5 * mod(row, 2.0)) - 0.5;
  float y = fract(p.y);
  float tip = 0.86 * (1.0 - pow(abs(x) * 2.0, 2.2));
  float gap = (tip - y) * 0.7;
  float soft = fwidth(p.y) * 0.8;
  float onTop = smoothstep(-soft, soft, gap);
  float light = onTop * (0.65 * smoothstep(0.05, 0.0, gap) + 0.35 * smoothstep(0.30, 0.0, gap));
  float shadow = (1.0 - onTop) * smoothstep(-0.5, 0.0, gap) * smoothstep(1.0, 0.8, y) * smoothstep(0.0, 0.25, y);
  return vec3(light, shadow, mix(y, y + 1.0, onTop) * 0.5);
}

void main() {
  if (vOpening < ${OPENING}) discard;
  vec2 tile = vec2(vUvw.x * 3.0, vUvw.y * 0.3);
  vec4 still = texture2D(uTile, tile);
  vec2 slope = still.ba - 0.5;

  vec3 across = normalize(cross(vNormalW, vec3(0.0, 0.0, 1.0)));
  vec3 n = normalize(vNormalW + (across * slope.x + vec3(0.0, 0.0, 1.0) * slope.y) * 0.22);
  vec3 v = normalize(cameraPosition - vWorld);
  float facing = abs(dot(n, v));
  float fresnel = pow(1.0 - facing, 3.0);
  float pure = anonymity(vS);

  // Two stretched copies of the light web slide over each other and form long threads of light along the flow.
  float webA = texture2D(uTile, vec2(vUvw.x * 6.0 + vUvw.y * 0.17, vUvw.y * 0.055 - uFlow * 0.014), 1.0).r;
  float webB = texture2D(uTile, vec2(vUvw.x * 9.0 + vUvw.y * 0.23, vUvw.y * 0.08 - uFlow * 0.009), 1.0).r;
  float caustic = smoothstep(0.0, 0.8, webA * 0.6 + webB * 0.5) * smoothstep(0.8, 4.0, length(cameraPosition - vWorld));

  // Light comes from ahead and shines through the folds.
  // The last part opens like a flower and is seen from outside, so there it comes from the visitor's side.
  vec3 toLight = normalize(mix(uAim - vWorld, cameraPosition + vec3(0.0, 3.0, 0.0) - vWorld, smoothstep(66.0, 71.0, vS)));
  vec3 toKey = normalize(vec3(0.35, 0.85, 0.1));
  float lit = smoothstep(-0.55, 0.95, dot(n, toLight) * 0.9 + dot(n, toKey) * 0.55);
  vec3 deep = mix(mix(SAGE, AQUA, 0.30), GLASS, 0.1 + 0.5 * pure);
  vec3 bright = mix(IVORY, PORCELAIN, pure);
  float silk = smoothstep(0.05, 0.95, vFold);
  vec3 colour = mix(deep, bright, lit * mix(0.35, 1.0, silk) + 0.12 * silk);
  colour = mix(colour, BLUSH, still.g * (0.40 - 0.2 * pure));
  colour += (film(facing * 1.6 + vS * 0.06) - 0.5) * (0.05 + 0.16 * fresnel);
  colour = mix(colour, studio(reflect(-v, n)), 0.06 + 0.40 * fresnel);
  colour += caustic * vec3(1.0, 0.96, 0.86) * lit * (0.16 + 0.20 * uPulse);
  colour += vWave * vec3(0.10, 0.11, 0.10);

  float inChamber = smoothstep(3.0, 4.6, vesselAt(vS).z) * step(vS, 60.0);
  inChamber = max(inChamber, smoothstep(44.0, 45.5, vS) * smoothstep(51.6, 51.0, vS));
  if (inChamber > 0.0) {
    vec3 petal = petals(vec2(vUvw.x * 18.0, -vUvw.y * 0.95));
    float behindRings = smoothstep(45.6, 47.2, vS); // quieter there, so the pearls stand out
    float heart = smoothstep(48.3, 50.4, vS);
    vec3 leaf = mix(mix(SAGE, AQUA, 0.22), GLASS, mix(clamp(petal.z * 0.9, 0.0, 1.0), 0.55, behindRings * 0.7));
    leaf = mix(leaf, PORCELAIN, heart * 0.85 + 0.12 * caustic);
    leaf *= 1.0 - petal.y * mix(0.34, 0.07, behindRings);
    leaf *= 1.0 + 0.035 * cos(vUvw.x * 6.2832 * 216.0) * (1.0 - heart); // fine veins
    leaf = mix(leaf, vec3(1.08, 1.06, 1.0), petal.x * mix(0.8, 0.22, behindRings));
    leaf += (film(petal.z * 0.8 + vUvw.x * 3.0) - 0.5) * 0.09;
    colour = mix(colour, leaf, inChamber);
  }

  // The rim of an opening is thicker glass, so it catches light. The rejecting one is flushed with coral.
  float lip = smoothstep(1.35, ${OPENING}, vOpening);
  colour = mix(colour, PORCELAIN * 1.08, lip * lip * 0.75);
  // Side vessels grow lighter with depth, as if each came from its own source of light.
  float isSide = step(0.01, uBehind);
  float depth = smoothstep(0.0, 1.0, vUvw.y);
  colour = mix(colour, mix(mix(SAGE, GLASS, 0.35), PORCELAIN * 1.1, depth) + caustic * 0.1, isSide * 0.9);
  colour = mix(colour, mix(BLUSH, CORAL, 0.25 + 0.6 * depth), uFlushed * 0.8);

  // White light: a clean band with a faint rainbow edge.
  float band = (vS - uFront) / 0.75;
  colour += film(band * 0.35 + 0.1) * exp(-band * band * 0.6) * 0.35 + exp(-band * band * 2.5) * 0.55;

  // Seen from the chamber, the vessel beyond is only light, because the answer stands in front of it.
  colour = mix(colour, PORCELAIN, smoothstep(49.8, 51.5, vS) * smoothstep(47.0, 42.0, uCameraS));

  // A pool of light follows the pointer, with the colours of mother-of-pearl around it.
  vec2 finger = gl_FragCoord.xy / uResolution * 2.0 - 1.0 - uPointer.xy;
  finger.x *= uResolution.x / uResolution.y;
  float touch = dot(finger, finger);
  float glow = uPointer.z * exp(-touch * 6.0);
  colour += glow * (0.10 + 0.8 * caustic) * vec3(1.0, 0.97, 0.88);
  colour += (film(touch * 2.6 - uTime * 0.12) - 0.5) * glow * 0.30;

  float ring = length(vWorld - uRipple.xyz) - uRipple.w * 1.6;
  colour += exp(-ring * ring * 60.0) * max(1.0 - uRipple.w, 0.0) * step(0.001, uRipple.w) * 0.8;
  gl_FragColor = finish(colour, 1.0, vWorld);
}`;

// Distance from a wall point to the nearest side vessel, in units of that vessel's radius.
function openingDistance(s, theta) {
  let nearest = { distance: 9, radius: 1 };
  for (const side of SIDE_VESSELS) {
    const turn = Math.atan2(Math.sin(theta - side.theta), Math.cos(theta - side.theta));
    const distance = Math.hypot(turn * radiusAt(side.s), s - side.s) / side.radius;
    if (distance < nearest.distance) nearest = { distance, radius: side.radius };
  }
  return nearest;
}

// Long folds like draped silk: round crests, narrow valleys, and a slow twist that follows the flow.
function foldHeight(s, theta) {
  const inTube = 1 - smoothstep(2.0, 3.6, radiusAt(s)); // the chamber is smooth, its pattern comes from the shader
  return Math.abs(Math.sin((theta * FOLDS + s * 0.55 + 0.9 * Math.sin(s * 0.37)) / 2)) * mix(s > 60 ? 0.75 : 0.25, 1, inTube);
}

function wallPoint(s, theta, target) {
  const { distance, radius } = openingDistance(s, theta);
  const funnel = 0.75 * radius * Math.exp(-(distance ** 2) * 0.9);
  const r = radiusAt(s) * (1.04 - 0.08 * foldHeight(s, theta)) + funnel;
  centreAt(s, target);
  target.x += Math.cos(theta) * r;
  target.y += Math.sin(theta) * r;
  return target;
}

function createWallGeometry() {
  const columns = AROUND + 1;
  const count = (ROWS + 1) * columns;
  const positions = new Float32Array(count * 3);
  const normals = new Float32Array(count * 3);
  const uvs = new Float32Array(count * 2);
  const walls = new Float32Array(count * 2);
  const index = [];
  const [here, next, alongWall, aroundWall] = [0, 0, 0, 0].map(() => new Vector3());
  const step = 0.02;
  let length = 0;

  for (let row = 0; row <= ROWS; row++) {
    const s = mix(VESSEL.start, VESSEL.end, row / ROWS);
    if (row > 0) {
      const ds = (VESSEL.end - VESSEL.start) / ROWS;
      length += Math.hypot(ds, radiusAt(s) - radiusAt(s - ds)) / Math.max(1, radiusAt(s) / 2.4);
    }
    for (let column = 0; column < columns; column++) {
      const i = row * columns + column;
      const theta = (column / AROUND) * Math.PI * 2;
      wallPoint(s, theta, here).toArray(positions, i * 3);
      alongWall.copy(wallPoint(s + step, theta, next)).sub(here);
      aroundWall.copy(wallPoint(s, theta + step, next)).sub(here);
      aroundWall.cross(alongWall).normalize();
      if (aroundWall.x * Math.cos(theta) + aroundWall.y * Math.sin(theta) > 0) aroundWall.negate();
      aroundWall.toArray(normals, i * 3); // points inwards, to the visitor
      uvs.set([column / AROUND, length], i * 2);
      walls.set([openingDistance(s, theta).distance, foldHeight(s, theta)], i * 2);
      if (row < ROWS && column < AROUND) {
        index.push(i, i + 1, i + columns, i + 1, i + columns + 1, i + columns);
      }
    }
  }
  const geometry = new BufferGeometry();
  geometry.setAttribute("position", new BufferAttribute(positions, 3));
  geometry.setAttribute("normal", new BufferAttribute(normals, 3));
  geometry.setAttribute("uv", new BufferAttribute(uvs, 2));
  geometry.setAttribute("aWall", new BufferAttribute(walls, 2));
  geometry.setIndex(index);
  return geometry;
}

class SideCurve extends Curve {
  constructor(side) {
    super();
    this.side = side;
  }
  getPoint(t, target = new Vector3()) {
    return sidePoint(this.side, mix(0.2, SIDE_LENGTH, t), target);
  }
}

function createSideGeometry(side) {
  const radius = side.radius * OPENING * 1.04;
  const geometry = new TubeGeometry(new SideCurve(side), 40, radius, 40);
  const { position, uv, normal } = geometry.attributes;
  const outward = new Vector3();
  const point = new Vector3();
  for (let i = 0; i < uv.count; i++) {
    // The mouth is wider than the hole in the wall, so no gap shows between them.
    const flare = radius * 0.45 * Math.exp(-uv.getX(i) * 14);
    outward.fromBufferAttribute(normal, i);
    point.fromBufferAttribute(position, i).addScaledVector(outward, flare);
    position.setXYZ(i, point.x, point.y, point.z);
    uv.setXY(i, uv.getY(i), uv.getX(i) * SIDE_LENGTH);
    normal.setXYZ(i, -normal.getX(i), -normal.getY(i), -normal.getZ(i));
  }
  geometry.setAttribute("aWall", new BufferAttribute(new Float32Array(uv.count * 2).fill(2), 2));
  return geometry;
}

export function createVessel(shared, tile, ripple) {
  const group = new Group();
  const createMaterial = (side, behind, flushed) =>
    new ShaderMaterial({
      vertexShader,
      fragmentShader,
      side,
      uniforms: { ...shared, uTile: { value: tile }, uRipple: ripple, uBehind: { value: behind }, uFlushed: { value: flushed } },
    });
  const wallMaterial = createMaterial(DoubleSide, 0, 0);
  const intakeMaterial = createMaterial(BackSide, 0.6, 0);
  const rejectMaterial = createMaterial(BackSide, 0.6, 1);
  const wall = new Mesh(createWallGeometry(), wallMaterial);
  group.add(wall);
  for (const side of SIDE_VESSELS) {
    group.add(new Mesh(createSideGeometry(side), side === REJECT ? rejectMaterial : intakeMaterial));
  }
  for (const mesh of group.children) mesh.frustumCulled = false;

  const perRow = AROUND * 6;
  const rowAt = (s) => Math.round(MathUtils.clamp((s - VESSEL.start) / (VESSEL.end - VESSEL.start), 0, 1) * ROWS);
  return {
    group,
    // Draws only the part of the wall that is near the camera.
    showBetween(from, to) {
      const first = rowAt(from);
      wall.geometry.setDrawRange(first * perRow, (rowAt(to) - first) * perRow);
      group.children.slice(1).forEach((mesh, i) => {
        mesh.visible = SIDE_VESSELS[i].s > from - 2 && SIDE_VESSELS[i].s < to;
      });
    },
    dispose() {
      for (const mesh of group.children) mesh.geometry.dispose();
      for (const material of [wallMaterial, intakeMaterial, rejectMaterial]) material.dispose();
    },
  };
}
