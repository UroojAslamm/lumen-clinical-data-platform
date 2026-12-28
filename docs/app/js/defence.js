/* The rack of bad inputs. Each vial calls the real validation code and shows what it says.
The scoreboard counts results, so it can only say what really happened. */

import { byId, element } from "./dom.js";
import { attackReason, formatNumber, ruleName } from "./words.js";

/* Six attacks tell the story. The others are one press away. */
const FEATURED = [
  "impossible_value", "exact_duplicate", "unknown_patient", "sql_in_data", "unknown_field", "differencing",
];
const DRAG_START = 6; // pixels; a shorter movement is a click
const HANDLED = ["blocked", "removed", "repaired", "flagged", "refused"];
const HEADLINES = { accepted: "It got through", "not run": "Not run" };
const AT_ONCE = 3; // requests on their way at the same time in a barrage
const VOLLEY = 330; // milliseconds between two results of a barrage
const SCENE_EVERY = 4; // the scene needs time for an attack, so it shows only some of a barrage
const RECORDED_DARE = "Real attacks on the real checks. This demo replays the recorded results.";

const mouth = byId("mouth");
const verdict = byId("verdict");
const score = byId("score");
const launch = byId("barrage");
const results = new Map(); // the latest outcome of every attack that was tried
let busy = false;

const moves = () => document.documentElement.dataset.motion !== "calm";
const pause = (time) => new Promise((resolve) => setTimeout(resolve, time));
const handled = (outcome) => HANDLED.includes(outcome);

/** `onOutcome` is called with an outcome that the scene can show. */
export function startDefence({ client, attacks, onOutcome }) {
  const vials = new Map();
  if (client.mode === "static") byId("dare").textContent = RECORDED_DARE;
  byId("rack").replaceChildren(...attacks.map((attack) => {
    const vial = element("button", { type: "button", class: "vial" },
      element("span", { class: "tube", "aria-hidden": "true" }),
      element("span", { class: "name" }, attack.title, element("span", { class: "tag" })));
    vials.set(attack, vial);
    const release = () => runAttack(client, attack, vial, attacks.length, onOutcome);
    vial.addEventListener("click", release);
    makeDraggable(vial, release);
    const item = element("li", {}, vial);
    if (FEATURED.includes(attack.name)) item.dataset.featured = "";
    return item;
  }));
  const more = byId("more-attacks");
  const showAll = (all) => {
    byId("rack").classList.toggle("all", all);
    more.setAttribute("aria-expanded", String(all));
    more.textContent = all ? "Show fewer" : "Show all attacks";
  };
  more.onclick = () => showAll(!byId("rack").classList.contains("all"));
  launch.onclick = () => {
    if (busy) return;
    if (matchMedia("(min-width: 52.01rem)").matches) showAll(true); // a phone has no room for the whole rack
    runBarrage(client, vials, onOutcome);
  };
}

function setBusy(value) {
  busy = value;
  launch.setAttribute("aria-disabled", String(value));
}

/** The vial takes the colour of its result and the scoreboard counts it. */
function record(attack, vial, outcome, total) {
  results.set(attack.name, outcome);
  vial.dataset.outcome = outcome;
  vial.querySelector(".tag").textContent = outcome;
  const caught = [...results.values()].filter(handled).length;
  score.hidden = false;
  score.replaceChildren(
    element("b", {}, formatNumber(caught)),
    element("span", {}, `of ${formatNumber(total)} caught`));
  if (moves()) score.firstChild.animate(
    [{ scale: 1.35 }, { scale: 1 }], { duration: 300, easing: "cubic-bezier(.2, .8, .2, 1)" });
}

/** A ring of light runs out from the verdict and the text gives way a little. */
function shock(strength) {
  if (!moves()) return;
  const wave = element("span", { class: "shock", "aria-hidden": "true" });
  verdict.after(wave);
  wave.addEventListener("animationend", () => wave.remove());
  const push = [0, -7, 5, -3, 0].map((x, i) => ({ translate: `${x * strength}px ${(i % 2) * 4 * strength}px` }));
  for (const part of [verdict, launch.closest(".text")]) part.animate(push, { duration: 320, easing: "ease-out" });
}

/** All attacks, one after the other. Requests overlap, but the results land in order and at a steady pace. */
async function runBarrage(client, vials, onOutcome) {
  setBusy(true);
  results.clear();
  score.hidden = true;
  for (const vial of vials.values()) {
    delete vial.dataset.outcome;
    vial.querySelector(".tag").textContent = "";
  }
  verdict.setAttribute("aria-live", "off"); // only the last sentence is read out
  verdict.dataset.state = "asking";
  verdict.dataset.barrage = "";
  verdict.replaceChildren(element("p", { class: "asking" }, "Here they come"));

  const list = [...vials];
  const answers = list.map(() => Promise.withResolvers());
  let next = 0;
  const work = async () => {
    while (next < list.length) {
      const i = next++;
      list[i][1].dataset.fired = "";
      await client.runAttack(list[i][0].name).then(answers[i].resolve, () => answers[i].resolve(null));
    }
  };
  for (let i = 0; i < AT_ONCE; i++) work();

  for (const [i, [attack, vial]] of list.entries()) {
    const [result] = await Promise.all([answers[i].promise, pause(VOLLEY)]);
    delete vial.dataset.fired;
    record(attack, vial, result?.outcome ?? "not run", list.length);
    if (!result) continue;
    verdict.dataset.state = result.outcome;
    showVerdict(result, attack.title);
    shock(0.5);
    if (handled(result.outcome) && (i % SCENE_EVERY === 0 || i === list.length - 1)) onOutcome(result.outcome);
  }
  await pause(900);
  verdict.setAttribute("aria-live", "polite");
  delete verdict.dataset.barrage;
  showFinish();
  shock(1.4);
  setBusy(false);
}

const SVG = "http://www.w3.org/2000/svg";

/** One arc for each attack, in the colour of its result, around the number that was caught. */
function resultRing(outcomes, caught) {
  const ring = document.createElementNS(SVG, "svg");
  ring.setAttribute("viewBox", "0 0 200 200");
  ring.setAttribute("class", "ring");
  ring.setAttribute("aria-hidden", "true");
  ring.append(...outcomes.map((outcome, i) => {
    const arc = document.createElementNS(SVG, "circle");
    const place = { cx: 100, cy: 100, r: 90, pathLength: outcomes.length, "stroke-dashoffset": -i };
    for (const [name, value] of Object.entries(place)) arc.setAttribute(name, value);
    arc.setAttribute("stroke-dasharray", `0.78 ${outcomes.length - 0.78}`);
    arc.dataset.outcome = outcome;
    arc.style.animationDelay = `${i * 45}ms`;
    return arc;
  }));
  return element("div", { class: "orb", "aria-hidden": "true" }, ring, element("b", {}, formatNumber(caught)), element("span", {}, "caught"));
}

function showFinish() {
  const outcomes = [...results.values()];
  const count = (test) => outcomes.filter(test).length;
  const through = count((outcome) => !handled(outcome) && outcome !== "not run");
  const missed = count((outcome) => outcome === "not run");
  let headline = "None got through.";
  if (through) headline = `${formatNumber(through)} got through.`;
  else if (missed) headline = `${formatNumber(missed)} did not run.`;
  const tally = HANDLED.map((outcome) => [outcome, count((other) => other === outcome)]).filter(([, rows]) => rows);
  verdict.dataset.state = through || missed ? "accepted" : "won";
  verdict.replaceChildren(
    resultRing(outcomes, count(handled)),
    element("p", { class: "finish" }, headline),
    element("p", { class: "why" }, `${formatNumber(outcomes.length)} attacks. ${formatNumber(count(handled))} caught. `),
    element("ul", { class: "tally" }, ...tally.map(([outcome, rows]) =>
      element("li", { "data-outcome": outcome }, element("b", {}, formatNumber(rows)), ` ${outcome} `))));
}

async function runAttack(client, attack, vial, total, onOutcome) {
  if (busy) return;
  setBusy(true);
  vial.dataset.fired = "";
  verdict.dataset.state = "asking";
  verdict.replaceChildren(
    element("p", { class: "asking" }, "Checking"),
    element("p", {}, attack.description));
  try {
    const result = await client.runAttack(attack.name);
    verdict.dataset.state = result.outcome;
    record(attack, vial, result.outcome, total);
    showVerdict(result, attack.title);
    shock(1);
    if (handled(result.outcome)) onOutcome(result.outcome);
  } catch (error) {
    verdict.dataset.state = "failed";
    verdict.replaceChildren(element("p", {}, error.message));
  } finally {
    delete vial.dataset.fired;
    setBusy(false);
  }
}

function showVerdict(result, title) {
  const { input, outcome, rule } = result;
  verdict.replaceChildren(
    byId("specimen").content.cloneNode(true),
    element("p", { class: "input" }, element("b", {}, "You sent "), input || title),
    element("p", { class: "outcome" }, HEADLINES[outcome] ?? outcome),
    element("p", { class: "why" }, element("b", {}, rule ? `${ruleName(rule)}. ` : ""), attackReason(result)));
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
