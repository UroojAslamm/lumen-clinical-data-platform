/* The way from the question to its answer: the pearls gather, and each filter takes some of them away. */

import { byId } from "./dom.js";
import { formatNumber } from "./words.js";

const GATHER_MS = 1100;
const STEP_MS = 1050;
const DENSE = 2.2; // more pearls than in the still picture, so that a thin ring can still be seen
const SHRINK = 0.45; // for a question without known steps: the same for every one, so it tells nothing

const panel = byId("filtering");
const number = byId("filter-count");
const name = byId("filter-name");

let running = null;

/** One ring holds the pearls that are left. The outer rings stay as empty threads. */
function ringsAt(shares, at) {
  return shares.map((share, k) => ({ share: k === at ? share : 0, dense: DENSE }));
}

/**
 * Show the filters one by one. `filters` are their names, `counts` the known number after each step or null.
 * Resolves with true at the end or after a click or a key, and with false when something else took over.
 */
export function playFilters({ filters, counts, setCohorts }) {
  cancelFilters();
  const names = ["All patients", ...filters];
  const shares = names.map((_, k) => (counts ? counts[k] / counts[0] : SHRINK ** k));
  const answerBeat = byId("answer-beat");
  const steps = [...byId("narrowing").children];

  return new Promise((resolve) => {
    let timer = 0;
    const skip = () => finish(true);

    function finish(completed) {
      clearTimeout(timer);
      removeEventListener("pointerdown", skip);
      removeEventListener("keydown", skip);
      running = null;
      panel.hidden = true;
      delete answerBeat.dataset.filtering;
      steps.forEach((step) => step.classList.remove("reached"));
      resolve(completed);
    }

    function show(k) {
      if (k === names.length) return finish(true);
      setCohorts(ringsAt(shares, k));
      name.textContent = names[k];
      number.textContent = counts ? formatNumber(counts[k]) : "";
      // Each step fades in where the one before it stood.
      for (const animation of [number, name].flatMap((node) => node.getAnimations())) {
        animation.cancel();
        animation.play();
      }
      steps[k]?.classList.add("reached");
      timer = setTimeout(show, k === 0 ? GATHER_MS : STEP_MS, k + 1);
    }

    running = finish;
    number.textContent = "";
    answerBeat.dataset.filtering = "";
    panel.hidden = false;
    show(0);
    // The click that asked the question must not skip its own answer.
    timer && setTimeout(() => {
      if (running !== finish) return;
      addEventListener("pointerdown", skip);
      addEventListener("keydown", skip);
    }, 250);
  });
}

export function cancelFilters() {
  running?.(false);
}

/** Ice that grows from the rim of the disc towards its middle, drawn once. */
export function drawIce() {
  const shape = byId("ice").querySelector("path");
  const lines = [];
  const point = (angle, radius) => `${(50 + Math.cos(angle) * radius).toFixed(1)} ${(50 + Math.sin(angle) * radius).toFixed(1)}`;
  const branches = 24;
  for (let i = 0; i < branches; i++) {
    const angle = (i / branches) * Math.PI * 2;
    const inner = [24, 34, 29, 36][i % 4];
    lines.push(`M${point(angle, 48)}L${point(angle, inner)}`);
    for (let radius = 45; radius > inner + 2; radius -= 3) {
      const reach = (radius - inner) * 0.0075 + 0.02;
      for (const side of [-1, 1]) {
        lines.push(`M${point(angle, radius)}L${point(angle + side * reach, radius - 2.6)}`);
      }
    }
  }
  shape.setAttribute("d", lines.join(""));
}
