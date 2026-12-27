// A translucent membrane that closes in front of the camera like an iris when a request is refused.
import { Mesh, PlaneGeometry, ShaderMaterial } from "three";
import { commonGlsl, surfaceGlsl } from "./shading.js";

const fragmentShader = /* glsl */ `
${commonGlsl}
${surfaceGlsl}
uniform sampler2D uTile;
uniform float uClosed;
void main() {
  vec2 p = (gl_FragCoord.xy - 0.5 * uResolution) / uResolution.y;
  float r = length(p), angle = atan(p.y, p.x);
  float swirl = angle + (1.0 - uClosed) * 1.4 + r * 0.9;
  float opening = (1.0 - uClosed) * (1.25 + 0.05 * sin(swirl * 9.0)) - 0.02;
  float inside = smoothstep(opening, opening + 0.012, r);
  if (inside < 0.01) discard;
  // Folds run towards the middle, where the tissue is gathered.
  vec4 grain = texture2D(uTile, vec2(swirl * 0.4775, r * 0.35));
  float fold = 0.5 + 0.5 * sin(swirl * 27.0 + (grain.b - 0.5) * 14.0);
  fold = mix(0.6, fold, smoothstep(0.02, 0.5, r));
  float lip = smoothstep(opening + 0.10, opening, r) * step(0.0, opening);
  vec3 colour = mix(mix(GLASS, AQUA, 0.18), vec3(1.0), 0.35 + 0.55 * fold);
  colour += film(r * 1.4 + fold * 0.25) * 0.12 - 0.04;
  colour = mix(colour, vec3(1.05), lip * 0.8);
  gl_FragColor = finish(colour, inside * (0.80 + 0.14 * fold), cameraPosition + vec3(0.0, 0.0, -0.1));
}`;

export function createMembrane(shared, tile) {
  const closed = { value: 0 };
  const mesh = new Mesh(new PlaneGeometry(2, 2), new ShaderMaterial({
    vertexShader: "void main() { gl_Position = vec4(position.xy, 0.0, 1.0); }",
    fragmentShader, transparent: true, depthTest: false, depthWrite: false,
    uniforms: { ...shared, uTile: { value: tile }, uClosed: closed },
  }));
  mesh.frustumCulled = false;
  mesh.renderOrder = 10;
  return {
    mesh,
    close(amount) {
      closed.value = amount;
      mesh.visible = amount > 0.001;
    },
    dispose() {
      mesh.geometry.dispose();
      mesh.material.dispose();
    },
  };
}
