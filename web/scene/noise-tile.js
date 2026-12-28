// Draws one repeating texture at start, so the wall needs a few cheap lookups instead of live noise.
// Red: web of light. Green: fine capillaries. Blue and alpha: slope of soft ripples in the glass.
import {
  LinearMipmapLinearFilter, Mesh, OrthographicCamera, PlaneGeometry, RepeatWrapping, Scene, ShaderMaterial,
  WebGLRenderTarget,
} from "three";

const SIZE = 1024;

const fragmentShader = /* glsl */ `
varying vec2 vUv;
vec2 hash(vec2 p) {
  p = vec2(dot(p, vec2(127.1, 311.7)), dot(p, vec2(269.5, 183.3)));
  return fract(sin(p) * 43758.5453);
}
float noise(vec2 p, float period) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
  float a = hash(mod(i, period)).x, b = hash(mod(i + vec2(1, 0), period)).x;
  float c = hash(mod(i + vec2(0, 1), period)).x, d = hash(mod(i + vec2(1, 1), period)).x;
  return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}
// Distance to the border between random cells; the borders form a net.
float cellBorder(vec2 p, float period) {
  float nearest = 9.0, second = 9.0;
  for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
    vec2 cell = floor(p) + vec2(x, y);
    float d = length(cell + 0.15 + 0.7 * hash(mod(cell, period)) - p);
    if (d < nearest) { second = nearest; nearest = d; } else second = min(second, d);
  }
  return second - nearest;
}
vec2 warp(vec2 uv, float period) {
  return vec2(noise(uv * period, period), noise(uv * period + 37.0, period)) - 0.5;
}
float ripple(vec2 uv) {
  return noise(uv * 5.0 + warp(uv, 4.0) * 1.2, 5.0) + 0.4 * noise(uv * 12.0, 12.0);
}
void main() {
  float web = pow(1.0 - smoothstep(0.0, 0.42, cellBorder(vUv * 7.0 + warp(vUv, 6.0) * 1.3, 7.0)), 2.2);
  float width = 0.025 + 0.05 * noise(vUv * 6.0, 6.0);
  float vessels = 1.0 - smoothstep(width * 0.3, width, cellBorder(vUv * 5.0 + warp(vUv, 11.0) * 0.8, 5.0));
  vessels *= smoothstep(0.42, 0.68, noise(vUv * 4.0 + 11.0, 4.0));
  float e = 1.0 / 256.0, here = ripple(vUv);
  vec2 slope = vec2(ripple(vUv + vec2(e, 0)) - here, ripple(vUv + vec2(0, e)) - here) / e;
  gl_FragColor = vec4(web, vessels, 0.5 + slope * 0.06);
}`;

/* ready: a promise. The texture is empty until then, because preparing a shader can take seconds on some computers. */
export function createNoiseTile(renderer) {
  const target = new WebGLRenderTarget(SIZE, SIZE, {
    wrapS: RepeatWrapping, wrapT: RepeatWrapping, minFilter: LinearMipmapLinearFilter, generateMipmaps: true,
    anisotropy: 4, depthBuffer: false,
  });
  const draw = async () => {
    const material = new ShaderMaterial({
      vertexShader: "varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy * 2.0, 0.0, 1.0); }",
      fragmentShader,
    });
    const quad = new Mesh(new PlaneGeometry(1, 1), material);
    quad.frustumCulled = false;
    const scene = new Scene().add(quad);
    const camera = new OrthographicCamera();
    renderer.setRenderTarget(target); // the shader depends on where it draws, also while it is prepared
    const prepared = renderer.compileAsync(scene, camera);
    renderer.setRenderTarget(null);
    await prepared;
    renderer.setRenderTarget(target);
    renderer.render(scene, camera);
    renderer.setRenderTarget(null);
    quad.geometry.dispose();
    material.dispose();
  };
  const ready = draw();
  return { ready, texture: target.texture, redraw: draw, dispose: () => target.dispose() };
}
