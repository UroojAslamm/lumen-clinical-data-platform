// All colours of the scene in one place, as hex for reading and as linear GLSL constants for the shaders.
import { Color } from "three";

const HEX = {
  PORCELAIN: "#fbf8f2",
  IVORY: "#f3eee3",
  SAGE: "#8fae9b",
  TEAL: "#0f6b66",
  AQUA: "#2f9c94",
  GLASS: "#b9d3ca",
  LEAF: "#a4c39c",
  AMBER: "#e6b566",
  BLUE: "#79aede",
  CORAL: "#e4664f",
  BLUSH: "#f1cfc2",
};

// The brightest haze after the tone curve in shading.js. The empty background has to match it.
export const backgroundColor = new Color("#fcfcfb");

// THREE.Color converts sRGB hex to linear light, so the shaders can add and mix colours correctly.
export const paletteGlsl = Object.entries(HEX)
  .map(([name, hex]) => {
    const { r, g, b } = new Color(hex);
    return `const vec3 ${name} = vec3(${r.toFixed(4)}, ${g.toFixed(4)}, ${b.toFixed(4)});`;
  })
  .join("\n");
