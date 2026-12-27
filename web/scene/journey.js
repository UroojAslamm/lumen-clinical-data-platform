// Where the camera is and what the world does at each scroll position. All stage directions live in this file.
import { MathUtils, Vector3 } from "three";
import { centreAt, mix, radiusAt, RINGS_S, smoothstep } from "./path.js";
import { WINDOW } from "./pearls.js";

export const LAST_PROGRESS = 6;

// [progress, distance in the vessel]. Close values make the camera linger, far values make it travel.
const TRAVEL = [
  [0, 0.2], [0.45, 3.2], [1, 8.4], [1.62, 12.8], [2, 19.5], [2.6, 27.5], [3, 34.2], [3.72, 36],
  [4, 52], [4.7, 55], [5.15, 76], [6, 77.8],
];
// Per chapter: shift of the picture on wide screens (x), on tall screens (y), and how far one can see.
const CHAPTERS = [
  { shiftX: 0.22, shiftY: 0.3, haze: 15, quietX: 0.2, quietY: 0.4 },
  { shiftX: 0.3, shiftY: 0.3, haze: 15, quietX: 0.5, quietY: 0.55 },
  { shiftX: 0.3, shiftY: 0.3, haze: 15, quietX: 0.45, quietY: 0.55 },
  { shiftX: 0, shiftY: 0.25, haze: 34, quietX: 0, quietY: 0.45 },
  { shiftX: 0.36, shiftY: 0.35, haze: 15, quietX: 0.4, quietY: 0.55 },
  { shiftX: 0.1, shiftY: 0.2, haze: 19, quietX: 0.2, quietY: 0.45 },
];
// Progress at which each chapter's still picture is taken when motion is reduced.
export const STILLS = [0.45, 1.55, 2.4, 3.3, 4.3, 5.6];

const LOOK_AHEAD = 7;
const LOOK_BACK = 11;
const WIDE_FOV = 50;
const RUSH_FOV = 16; // a fast ride widens the view, as at high speed
const TALL_FOV = 64;

function travelAt(progress) {
  const i = Math.max(1, TRAVEL.findIndex(([p]) => p >= progress));
  const [p0, s0] = TRAVEL[i - 1];
  const [p1, s1] = TRAVEL[i];
  // Slopes from the neighbours (Fritsch-Carlson, simplified) keep the ride smooth and never backwards.
  const slope = (j) => {
    if (j <= 0 || j >= TRAVEL.length - 1) return 0;
    const before = (TRAVEL[j][1] - TRAVEL[j - 1][1]) / (TRAVEL[j][0] - TRAVEL[j - 1][0]);
    const after = (TRAVEL[j + 1][1] - TRAVEL[j][1]) / (TRAVEL[j + 1][0] - TRAVEL[j][0]);
    return (2 * before * after) / (before + after);
  };
  const span = p1 - p0;
  return MathUtils.clamp(hermite((progress - p0) / span, s0, s1, slope(i - 1) * span, slope(i) * span), s0, s1);
}

function hermite(t, a, b, slopeA, slopeB) {
  const t2 = t * t;
  const t3 = t2 * t;
  return (2 * t3 - 3 * t2 + 1) * a + (t3 - 2 * t2 + t) * slopeA + (3 * t2 - 2 * t3) * b + (t3 - t2) * slopeB;
}

function chapterValue(name, progress) {
  const position = MathUtils.clamp(progress, 0, CHAPTERS.length - 1);
  const i = Math.min(Math.floor(position), CHAPTERS.length - 2);
  return mix(CHAPTERS[i][name], CHAPTERS[i + 1][name], smoothstep(0.72, 1, position - i));
}

export function createJourney(camera, shared) {
  const target = new Vector3();
  const behind = new Vector3();
  let aspect = 1;
  let fov = WIDE_FOV;

  return {
    resize(width, height) {
      aspect = width / height;
      fov = mix(TALL_FOV, WIDE_FOV, smoothstep(0.6, 1.3, aspect));
      camera.aspect = aspect;
    },

    // sway moves the camera a little with each heartbeat. pointer moves the visitor's head, rush is the speed.
    // Returns facts that other parts need.
    place(progress, time, sway, pointer, rush) {
      const travelled = travelAt(progress);
      const s = travelled + sway * 0.16;
      const turned = smoothstep(4.62, 5, progress);
      const wide = smoothstep(0.75, 1.2, aspect);

      centreAt(s, camera.position);
      camera.position.x += Math.sin(time * 0.31) * 0.05;
      camera.position.y += Math.sin(time * 0.43 + 1) * 0.04;
      // Looking ahead along the vessel; at the end the camera turns around and looks back into it.
      centreAt(s + LOOK_AHEAD, target).sub(camera.position);
      centreAt(s - LOOK_BACK, behind).sub(camera.position);
      const yawAhead = Math.atan2(target.x, -target.z);
      const yawBehind = MathUtils.euclideanModulo(Math.atan2(behind.x, -behind.z), 2 * Math.PI);
      const yaw = mix(yawAhead, yawBehind, turned);
      const rise = mix(target.y / LOOK_AHEAD, behind.y / LOOK_BACK, turned);
      const gather = smoothstep(2.78, 3.1, progress) * (1 - smoothstep(3.78, 3.97, progress));
      const focus = mix(LOOK_AHEAD, RINGS_S - s, gather); // in the chamber the eyes stay on the rings
      target.set(Math.sin(yaw), rise, -Math.cos(yaw)).multiplyScalar(focus).add(camera.position);
      // The head moves with the pointer while the eyes stay on the same point: near things shift, far ones do not.
      const room = Math.min(radiusAt(s), 3.4) * 0.27 * pointer.z;
      camera.position.x += pointer.x * room;
      camera.position.y += pointer.y * room * 0.8;
      camera.up.set(Math.sin(time * 0.17) * 0.02 + rush * 0.16 - pointer.x * pointer.z * 0.05, 1, 0);
      camera.lookAt(target);

      // A lens shift moves the vanishing point away from the text without tilting the picture.
      camera.fov = fov + RUSH_FOV * Math.abs(rush);
      camera.updateProjectionMatrix();
      camera.projectionMatrix.elements[8] = -chapterValue("shiftX", progress) * wide;
      camera.projectionMatrix.elements[9] = -chapterValue("shiftY", progress) * (1 - wide);
      camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();

      shared.uCameraS.value = s;
      shared.uWindowStart.value = s - mix(3, WINDOW - 2, turned);
      shared.uAim.value.copy(centreAt(mix(s + 14, s - 16, turned), target));
      shared.uHaze.value = chapterValue("haze", progress);
      shared.uQuiet.value.set(
        chapterValue("quietX", progress) * wide, chapterValue("quietY", progress) * (1 - wide), 0, 0);
      shared.uFront.value = mix(38, 14, smoothstep(1.95, 2.75, progress));
      return {
        s,
        travelled,
        gather,
        // The rings must fit the width of a tall screen.
        ringScale: Math.min(1, (9 * Math.tan(MathUtils.degToRad(fov / 2)) * aspect * 0.94) / 3.95) * 0.9,
      };
    },
  };
}
