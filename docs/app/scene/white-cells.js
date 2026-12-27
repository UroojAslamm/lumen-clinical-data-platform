// Soft white cells. Each one is a ball whose shader can stretch it, make it crawl, and spread it over the invader.
import { Group, IcosahedronGeometry, Mesh, ShaderMaterial, Vector3 } from "three";
import { INVADER_RADIUS } from "./invader.js";
import { mix, smoothstep } from "./path.js";
import { commonGlsl, surfaceGlsl } from "./shading.js";

// Resting places on the wall around the stage: angle, distance from the middle, depth, size.
const HOMES = [
  [0.25, 1.35, 0.2, 0.27], [1.35, 1.35, -0.5, 0.25], [2.3, 1.3, -1.1, 0.23],
  [3.6, 1.3, -0.9, 0.24], [4.5, 1.35, -0.2, 0.26], [5.5, 1.35, 0.35, 0.25],
];

const deformGlsl = /* glsl */ `
uniform vec3 uPosition, uHeading, uSide, uCore;
uniform float uSize, uWrap, uSeed, uStretch;
float wobble(vec3 p) {
  return sin(p.x * 2.6 + uTime * 1.7 + uSeed) * sin(p.y * 3.1 - uTime * 1.2 + uSeed * 2.0)
    + 0.6 * sin(p.z * 4.3 + uTime * 2.1) * sin(p.x * 3.7 - uSeed);
}
// v is a point of the unit ball. Free: a wobbling body with arms towards its goal. Wrapped: a cap on the invader.
vec3 deform(vec3 v) {
  float front = dot(v, uHeading);
  float arms = pow(max(front, 0.0), 3.0) * (0.55 + 0.45 * sin(v.y * 7.0 + uSeed + uTime * 3.0) * sin(v.x * 6.0));
  vec3 body = v * (1.0 + 0.13 * wobble(v)) + uHeading * (arms * 0.9 + 0.25 * front) * uStretch;
  vec3 free = uPosition + body * uSize;
  float height = dot(v, uSide);
  vec3 around = normalize(uSide + (v - uSide * height) * 1.35);
  float shell = ${INVADER_RADIUS.toFixed(2)} * 1.38 + 0.10 * (height + 1.0) * (1.0 + 0.25 * wobble(v * 1.5));
  return mix(free, uCore + around * shell, uWrap);
}`;

const vertexShader = /* glsl */ `
${commonGlsl}
${deformGlsl}
uniform vec3 uStage;
varying vec3 vWorld, vNormalW, vLocal;
void main() {
  vec3 direction = normalize(position);
  vec3 a = normalize(cross(direction, abs(direction.y) < 0.9 ? vec3(0, 1, 0) : vec3(1, 0, 0)));
  vec3 b = cross(direction, a);
  vec3 here = deform(position);
  vNormalW = normalize(cross(deform(position + a * 0.04) - here, deform(position + b * 0.04) - here));
  vLocal = position;
  vWorld = uStage + here;
  gl_Position = projectionMatrix * viewMatrix * vec4(vWorld, 1.0);
}`;

const fragmentShader = /* glsl */ `
${commonGlsl}
${surfaceGlsl}
uniform sampler2D uTile;
uniform float uPresence, uNucleus;
varying vec3 vWorld, vNormalW, vLocal;
void main() {
  vec3 v = normalize(cameraPosition - vWorld);
  vec3 n = normalize(vNormalW);
  float facing = abs(dot(n, v));
  float rim = pow(1.0 - facing, 2.0);
  float grains = texture2D(uTile, vLocal.xy * 0.8 + vLocal.z * 0.5 + uTime * 0.01).r;
  float lit = 0.5 + 0.5 * dot(n, normalize(vec3(0.35, 0.8, 0.45)));
  vec3 milk = mix(mix(GLASS, BLUE, 0.25), vec3(1.0), 0.35 + 0.65 * lit) + grains * 0.10;
  milk += film(facing * 0.8 + 0.2) * 0.08;
  milk = mix(milk, vec3(1.08), rim * 0.7);
  milk = mix(milk, AQUA, smoothstep(0.30, 0.0, facing) * 0.35); // a fine outline, or white cells vanish in white light
  milk += smoothstep(0.93, 0.98, dot(reflect(-v, n), normalize(vec3(0.4, 0.8, 0.45)))) * 0.6;
  vec3 nucleus = mix(TEAL, AQUA, 0.35 + 0.65 * lit) * (0.9 + 0.3 * lit);
  float alpha = mix(0.50 + 0.45 * rim + 0.10 * grains, 0.72, uNucleus);
  gl_FragColor = finish(mix(milk, nucleus, uNucleus), alpha * uPresence, vWorld);
}`;

// A nucleus with three joined lobes, as in a real neutrophil, placed inside the unit ball.
function createNucleusGeometry() {
  const geometry = new IcosahedronGeometry(1, 8);
  const { position } = geometry.attributes;
  const p = new Vector3();
  for (let i = 0; i < position.count; i++) {
    p.fromBufferAttribute(position, i);
    const lobes = 0.24 + 0.13 * Math.cos(3 * Math.atan2(p.y, p.x)) * Math.hypot(p.x, p.y);
    p.set(p.x * lobes * 1.5, p.y * lobes * 1.5, p.z * 0.24);
    position.setXYZ(i, p.x, p.y, p.z);
  }
  return geometry;
}

export function createWhiteCells(shared, tile) {
  const group = new Group();
  const bodyGeometry = new IcosahedronGeometry(1, 16);
  const nucleusGeometry = createNucleusGeometry();
  const stage = { value: new Vector3() };
  const core = { value: new Vector3() };
  const presence = { value: 0 };

  const cells = HOMES.map(([angle, distance, depth, size], i) => {
    const home = new Vector3(Math.cos(angle) * distance, Math.sin(angle) * distance, depth);
    // Six sides of a box, so together the cells close around the invader without a gap.
    const side = new Vector3().setComponent(i % 3, i < 3 ? 1 : -1).applyAxisAngle(new Vector3(0.6, 0.64, 0.48), 0.7);
    const uniforms = {
      ...shared, uTile: { value: tile }, uStage: stage, uCore: core, uPresence: presence,
      uPosition: { value: home.clone() }, uHeading: { value: new Vector3(1, 0, 0) }, uSide: { value: side },
      uSize: { value: size }, uWrap: { value: 0 }, uSeed: { value: i * 1.7 }, uStretch: { value: 0 },
    };
    const createPart = (geometry, isNucleus) => {
      const mesh = new Mesh(geometry, new ShaderMaterial({
        vertexShader, fragmentShader, transparent: true, depthWrite: !isNucleus,
        uniforms: { ...uniforms, uNucleus: { value: isNucleus ? 1 : 0 } },
      }));
      mesh.frustumCulled = false;
      mesh.renderOrder = isNucleus ? 2 : 3;
      group.add(mesh);
    };
    createPart(nucleusGeometry, true);
    createPart(bodyGeometry, false);
    return { home, side, uniforms };
  });
  const target = new Vector3();

  return {
    group,
    // sense: the cells turn and stretch; reach: 0 = at the wall, 1 = at the invader; wrap: 0 to 1
    update({ stagePosition, invaderPosition, sense, reach, wrap, visible, time }) {
      stage.value.copy(stagePosition);
      core.value.copy(invaderPosition);
      presence.value = visible;
      group.visible = visible > 0.01;
      cells.forEach(({ home, side, uniforms }, i) => {
        // The cells arrive one after another, never in step.
        const own = smoothstep(i * 0.05, 0.75 + i * 0.05, reach);
        target.copy(side).multiplyScalar(INVADER_RADIUS + 0.2).add(invaderPosition);
        const position = uniforms.uPosition.value.lerpVectors(home, target, own);
        // Crawling is uneven: a push, a pause, a push. At rest the cells only drift a little.
        const wander = (1 - own) * 0.07;
        position.x += Math.sin(time * 0.7 + i * 2) * wander;
        position.y += Math.cos(time * 0.6 + i * 3) * wander;
        position.z += Math.sin(own * Math.PI * 3 + i) * 0.05 * Math.sin(own * Math.PI);
        uniforms.uHeading.value.copy(invaderPosition).sub(position).normalize();
        uniforms.uStretch.value = mix(0.15, 1, sense) * (1 - wrap);
        uniforms.uWrap.value = smoothstep(i * 0.04, 0.8 + i * 0.04, wrap);
      });
    },
    dispose() {
      bodyGeometry.dispose();
      nucleusGeometry.dispose();
      for (const mesh of group.children) mesh.material.dispose();
    },
  };
}
