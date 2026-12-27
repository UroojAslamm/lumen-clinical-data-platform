// The five side vessels: four that bring the streams in, and one that carries rejected pearls away.
// The wall, the side tubes and the pearls all use this one description, so pearls really pass the openings.
import { Vector3 } from "three";
import { centreAt, radiusAt } from "./path.js";

// theta: angle on the wall (0 = right, a quarter turn = top). lean: bend towards +s as the vessel leaves the wall.
export const INTAKES = [
  { s: 4.0, theta: 0.35, radius: 0.62, lean: 0.1 },
  { s: 4.9, theta: 1.95, radius: 0.62, lean: 0.1 },
  { s: 5.8, theta: 3.5, radius: 0.62, lean: 0.1 },
  { s: 6.7, theta: 5.05, radius: 0.62, lean: 0.1 },
];
export const REJECT = { s: 15.3, theta: -0.9, radius: 0.72, lean: 0.42 };
export const SIDE_VESSELS = [...INTAKES, REJECT];
export const SIDE_LENGTH = 4.2;

// A point on the centre line of a side vessel, h units outside the main wall.
export function sidePoint({ s, theta, lean }, h, target = new Vector3()) {
  const reach = radiusAt(s) + h;
  centreAt(s, target);
  target.x += Math.cos(theta) * reach;
  target.y += Math.sin(theta) * reach;
  target.z -= lean * Math.max(h, 0) ** 2;
  return target;
}

const vec3List = (vessels) =>
  vessels.map(({ s, theta, lean }) => `vec3(${s.toFixed(3)}, ${theta.toFixed(3)}, ${lean.toFixed(3)})`).join(", ");

export const sideVesselGlsl = /* glsl */ `
const vec3 INTAKES[4] = vec3[4](${vec3List(INTAKES)});
const vec3 REJECT = ${vec3List([REJECT])};
vec3 sidePoint(vec3 vessel, float h) {
  vec3 main = vesselAt(vessel.x);
  vec2 xy = main.xy + vec2(cos(vessel.y), sin(vessel.y)) * (main.z + h);
  return vec3(xy, -vessel.x - vessel.z * h * h);
}`;
