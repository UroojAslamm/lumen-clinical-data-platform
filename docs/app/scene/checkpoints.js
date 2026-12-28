// Four gates along the vessel. Each one is a slim glass ring with the name of its step engraved on a band inside it.
// The visitor flies through them, so the pipeline reads as one continuous line: intake, cleanse, pseudonymize, release.
import { DataTexture, DoubleSide, Group, LinearMipmapLinearFilter, Mesh, PlaneGeometry, ShaderMaterial, TorusGeometry } from "three";
import { centreAt, mix, radiusAt, smoothstep } from "./path.js";
import { commonGlsl, surfaceGlsl } from "./shading.js";

// s: place in the vessel. size: scale of the band. far: distance at which the name appears. lean: how far the name
// moves to the right on wide screens, away from the text. In the chamber the text is in the middle, so the last gate
// keeps its distance until the visitor leaves, and its name stays above the question and the answer.
const GATES = [
  { name: "01 · INTAKE", s: 9.2, size: 1, far: 8.2, lean: 0.5 },
  { name: "02 · CLEANSE", s: 15.2, size: 1, far: 7.6, lean: 0.5 },
  { name: "03 · PSEUDONYMIZE", s: 29.6, size: 1, far: 9, lean: 0.5 },
  { name: "04 · RELEASE", s: 43.4, size: 1.6, far: 12, lean: 0, radius: 2.98, hold: 7.7, last: 48.6 },
];
const BAND = 0.3; // height of the engraved band
const WIDTH = 1024; // pixels of a label; its height is an eighth of that
const HEIGHT = WIDTH / 8;
const FONT = '700 70px "Instrument Sans"';
const SPACING = 12;
const TALL_SCALE = 0.68; // on a phone the gates are smaller, so the names stay below the buttons at the top
const ANSWER_S = [35.1, 35.6]; // the question fills a phone screen, so there the last name waits for the answer
const LINEAR_FILTER = 1006; // three.js constant LinearFilter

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
uniform float uShow;
varying vec3 vWorld, vNormalW;
void main() {
  vec3 v = normalize(cameraPosition - vWorld);
  vec3 n = normalize(vNormalW);
  float fresnel = pow(max(1.0 - abs(dot(n, v)), 0.0), 2.0);
  vec3 colour = mix(mix(AQUA, PORCELAIN, 0.55), studio(reflect(-v, n)), 0.4 + 0.4 * fresnel);
  colour += film(fresnel + vWorld.y * 0.3) * 0.16 - 0.05;
  gl_FragColor = finish(colour, 0.94 * uShow, vWorld);
}`;

const labelVertex = /* glsl */ `
uniform float uRadius, uArc, uBand, uTurn;
varying vec2 vPlace;
varying vec3 vWorld;
void main() {
  vPlace = position.xy + 0.5;
  float angle = uTurn - position.x * uArc;
  float radius = uRadius + position.y * uBand;
  vWorld = (modelMatrix * vec4(cos(angle) * radius, sin(angle) * radius, 0.0, 1.0)).xyz;
  gl_Position = projectionMatrix * viewMatrix * vec4(vWorld, 1.0);
}`;
const labelFragment = /* glsl */ `
${commonGlsl}
${surfaceGlsl}
uniform sampler2D uLabel;
uniform float uShow;
varying vec2 vPlace;
varying vec3 vWorld;
void main() {
  float ink = texture2D(uLabel, vec2(vPlace.x, 1.0 - vPlace.y)).r;
  float ends = smoothstep(0.0, 0.16, vPlace.x) * smoothstep(1.0, 0.84, vPlace.x);
  float across = smoothstep(0.0, 0.3, vPlace.y) * smoothstep(1.0, 0.7, vPlace.y);
  vec3 colour = mix(mix(PORCELAIN, vec3(1.0), 0.6), TEAL * 0.62, ink);
  float alpha = max(ink, 0.9 * ends * across);
  // The name is a sign, so the haze of the vessel must not swallow it: it is lit from close by.
  gl_FragColor = finish(colour, alpha * uShow, mix(cameraPosition, vWorld, 0.3));
}`;

function drawLabel(name) {
  const canvas = document.createElement("canvas");
  canvas.width = WIDTH;
  canvas.height = HEIGHT;
  const pen = canvas.getContext("2d", { willReadFrequently: true });
  pen.font = FONT;
  pen.fillStyle = "#fff";
  pen.textBaseline = "middle";
  const widths = [...name].map((sign) => pen.measureText(sign).width + SPACING);
  let x = (WIDTH - widths.reduce((sum, width) => sum + width, -SPACING)) / 2;
  [...name].forEach((sign, i) => {
    pen.fillText(sign, x, HEIGHT / 2 + 3);
    x += widths[i];
  });
  const { data } = pen.getImageData(0, 0, WIDTH, HEIGHT);
  // Transparent pixels are black, and the text is white, so any colour channel holds the ink.
  const pixels = new Uint8Array(data.length);
  for (let i = 3; i < data.length; i += 4) pixels.fill(data[i], i - 3, i + 1);
  const texture = new DataTexture(pixels, WIDTH, HEIGHT);
  texture.generateMipmaps = true;
  texture.minFilter = LinearMipmapLinearFilter;
  texture.magFilter = LINEAR_FILTER;
  texture.anisotropy = 4;
  texture.needsUpdate = true;
  return texture;
}

/** Resolves when the font is there and the names are drawn. A missing font falls back to the system's. */
export async function createCheckpoints(shared) {
  await document.fonts.load(FONT, "0123 · INTAKE").catch(() => {});
  const group = new Group();
  const plane = new PlaneGeometry(1, 1, 48, 1);
  const gates = GATES.map(({ name, s, size, far, lean, hold = 0, last = s, radius = radiusAt(s) * 0.97 }) => {
    const show = { value: 0 };
    const turn = { value: Math.PI / 2 };
    const place = centreAt(s);
    const rings = [[radius, 0.02 * size], [radius - (BAND + 0.05) * size, 0.007 * size]].map(([r, tube]) => new Mesh(
      new TorusGeometry(r, tube, 10, 120),
      new ShaderMaterial({
        vertexShader: ringVertex, fragmentShader: ringFragment, transparent: true, uniforms: { ...shared, uShow: show },
      })));
    const middle = radius - (BAND / 2 + 0.025) * size;
    const texture = drawLabel(name);
    const label = new Mesh(plane, new ShaderMaterial({
      vertexShader: labelVertex, fragmentShader: labelFragment, transparent: true, side: DoubleSide,
      depthTest: false, depthWrite: false, // pearls pass behind the name, never over it
      uniforms: {
        ...shared, uShow: show, uTurn: turn, uLabel: { value: texture }, uRadius: { value: middle },
        uBand: { value: BAND * size }, uArc: { value: (8 * BAND * size) / middle },
      },
    }));
    label.renderOrder = 4;
    const meshes = [...rings, label];
    for (const mesh of meshes) {
      mesh.position.copy(place);
      mesh.frustumCulled = false;
    }
    group.add(...meshes);
    return { s, far, size, lean, hold, last, show, turn, meshes, texture };
  });

  return {
    group,
    update(cameraS) {
      const { x, y } = shared.uResolution.value;
      const wide = smoothstep(0.75, 1.2, x / y);
      for (const { s, far, size, lean, hold, last, show, turn, meshes } of gates) {
        const place = Math.min(last, Math.max(s, cameraS + hold));
        const distance = place - cameraS;
        turn.value = Math.PI / 2 - lean * wide;
        show.value = smoothstep(0.9 * size, 2.2 * size, distance) * (1 - smoothstep(far - 1.4, far, distance));
        if (hold) show.value *= mix(smoothstep(...ANSWER_S, cameraS), 1, wide);
        for (const mesh of meshes) {
          mesh.scale.setScalar(mix(TALL_SCALE, 1, wide));
          mesh.visible = show.value > 0.01;
          mesh.position.z = -place;
        }
      }
    },
    dispose() {
      plane.dispose();
      for (const { meshes, texture } of gates) {
        texture.dispose();
        for (const mesh of meshes) {
          mesh.geometry.dispose();
          mesh.material.dispose();
        }
      }
    },
  };
}
