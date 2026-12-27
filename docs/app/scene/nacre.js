// Mother-of-pearl shading, shared by the pearls and by the repaired visitor in the defence chapter.
export const nacreGlsl = /* glsl */ `
// n is the surface direction as the camera sees it: x right, y up, z towards the viewer.
vec3 nacre(vec3 base, vec3 n) {
  float light = clamp(dot(n, normalize(vec3(0.35, 0.65, 0.55))) * 0.6 + 0.4, 0.0, 1.0);
  float rim = pow(1.0 - n.z, 2.5);
  vec3 shade = base * mix(vec3(0.34, 0.50, 0.50), vec3(1.02), light);
  shade += (film(n.z * 1.1 + n.y * 0.3 + n.x * 0.15) - 0.5) * 0.20;
  shade += base * BLUSH * smoothstep(0.1, 0.9, -n.y) * 0.18; // light bounced up from below
  shade = mix(shade, PORCELAIN * 1.05, rim * 0.42);
  vec2 glint = n.xy - vec2(0.30, 0.42);
  shade += smoothstep(0.016, 0.003, dot(glint, glint)) * 0.9;
  shade += exp(-dot(glint, glint) * 6.0) * 0.28;
  return shade;
}`;
