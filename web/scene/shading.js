// Shader code and uniforms that every material shares. Using one finish() everywhere keeps the picture consistent
// and replaces post-processing, which this hardware cannot afford.
import { Vector2, Vector3, Vector4 } from "three";
import { paletteGlsl } from "./palette.js";
import { createPathTexture, pathGlsl } from "./path.js";

export function createSharedUniforms() {
  return {
    uPath: { value: createPathTexture() },
    uTime: { value: 0 },
    uFlow: { value: 0 }, // distance the blood has moved
    uHeart: { value: 0 }, // heartbeats so far, with fraction
    uPulse: { value: 0 }, // strength of the current beat, 0 to 1
    uCameraS: { value: 0 },
    uWindowStart: { value: 0 },
    uFront: { value: 100 }, // where the white light stands; everything beyond it is anonymous
    uAim: { value: new Vector3(0, 0, -10) }, // the point the vessel vanishes into
    uHaze: { value: 14 },
    uQuiet: { value: new Vector4(0, 0, 0, 0) }, // calm area for text: x = left side, y = lower half
    uPointer: { value: new Vector3(0, 0, 0) }, // where the visitor points, -1 to 1, and how strongly it is felt
    uRush: { value: 0 }, // speed of the ride, -1 to 1
    uFrost: { value: 0 },
    uFade: { value: 0 },
    uResolution: { value: new Vector2(1, 1) },
  };
}

export const commonGlsl = /* glsl */ `
${paletteGlsl}
${pathGlsl}
uniform float uTime, uFlow, uHeart, uPulse, uCameraS, uWindowStart, uFront, uRush;
uniform vec3 uPointer;

// Every ring of the chamber hangs at its own depth, sways like a gyroscope and leans towards the pointer.
vec3 orbit(vec3 p, float radius) {
  float turnX = 0.10 * sin(uTime * 0.31 + radius * 2.3) - 0.24 * uPointer.y * uPointer.z;
  float turnY = 0.14 * sin(uTime * 0.27 + radius * 1.7) + 0.30 * uPointer.x * uPointer.z;
  p.yz = mat2(cos(turnX), sin(turnX), -sin(turnX), cos(turnX)) * p.yz;
  p.xz = mat2(cos(turnY), sin(turnY), -sin(turnY), cos(turnY)) * p.xz;
  p.z += (radius - 2.9) * 0.9;
  return p;
}
float anonymity(float s) { return smoothstep(uFront - 0.9, uFront + 0.9, s); }`;

export const surfaceGlsl = /* glsl */ `
uniform vec3 uAim;
uniform float uHaze, uFrost, uFade;
uniform vec4 uQuiet;
uniform vec2 uResolution;

// A bright studio with two soft light boxes. Reflections of it are what makes a surface look like glass.
vec3 studio(vec3 d) {
  vec3 room = mix(GLASS * 0.72, PORCELAIN, smoothstep(-0.7, 0.6, d.y));
  float keyLight = smoothstep(0.80, 0.93, dot(d, normalize(vec3(0.45, 0.75, 0.35))));
  float strip = smoothstep(0.10, 0.02, abs(d.x + 0.55)) * smoothstep(0.1, 0.5, d.z + 0.4);
  return room + keyLight * 1.5 + strip * 0.7;
}

// Thin-film colours, as on a soap bubble or mother-of-pearl, kept pastel.
vec3 film(float phase) {
  vec3 bands = 0.5 + 0.5 * cos(6.2832 * (phase + vec3(0.0, 0.33, 0.62)));
  return mix(vec3(dot(bands, vec3(0.333))), bands, 0.75);
}

vec4 finish(vec3 colour, float alpha, vec3 world) {
  vec3 ray = world - cameraPosition;
  float far = length(ray);
  float ahead = max(dot(ray / far, normalize(uAim - cameraPosition)), 0.0);
  vec3 haze = mix(PORCELAIN, vec3(1.05, 1.04, 1.01), pow(ahead, 24.0));
  colour = mix(haze, colour, exp(-pow(far / uHaze, 1.8)));

  vec2 screen = gl_FragCoord.xy / uResolution;
  float quiet = max(uQuiet.x * smoothstep(0.52, 0.12, screen.x), uQuiet.y * smoothstep(0.55, 0.25, screen.y));
  colour = mix(colour, PORCELAIN, quiet);

  float grey = dot(colour, vec3(0.2126, 0.7152, 0.0722));
  colour = mix(colour, mix(vec3(grey), vec3(0.96, 0.985, 1.0), 0.72), uFrost * 0.9);
  colour = mix(colour, PORCELAIN, uFade);

  // Straight up to 0.9, then a soft shoulder: whites stay clean and highlights do not clip hard.
  vec3 shoulder = 0.9 + 0.1 * (1.0 - exp(-(colour - 0.9) / 0.1));
  colour = mix(colour, shoulder, step(0.9, colour));
  return vec4(pow(max(colour, 0.0), vec3(1.0 / 2.2)), alpha);
}`;
