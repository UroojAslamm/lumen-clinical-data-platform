/* Starts everything and connects scroll position, chapters and scene. */

import { fillChapters, patientsKept, shareTakenOut } from "./chapters.js";
import { client } from "./client.js";
import { startDefence } from "./defence.js";
import { byId } from "./dom.js";
import { createFrost } from "./frost.js";
import { startQuestion, TOO_FEW } from "./question.js";
import { refusalDetail, refusalReason } from "./words.js";

const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
const root = document.documentElement;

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

function followScroll(scene) {
  const chapters = [...document.querySelectorAll("[data-chapter]")];
  const links = [...document.querySelectorAll(".thread a")];
  let edges = [];
  let queued = false;

  function measure() {
    edges = chapters.map((chapter) => chapter.getBoundingClientRect().top + scrollY);
    edges.push(root.scrollHeight);
    follow();
  }

  function follow() {
    queued = false;
    // The reading line moves from the top of the first screen to the bottom of the last one,
    // so the progress covers the whole range from 0 to the number of chapters.
    const furthest = Math.max(1, root.scrollHeight - innerHeight);
    const line = scrollY + innerHeight * Math.min(1, Math.max(0, scrollY / furthest));
    const chapter = Math.max(0, edges.findLastIndex((edge, i) => i < chapters.length && edge <= line));
    const inside = (line - edges[chapter]) / (edges[chapter + 1] - edges[chapter]);
    const progress = chapter + Math.min(1, Math.max(0, inside));
    scene.setProgress(progress);
    root.style.setProperty("--progress", progress / chapters.length);
    links.forEach((link, i) => link.setAttribute("aria-current", String(i === chapter)));
  }

  addEventListener("scroll", () => {
    if (!queued) requestAnimationFrame(follow);
    queued = true;
  }, { passive: true });
  // Chapters change height when data arrives, when a list is unfolded and when the window changes.
  new ResizeObserver(measure).observe(document.body);
}

// --- Data -------------------------------------------------------------------------------------

async function load(scene, freeze) {
  root.dataset.report = "loading";
  byId("notice").hidden = true;
  try {
    const [report, options, attacks] = await Promise.all(
      [client.report(), client.options(), client.attacks()]);
    fillChapters(report, options);
    startQuestion({ client, options, officialAnswer: report.answer, onRefused: freeze });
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
  for (const block of document.querySelectorAll("[data-chapter] > *")) {
    const { top, bottom } = block.getBoundingClientRect();
    block.classList.toggle("visible", bottom > 0 && top < innerHeight);
  }
}

byId("demo-label").hidden = client.mode !== "static";
byId("notice-retry").addEventListener("click", () => load(scene, freeze));
byId("freeze").addEventListener("click", () => askAboutTooFew(freeze));
followScroll(scene);
await load(scene, freeze);
