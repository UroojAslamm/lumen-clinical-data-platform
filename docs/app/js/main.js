/* Starts everything and connects scroll position, chapters and scene. */

import { fillChapters, patientsKept, shareTakenOut } from "./chapters.js";
import { client } from "./client.js";
import { startDefence } from "./defence.js";
import { byId } from "./dom.js";
import { createFrost } from "./frost.js";
import { startQuestion, TOO_FEW } from "./question.js";
import { refusalDetail, refusalReason } from "./words.js";

const root = document.documentElement;
const MOTION_KEY = "lumen-motion";

/* The system setting decides, until the visitor presses the button in the corner. */
const reducedMotion = (sessionStorage.getItem(MOTION_KEY)
  ?? (matchMedia("(prefers-reduced-motion: reduce)").matches ? "calm" : "full")) === "calm";
root.dataset.motion = reducedMotion ? "calm" : "full";

/* Stands in for the scene when the browser has no WebGL. The page then shows a still vessel. */
const NO_SCENE = {
  setProgress() {},
  setRejected() {},
  setCohorts() {},
  attack: () => Promise.resolve(),
  setFrost() {},
};

async function loadScene() {
  try {
    const { createScene } = await import("../scene/scene.js");
    return createScene(byId("scene"), { reducedMotion }) ?? NO_SCENE;
  } catch {
    return NO_SCENE;
  }
}

// --- Scroll -----------------------------------------------------------------------------------

const ARRIVAL = 0.6; // part of a screen over which a beat comes in
const DEPARTURE = 0.45; // and over which it goes out
const REST = 0.4; // where a link stops inside a beat: fully in, and not yet going out

const clamp = (value) => Math.min(1, Math.max(0, value));

function followScroll(scene) {
  const chapters = [...document.querySelectorAll("[data-chapter]")];
  const beats = [...document.querySelectorAll(".beat")];
  const links = [...document.querySelectorAll(".thread a")];
  let edges = [];
  let spans = [];
  let sticks = true;
  let queued = false;

  function measure() {
    const place = (node) => node.getBoundingClientRect().top + scrollY;
    edges = chapters.map(place);
    edges.push(root.scrollHeight);
    // In a very low window the panes scroll like a normal page, so they do not come and go.
    sticks = getComputedStyle(beats[0].firstElementChild).position === "sticky";
    spans = beats.map((beat) => ({ beat, top: place(beat), height: beat.offsetHeight }));
    follow();
  }

  function follow() {
    queued = false;
    // The reading line moves from the top of the first screen to the bottom of the last one,
    // so the progress covers the whole range from 0 to the number of chapters.
    const furthest = Math.max(1, root.scrollHeight - innerHeight);
    const line = scrollY + innerHeight * clamp(scrollY / furthest);
    const chapter = Math.max(0, edges.findLastIndex((edge, i) => i < chapters.length && edge <= line));
    const inside = (line - edges[chapter]) / (edges[chapter + 1] - edges[chapter]);
    scene.setProgress(chapter + clamp(inside));
    links.forEach((link, i) => link.setAttribute("aria-current", String(i === chapter)));
    if (!reducedMotion) spans.forEach(movePane);
  }

  /** Text comes from far away and passes the visitor, like everything else in the vessel. */
  function movePane({ beat, top, height }, i) {
    const before = top - scrollY;
    const left = before + height - innerHeight;
    const comesIn = i === 0 || !sticks ? 1 : clamp(1 - before / (innerHeight * ARRIVAL));
    const goesOut = i === spans.length - 1 || !sticks ? 0 : clamp(1 - left / (innerHeight * DEPARTURE));
    beat.style.setProperty("--in", comesIn.toFixed(3));
    beat.style.setProperty("--out", goesOut.toFixed(3));
    beat.firstElementChild.classList.toggle("gone", comesIn < 0.5 || goesOut > 0.5);
  }

  /** Scroll to the point where the beat with this element is at rest. */
  function goTo(element) {
    const beat = element.closest(".beat") ?? element.querySelector(".beat");
    const { top, height } = spans.find((span) => span.beat === beat);
    scrollTo({ top: beat === beats[0] ? 0 : sticks ? top + (height - innerHeight) * REST : top, behavior: reducedMotion ? "auto" : "smooth" });
  }

  addEventListener("scroll", () => {
    if (!queued) requestAnimationFrame(follow);
    queued = true;
  }, { passive: true });
  document.addEventListener("click", (event) => {
    const link = event.target.closest?.('a[href^="#"]');
    if (!link) return;
    event.preventDefault();
    const target = byId(link.hash.slice(1));
    goTo(target);
    if (target.tabIndex === -1) target.focus({ preventScroll: true });
  });
  // The keyboard can reach a control in a beat that has not come in yet.
  document.addEventListener("focusin", ({ target }) => {
    if (target.closest(".pane.gone")) goTo(target);
  });
  // Chapters change height when data arrives and when the window changes.
  new ResizeObserver(measure).observe(document.body);
  addEventListener("resize", measure);
  return goTo;
}

// --- Things that react to the pointer and to buttons ------------------------------------------

/** The text turns a little with the pointer. The style sheet reads --px and --py, from -1 to 1. */
function followPointer() {
  let x = 0;
  let y = 0;
  let goalX = 0;
  let goalY = 0;
  let running = false;
  function step() {
    x += (goalX - x) * 0.1;
    y += (goalY - y) * 0.1;
    running = Math.abs(goalX - x) + Math.abs(goalY - y) > 0.002;
    root.style.setProperty("--px", x.toFixed(3));
    root.style.setProperty("--py", y.toFixed(3));
    if (running) requestAnimationFrame(step);
  }
  addEventListener("pointermove", (event) => {
    if (event.pointerType === "touch") return;
    goalX = (event.clientX / innerWidth) * 2 - 1;
    goalY = (event.clientY / innerHeight) * 2 - 1;
    if (!running) requestAnimationFrame(step);
    running = true;
  }, { passive: true });
}

function startSheets() {
  for (const button of document.querySelectorAll("[data-opens]")) {
    button.addEventListener("click", () => byId(button.dataset.opens).showModal());
  }
  for (const sheet of document.querySelectorAll(".sheet")) {
    sheet.addEventListener("click", (event) => {
      if (event.target === sheet || event.target.closest(".close")) sheet.close();
    });
  }
}

function startMotionButton() {
  const button = byId("motion");
  button.textContent = reducedMotion ? "Turn motion on" : "Motion on";
  button.setAttribute("aria-pressed", String(!reducedMotion));
  button.addEventListener("click", () => {
    sessionStorage.setItem(MOTION_KEY, reducedMotion ? "full" : "calm");
    location.reload(); // the browser keeps the scroll position
  });
}

// --- Data -------------------------------------------------------------------------------------

async function load(scene, freeze, goTo) {
  root.dataset.report = "loading";
  byId("notice").hidden = true;
  try {
    const [report, options, attacks] = await Promise.all(
      [client.report(), client.options(), client.attacks()]);
    fillChapters(report, options);
    startQuestion({ client, options, officialAnswer: report.answer, onRefused: freeze, onAnswered: () => goTo(byId("answer")) });
    startDefence({ client, attacks, onOutcome: (outcome) => scene.attack(outcome) });
    scene.setRejected(shareTakenOut(report));
    scene.setCohorts(report.waterfall.map(({ status, count }) => (
      { share: status === "answered" ? count / patientsKept(report) : null })));
    root.dataset.report = "ready";
  } catch (error) {
    root.dataset.report = "failed";
    byId("notice-text").textContent = error.message;
    byId("notice").hidden = false;
  }
}

async function askAboutTooFew(freeze) {
  const problem = byId("freeze-problem");
  problem.textContent = "";
  try {
    const result = await client.count(TOO_FEW);
    if (result.status === "refused") freeze(result);
    else problem.textContent = "The guard did not refuse this question, so nothing freezes.";
  } catch (error) {
    problem.textContent = error.message;
  }
}

// --- Start ------------------------------------------------------------------------------------

const scene = await loadScene();
root.classList.toggle("no-scene", scene === NO_SCENE);
const frost = createFrost(byId("frost-screen"), {
  reducedMotion,
  onAmount: (amount) => scene.setFrost(amount),
});
const freeze = ({ rule, message }) => {
  markVisible();
  frost.freeze({ reason: refusalReason(message), explanation: refusalDetail(rule) });
};

/** Only what is on the screen gets the blur behind the ice. A whole chapter would be too slow. */
function markVisible() {
  for (const block of document.querySelectorAll(".pane")) {
    const { top, bottom } = block.getBoundingClientRect();
    block.classList.toggle("visible", bottom > 0 && top < innerHeight);
  }
}

byId("demo-label").hidden = client.mode !== "static";
byId("notice-retry").addEventListener("click", () => load(scene, freeze, goTo));
byId("freeze").addEventListener("click", () => askAboutTooFew(freeze));
const goTo = followScroll(scene);
if (!reducedMotion) followPointer();
startSheets();
startMotionButton();
await load(scene, freeze, goTo);
