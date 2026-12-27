// Where the camera is and what the world does at each scroll position. All stage directions live in this file.
import { MathUtils, Vector3 } from "three";
import { centreAt, mix, smoothstep } from "./path.js";
import { WINDOW } from "./pearls.js";

export const LAST_PROGRESS = 6;

// [progress, distance in the vessel]. Close values make the camera linger, far values make it travel.
const TRAVEL = [
  [0, 1.5], [0.6, 3], [1, 9.6], [1.65, 11.6], [2, 18.5], [2.7, 23.5], [3, 34.6], [3.6, 35.2],
  [4, 53.2], [4.55, 54.6], [5, 76.4], [6, 77.8],
];
// Per chapter: shift of the picture on wide screens (x), on tall screens (y), and how far one can see.
const CHAPTERS = [
  { shiftX: 0.3, shiftY: 0.3, haze: 13, quietX: 0.5, quietY: 0.55 },
  { shiftX: 0.24, shiftY: 0.3, haze: 13, quietX: 0.5, quietY: 0.55 },
  { shiftX: 0.3, shiftY: 0.3, haze: 13, quietX: 0.5, quietY: 0.55 },
  { shiftX: 0, shiftY: 0.25, haze: 34, quietX: 0, quietY: 0.45 },
  { shiftX: 0.26, shiftY: 0.35, haze: 15, quietX: 0.5, quietY: 0.55 },
  { shiftX: 0.1, shiftY: 0.2, haze: 19, quietX: 0.2, quietY: 0.45 },
];
// Progress at which each chapter's still picture is taken when motion is reduced.
export const STILLS = [0.45, 1.55, 2.4, 3.3, 4.3, 5.6];

const LOOK_AHEAD = 7;
const LOOK_BACK = 11;
const WIDE_FOV = 50;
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

  return {
    resize(width, height) {
      aspect = width / height;
      camera.fov = mix(TALL_FOV, WIDE_FOV, smoothstep(0.6, 1.3, aspect));
      camera.aspect = aspect;
    },

    // sway moves the camera a little with each heartbeat. Returns facts that other parts need.
    place(progress, time, sway) {
      const s = travelAt(progress) + sway * 0.16;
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
      target.set(Math.sin(yaw), rise, -Math.cos(yaw)).add(camera.position);
      camera.up.set(Math.sin(time * 0.17) * 0.02, 1, 0);
      camera.lookAt(target);

      // A lens shift moves the vanishing point away from the text without tilting the picture.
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
        gather: smoothstep(2.78, 3.12, progress) * (1 - smoothstep(3.7, 3.95, progress)),
        // The rings must fit the width of a tall screen.
        ringScale: Math.min(1, (9 * Math.tan(MathUtils.degToRad(camera.fov / 2)) * aspect * 0.94) / 3.95),
      };
    },
  };
}
