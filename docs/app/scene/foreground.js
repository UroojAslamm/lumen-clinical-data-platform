// A few large pearls close to the lens, out of focus. They give the picture depth and a sense of scale.
import { InstancedBufferAttribute, InstancedBufferGeometry, Mesh, PlaneGeometry, ShaderMaterial } from "three";
import { commonGlsl, surfaceGlsl } from "./shading.js";

const COUNT = 9;

const vertexShader = /* glsl */ `
${commonGlsl}
attribute vec4 aSeed;
varying vec2 vCorner;
varying vec3 vWorld, vColour;
varying float vAlpha;
void main() {
  float travel = fract(aSeed.x + uFlow * 0.045 * (0.7 + 0.6 * aSeed.y)); // from behind the lens into the picture
  float depth = mix(0.35, 2.4, travel);
  float angle = aSeed.z * 6.2832;
  float halfHeight = depth / projectionMatrix[1][1];
  float halfWidth = depth / projectionMatrix[0][0];
  // Along the border on the right, away from the text.
  vec2 border = vec2(abs(cos(angle)) * 0.75 + 0.3, sign(sin(angle)) * mix(0.7, 1.0, abs(sin(angle))));
  vec2 place = border * vec2(halfWidth, halfHeight);
  float size = mix(0.05, 0.11, aSeed.w);
  int stream = int(aSeed.y * 4.0);
  vec3 dye = stream == 0 ? AQUA : stream == 1 ? LEAF : stream == 2 ? AMBER : BLUE;
  vColour = mix(dye, IVORY, anonymity(uCameraS + depth));
  vAlpha = smoothstep(0.0, 0.25, travel) * smoothstep(1.0, 0.6, travel) * 0.4;
  vCorner = position.xy * 2.0;
  vec4 view = vec4(place + vCorner * size, -depth, 1.0);
  vWorld = (inverse(viewMatrix) * view).xyz;
  gl_Position = projectionMatrix * view;
}`;

const fragmentShader = /* glsl */ `
${commonGlsl}
${surfaceGlsl}
varying vec2 vCorner;
varying vec3 vWorld, vColour;
varying float vAlpha;
void main() {
  float r = length(vCorner);
  float disc = smoothstep(1.0, 0.62, r);
  vec3 colour = vColour * mix(0.72, 1.12, smoothstep(-0.8, 0.8, vCorner.y + vCorner.x * 0.4));
  colour += smoothstep(0.5, 0.0, length(vCorner - vec2(0.25, 0.35))) * 0.35;
  gl_FragColor = finish(colour, disc * vAlpha, vWorld);
}`;

export function createForeground(shared) {
  const square = new PlaneGeometry(1, 1);
  const geometry = new InstancedBufferGeometry();
  geometry.index = square.index;
  geometry.attributes.position = square.attributes.position;
  // Irrational-looking steps spread the pearls evenly without a visible pattern.
  const steps = [0.618, 0.755, 0.382, 0.57];
  const seeds = Float32Array.from({ length: COUNT * 4 }, (_, i) => (Math.floor(i / 4) * steps[i % 4] + 0.1) % 1);
  geometry.setAttribute("aSeed", new InstancedBufferAttribute(seeds, 4));
  geometry.instanceCount = COUNT;
  const material = new ShaderMaterial({
    vertexShader, fragmentShader, uniforms: shared, transparent: true, depthWrite: false, depthTest: false,
  });
  const mesh = new Mesh(geometry, material);
  mesh.frustumCulled = false;
  mesh.renderOrder = 5;
  return {
    mesh,
    dispose() {
      geometry.dispose();
      material.dispose();
    },
  };
}
