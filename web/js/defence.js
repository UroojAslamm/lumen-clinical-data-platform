/* The rack of bad inputs. Each vial calls the real validation code and shows what it says. */

import { byId, element } from "./dom.js";
import { attackReason, ruleName } from "./words.js";

/* Six attacks tell the story. The others are one press away. */
const FEATURED = [
  "impossible_value", "exact_duplicate", "unknown_patient", "sql_in_data", "unknown_field", "differencing",
];
const DRAG_START = 6; // pixels; a shorter movement is a click
const HANDLED = ["blocked", "removed", "repaired", "flagged", "refused"];
const HEADLINES = { accepted: "It got through", "not run": "Not run" };

const mouth = byId("mouth");
const verdict = byId("verdict");
let busy = false;

/** `onOutcome` is called with an outcome that the scene can show. */
export function startDefence({ client, attacks, onOutcome }) {
  byId("rack").replaceChildren(...attacks.map((attack) => {
    const vial = element("button", { type: "button", class: "vial" },
      element("span", { class: "tube", "aria-hidden": "true" }),
      element("span", { class: "name" }, attack.title));
    const release = () => runAttack(client, attack, vial, onOutcome);
    vial.addEventListener("click", release);
    makeDraggable(vial, release);
    const item = element("li", {}, vial);
    if (FEATURED.includes(attack.name)) item.dataset.featured = "";
    return item;
  }));
  const more = byId("more-attacks");
  more.onclick = () => {
    const all = byId("rack").classList.toggle("all");
    more.setAttribute("aria-expanded", String(all));
    more.textContent = all ? "Show fewer" : "Show all attacks";
  };
}

async function runAttack(client, attack, vial, onOutcome) {
  if (busy) return;
  busy = true;
  verdict.dataset.state = "asking";
  verdict.replaceChildren(
    element("p", { class: "asking" }, "Checking"),
    element("p", {}, attack.description));
  try {
    const result = await client.runAttack(attack.name);
    vial.dataset.outcome = verdict.dataset.state = result.outcome;
    showVerdict(result);
    if (HANDLED.includes(result.outcome)) onOutcome(result.outcome);
  } catch (error) {
    verdict.dataset.state = "failed";
    verdict.replaceChildren(element("p", {}, error.message));
  } finally {
    busy = false;
  }
}

function showVerdict(result) {
  const { input, outcome, rule } = result;
  verdict.replaceChildren(
    element("p", { class: "input" }, input),
    element("p", { class: "outcome" }, HEADLINES[outcome] ?? outcome),
    element("p", { class: "rule" }, rule && ruleName(rule)),
    element("p", {}, attackReason(result)));
}

/* For mouse and pen. A finger scrolls the page instead, and a tap is a click. */
function makeDraggable(vial, release) {
  let start = null;
  let dragged = false;

  vial.addEventListener("pointerdown", (event) => {
    dragged = false;
    if (event.pointerType === "touch" || event.button !== 0) return;
    start = { x: event.clientX, y: event.clientY };
    vial.setPointerCapture(event.pointerId);
  });
  vial.addEventListener("pointermove", (event) => {
    if (!start) return;
    const x = event.clientX - start.x;
    const y = event.clientY - start.y;
    dragged ||= Math.hypot(x, y) > DRAG_START;
    if (!dragged) return;
    vial.classList.add("dragged");
    vial.style.translate = `${x}px ${y}px`;
    mouth.classList.toggle("ready", isOverMouth(event));
  });
  const stop = (event) => {
    if (dragged && event.type === "pointerup" && isOverMouth(event)) release();
    start = null;
    vial.classList.remove("dragged");
    vial.style.translate = "";
    mouth.classList.remove("ready");
  };
  vial.addEventListener("pointerup", stop);
  vial.addEventListener("pointercancel", stop);
  // The browser sends a click after a drag as well. It must not release the vial a second time.
  vial.addEventListener("click", (event) => dragged && event.detail > 0 && event.stopImmediatePropagation(), { capture: true });
}

function isOverMouth({ clientX, clientY }) {
  const { left, right, top, bottom } = mouth.getBoundingClientRect();
  return clientX > left && clientX < right && clientY > top && clientY < bottom;
}
