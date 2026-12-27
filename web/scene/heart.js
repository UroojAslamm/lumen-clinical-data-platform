// The heartbeat. It drives the flow, the valve and the wave in the wall, so everything moves together.
import { mix, smoothstep } from "./path.js";

const BEATS_PER_SECOND = 0.78;
const RESTING_SPEED = 0.5;
const SURGE_SPEED = 1.7;

export function createHeart() {
  let beats = 0;
  let flow = 0;
  return {
    // pace: 1 = normal, near 0 = frozen. The flow is summed up step by step, so a change of pace never makes it jump.
    advance(dt, pace) {
      beats += dt * BEATS_PER_SECOND * mix(0.35, 1, pace);
      const phase = beats % 1;
      const pulse = smoothstep(0, 0.14, phase) * (1 - smoothstep(0.2, 0.62, phase));
      const valveOpen = smoothstep(0, 0.16, phase) * (1 - smoothstep(0.42, 0.66, phase));
      flow += dt * pace * (RESTING_SPEED + SURGE_SPEED * pulse);
      return { beats, flow, pulse, valveOpen };
    },
  };
}
