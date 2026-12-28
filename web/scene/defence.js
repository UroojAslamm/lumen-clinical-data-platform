// The immune response. One attack is a short film: every value below is a function of the seconds since it started.
import { Group, Vector3 } from "three";
import { createInvader, INVADER_RADIUS } from "./invader.js";
import { createMembrane } from "./membrane.js";
import { centreAt, radiusAt, smoothstep } from "./path.js";
import { createWhiteCells } from "./white-cells.js";

const LENGTH = 2.9;
const HURRY = 7; // a running attack is played this much faster when a new one starts
const STAGE_AHEAD = 4.1; // distance from the camera to the place where it happens
const ENTRY = new Vector3(1.5, 0.75, 2.6); // the invader comes in close to the lens, from the right
const EXIT = new Vector3(1.75, 0.45, -1.9); // where the wall lets it out
// Reduced motion shows two stills instead of the film: [seconds on screen, moment of the film].
const STILLS = [[1.0, 1.25], [1.3, 2.05]];
const FADE = 0.25;

const NOTHING = { heal: 0, dissolve: 0, calm: 0, halo: 0, carried: 0, release: 0, drift: 0, membrane: 0 };

// What happens after the cells have closed around the invader.
const OUTCOMES = {
  blocked: (t) => ({ dissolve: smoothstep(1.25, 2.3, t), release: smoothstep(1.9, 2.7, t) }),
  removed: (t) => ({ carried: smoothstep(1.3, 2.3, t), release: smoothstep(2.3, 2.8, t) }),
  repaired: (t) => ({ heal: smoothstep(1.2, 1.75, t), release: smoothstep(1.4, 2.1, t), drift: smoothstep(2.2, 2.9, t) }),
  flagged: (t) => ({
    heal: 0.45 * smoothstep(1.2, 1.7, t), calm: smoothstep(1.2, 1.7, t), release: smoothstep(1.35, 2.0, t),
    halo: smoothstep(1.6, 2.0, t), drift: smoothstep(2.4, 2.9, t),
  }),
  refused: (t) => ({ membrane: smoothstep(0.8, 1.4, t) * (1 - smoothstep(2.4, 2.9, t)), dissolve: t > 1.7 ? 1 : 0 }),
};

export function createDefence(shared, tile, ripple, reducedMotion) {
  const group = new Group();
  const cells = createWhiteCells(shared, tile);
  const invader = createInvader(shared, tile);
  const membrane = createMembrane(shared, tile);
  group.add(cells.group, invader.group, membrane.mesh);

  const stage = new Vector3();
  const position = new Vector3();
  let running = null; // { outcome, resolve, elapsed, rate }
  let waiting = null; // the next attack, while the running one is being finished
  let fade = 0;

  function begin(attack) {
    running = attack;
    waiting = null;
  }
  function finish() {
    running.resolve();
    running = null;
    fade = 0;
    ripple.value.w = 0;
    if (waiting) begin(waiting);
  }

  // The moment of the film to show. With reduced motion it jumps between two stills behind a short fade.
  function moment(elapsed) {
    if (!reducedMotion) return elapsed;
    const [[first, before], [second, after]] = STILLS;
    const untilCut = Math.min(Math.abs(elapsed - first), Math.abs(elapsed - first - second), elapsed);
    fade = 1 - Math.min(1, untilCut / FADE);
    if (elapsed >= first + second) return LENGTH;
    return elapsed < first ? before : after;
  }

  function drawAttack(t, view) {
    const play = { ...NOTHING, ...OUTCOMES[running.outcome](t) };
    const entered = 1 - (1 - Math.min(1, t / 0.65)) ** 3;
    const refused = running.outcome === "refused";
    position.copy(ENTRY).multiplyScalar(1 - entered);
    position.addScaledVector(EXIT, play.carried);
    position.z -= play.drift * 3;
    position.x += Math.sin(t * 9) * 0.02 * (1 - play.release);
    const leaving = smoothstep(0.75, 1, play.carried);

    invader.group.visible = leaving < 1;
    invader.group.position.copy(stage).add(position);
    invader.group.scale.setScalar(INVADER_RADIUS * (1 - 0.72 * play.drift) * (1 - leaving));
    invader.show(play, shared.uTime.value, view.camera);
    membrane.close(play.membrane);
    ripple.value.set(stage.x + EXIT.x, stage.y + EXIT.y, stage.z + EXIT.z, play.carried > 0 ? smoothstep(1.9, 2.7, t) : 0);

    const reach = smoothstep(0.3, 1.05, t) * (1 - play.release);
    cells.update({
      stagePosition: stage,
      invaderPosition: position,
      sense: smoothstep(0.2, 0.45, t) * (1 - play.release),
      reach: refused ? reach * 0.45 : reach,
      wrap: refused ? 0 : smoothstep(0.8, 1.25, t) * (1 - smoothstep(0, 0.6, play.release)),
      visible: Math.max(view.presence, smoothstep(0, 0.4, t) * (1 - smoothstep(2.6, 2.9, t))) * (1 - leaving),
      time: shared.uTime.value,
    });
  }

  function drawCalm(view) {
    invader.group.visible = false;
    membrane.close(0);
    position.set(0, 0, 0);
    cells.update({
      stagePosition: stage, invaderPosition: position, sense: 0, reach: 0, wrap: 0,
      visible: view.presence, time: shared.uTime.value,
    });
  }

  return {
    group,
    get active() {
      return running !== null;
    },
    get fade() {
      return fade;
    },
    start(outcome) {
      if (!(outcome in OUTCOMES)) return Promise.reject(new RangeError(`Unknown outcome: ${outcome}`));
      return new Promise((resolve) => {
        const attack = { outcome, resolve, elapsed: 0, rate: 1 };
        if (!running) return begin(attack);
        running.rate = HURRY;
        waiting?.resolve(); // it was never shown, but nobody may wait for it for ever
        waiting = attack;
      });
    },
    // presence: how visible the resting cells are, 0 to 1
    update(dt, view) {
      centreAt(view.s + STAGE_AHEAD, stage);
      stage.x += 0.12 * radiusAt(view.s + STAGE_AHEAD);
      stage.y += 0.2 * radiusAt(view.s + STAGE_AHEAD); // the verdict lands below it
      if (running) {
        running.elapsed += dt * running.rate;
        const t = moment(running.elapsed);
        if (t >= LENGTH) finish();
        else return drawAttack(t, view);
      }
      drawCalm(view);
    },
    finishNow() {
      waiting?.resolve();
      waiting = null;
      if (running) finish();
    },
    dispose() {
      this.finishNow();
      for (const part of [cells, invader, membrane]) part.dispose();
    },
  };
}
