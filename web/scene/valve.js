// The heart valve: three glass leaflets that open and close with the beat.
import { DoubleSide, Group, Mesh, PlaneGeometry, ShaderMaterial, TorusGeometry } from "three";
import { centreAt, radiusAt, VALVE_S } from "./path.js";
import { commonGlsl, surfaceGlsl } from "./shading.js";

const vertexShader = /* glsl */ `
${commonGlsl}
uniform float uOpen, uTurn;
uniform vec3 uCentre;
uniform float uRadius;
varying vec3 vWorld, vNormalW;
varying vec2 vLeaf;

vec2 direction(float a) { return vec2(cos(a), sin(a)); }

// u runs from one side of the leaflet to the other (-1 to 1), v from the wall (0) to the free edge (1).
vec3 leaflet(float u, float v) {
  float a = uTurn + u * 1.0472;
  vec2 wall = direction(a) * uRadius;
  // Closed, the free edges meet along three lines in the middle. Open, they rest near the wall.
  vec2 closedEdge = direction(uTurn + sign(u) * 1.0472) * uRadius * pow(abs(u), 1.25) + direction(uTurn) * 0.015;
  float scallop = 1.0 - u * u;
  vec2 openEdge = direction(a) * uRadius * (1.0 - 0.17 * scallop);
  float delay = clamp(uOpen * 1.25 - 0.25 * (1.0 - abs(u)), 0.0, 1.0);
  vec2 xy = mix(wall, mix(closedEdge, openEdge, delay), v);
  float belly = sin(v * 3.1416) * scallop;
  xy += direction(uTurn) * belly * mix(-0.10, 0.05, delay) * uRadius;
  // The leaflet hangs from a U-shaped line on the wall and reaches downstream when it opens.
  float along = mix(-0.75 * scallop, mix(0.12, 0.55 + 0.25 * scallop, delay), v) + belly * mix(0.34, 0.0, delay);
  along += sin(v * 9.0 + uTime * 2.0) * 0.012 * scallop;
  return uCentre + vec3(xy, -along);
}
void main() {
  float u = position.x * 2.0, v = position.y + 0.5;
  vWorld = leaflet(u, v);
  vec3 du = leaflet(u + 0.02, v) - vWorld, dv = leaflet(u, v + 0.02) - vWorld;
  vNormalW = normalize(cross(du, dv) + vec3(0.0, 0.0, 1e-5));
  vLeaf = vec2(u, v);
  gl_Position = projectionMatrix * viewMatrix * vec4(vWorld, 1.0);
}`;

const fragmentShader = /* glsl */ `
${commonGlsl}
${surfaceGlsl}
uniform sampler2D uTile;
varying vec3 vWorld, vNormalW;
varying vec2 vLeaf;
void main() {
  vec3 v = normalize(cameraPosition - vWorld);
  vec3 n = normalize(vNormalW);
  n *= sign(dot(n, v) + 1e-5);
  float facing = abs(dot(n, v));
  float fresnel = pow(1.0 - facing, 2.5);
  // Fine fibres run from side to side, as in a real leaflet.
  float bow = vLeaf.y + 0.22 * vLeaf.x * vLeaf.x;
  float fibres = texture2D(uTile, vec2(vLeaf.x * 0.35, bow * 2.2)).r;
  float edge = smoothstep(0.93, 0.985, vLeaf.y);
  float hinge = smoothstep(0.10, 0.0, vLeaf.y);

  vec3 colour = mix(AQUA, GLASS, 0.45 + 0.4 * facing);
  colour += film(facing * 1.1 + vLeaf.y * 0.6) * 0.28 - 0.08;
  colour = mix(colour, studio(reflect(-v, n)), 0.22 + 0.5 * fresnel);
  colour = mix(colour, PORCELAIN * 1.1, max(edge, hinge * 0.7));
  colour += fibres * 0.16;
  float alpha = clamp(0.50 + 0.4 * fresnel + 0.16 * fibres + 0.5 * edge + 0.3 * hinge, 0.0, 0.96);
  gl_FragColor = finish(colour, alpha, vWorld);
}`;

const ringVertex = /* glsl */ `
varying vec3 vWorld, vNormalW;
void main() {
  vWorld = (modelMatrix * vec4(position, 1.0)).xyz;
  vNormalW = normal;
  gl_Position = projectionMatrix * viewMatrix * vec4(vWorld, 1.0);
}`;
const ringFragment = /* glsl */ `
${commonGlsl}
${surfaceGlsl}
varying vec3 vWorld, vNormalW;
void main() {
  vec3 v = normalize(cameraPosition - vWorld);
  vec3 n = normalize(vNormalW);
  float fresnel = pow(1.0 - abs(dot(n, v)), 2.0);
  vec3 colour = mix(mix(GLASS, PORCELAIN, 0.4), studio(reflect(-v, n)), 0.35 + 0.4 * fresnel);
  gl_FragColor = finish(colour, 1.0, vWorld);
}`;

export function createValve(shared, tile) {
  const group = new Group();
  const centre = centreAt(VALVE_S);
  const radius = radiusAt(VALVE_S) * 0.985;
  const open = { value: 0 };
  const leafGeometry = new PlaneGeometry(1, 1, 36, 22);
  for (let i = 0; i < 3; i++) {
    const leaf = new Mesh(leafGeometry, new ShaderMaterial({
      vertexShader, fragmentShader, transparent: true, side: DoubleSide,
      uniforms: {
        ...shared, uTile: { value: tile }, uOpen: open, uCentre: { value: centre }, uRadius: { value: radius },
        uTurn: { value: Math.PI / 2 + (i * Math.PI * 2) / 3 },
      },
    }));
    leaf.renderOrder = 1;
    group.add(leaf);
  }
  const ring = new Mesh(new TorusGeometry(radius * 1.02, 0.075, 14, 90), new ShaderMaterial({
    vertexShader: ringVertex, fragmentShader: ringFragment, uniforms: shared,
  }));
  ring.position.copy(centre);
  group.add(ring);
  for (const mesh of group.children) mesh.frustumCulled = false;

  return {
    group,
    update(beatOpening, cameraS) {
      const distance = Math.abs(cameraS - VALVE_S);
      group.visible = cameraS < VALVE_S + 2 && cameraS > VALVE_S - 26;
      // The valve always lets the visitor through, whatever the heart is doing.
      const visitorPassing = Math.min(1, Math.max(0, (3 - distance) / 1.4));
      open.value = Math.max(beatOpening, visitorPassing);
    },
    dispose() {
      for (const mesh of group.children) {
        mesh.geometry.dispose();
        mesh.material.dispose();
      }
    },
  };
}
