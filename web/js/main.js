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

/* The text and the data come first. Some browsers stand still while they prepare the scene. */
let showPage;
const pageShown = new Promise((resolve) => (showPage = resolve));

async function loadScene() {
  try {
    const [{ createScene }] = await Promise.all([import("../scene/scene.js"), pageShown]);
    return await createScene(byId("scene"), { reducedMotion }) ?? NO_SCENE;
  } catch {
    return NO_SCENE;
  }
}

/** The page never waits for the scene. Until it is ready, the last value of each setting is kept for it. */
function sceneWhenReady() {
  const kept = {};
  let scene = null;
  const stage = { attack: (outcome) => scene ? scene.attack(outcome) : Promise.resolve() };
  for (const name of ["setProgress", "setRejected", "setCohorts", "setFrost"]) {
    stage[name] = (value) => {
      kept[name] = value;
      scene?.[name](value);
    };
  }
  loadScene().then((loaded) => {
    scene = loaded;
    for (const [name, value] of Object.entries(kept)) scene[name](value);
    root.classList.toggle("no-scene", scene === NO_SCENE);
    root.classList.remove("waiting");
  });
  return stage;
}

// --- Scroll -----------------------------------------------------------------------------------

const ARRIVAL = 0.6; // part of a screen over which a beat comes in
const DEPARTURE = 0.3; // and over which it goes out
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
    glide(beat === beats[0] ? 0 : sticks ? top + (height - innerHeight) * REST : top);
  }

  // Whoever stops scrolling between two beats is carried on to the next one, so the page never rests on half a text.
  let gliding = 0; // the direction of a running glide, or 0
  let request = 0;
  let idle = 0;
  let touching = false;
  let before = scrollY;
  let direction = 1;

  function stopGliding() {
    cancelAnimationFrame(request);
    gliding = 0;
  }

  function glide(goal) {
    stopGliding();
    clearTimeout(idle);
    const start = scrollY;
    const distance = Math.min(goal, root.scrollHeight - innerHeight) - start;
    if (reducedMotion || Math.abs(distance) < 2) return scrollTo({ top: goal, behavior: "instant" });
    const duration = Math.min(1900, 500 + 420 * Math.sqrt(Math.abs(distance) / innerHeight));
    const begin = performance.now();
    gliding = Math.sign(distance);
    const move = (now) => {
      const t = clamp((now - begin) / duration);
      scrollTo({ top: start + distance * (1 - (1 - t) ** 3), behavior: "instant" });
      if (t < 1) request = requestAnimationFrame(move);
      else gliding = 0;
    };
    request = requestAnimationFrame(move);
  }

  /** The part of a beat where its text is fully there. */
  function restOf({ top, height }, i) {
    const first = i === 0 ? 0 : top;
    const last = i === spans.length - 1 ? Infinity : top + height - innerHeight * (1 + DEPARTURE);
    return [first, last];
  }

  function settle() {
    if (gliding || touching || !sticks || reducedMotion || document.querySelector("dialog[open]")) return;
    const rests = spans.map(restOf);
    if (rests.some(([first, last]) => scrollY >= first - 2 && scrollY <= last + 2)) return;
    const next = rests.findIndex(([first]) => first > scrollY);
    if (next < 1) return;
    if (direction > 0) glide(rests[next][0] + 0.12 * innerHeight);
    else glide(rests[next - 1][1] - 0.12 * innerHeight);
  }

  function watchForRest() {
    if (scrollY !== before) direction = Math.sign(scrollY - before);
    before = scrollY;
    clearTimeout(idle);
    if (!gliding) idle = setTimeout(settle, 110);
  }

  // The visitor always wins over a glide. Only the tail of the same push is swallowed, or it would run past the goal.
  addEventListener("wheel", (event) => {
    if (!gliding || event.ctrlKey) return;
    if (Math.sign(event.deltaY) === gliding) event.preventDefault();
    else stopGliding();
  }, { passive: false });
  addEventListener("pointerdown", stopGliding, { passive: true });
  addEventListener("keydown", stopGliding);
  addEventListener("touchstart", () => {
    touching = true;
    stopGliding();
  }, { passive: true });
  for (const type of ["touchend", "touchcancel"]) {
    addEventListener(type, () => {
      touching = false;
      watchForRest();
    }, { passive: true });
  }

  addEventListener("scroll", () => {
    if (!queued) requestAnimationFrame(follow);
    queued = true;
    watchForRest();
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
    const known = report.waterfall.map(({ status, count }) => (status === "answered" ? count : null));
    const cohorts = known.map((count) => ({ share: count === null ? null : count / patientsKept(report) }));
    startQuestion({
      client, options, cohorts, officialAnswer: report.answer, counts: [patientsKept(report), ...known],
      setCohorts: (steps) => scene.setCohorts(steps),
      animated: () => !reducedMotion && !root.classList.contains("no-scene"),
      onRefused: freeze, onAsked: () => goTo(byId("answer")),
    });
    startDefence({ client, attacks, onOutcome: (outcome) => scene.attack(outcome) });
    scene.setRejected(shareTakenOut(report));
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

const scene = sceneWhenReady();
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

byId("demo-label").textContent = client.mode === "static" ? "Recorded demo" : "Live application";
byId("notice-retry").addEventListener("click", () => load(scene, freeze, goTo));
byId("freeze").addEventListener("click", () => askAboutTooFew(freeze));
const goTo = followScroll(scene);
if (!reducedMotion) followPointer();
startSheets();
startMotionButton();
await load(scene, freeze, goTo);
requestAnimationFrame(() => setTimeout(showPage)); // after the next paint
