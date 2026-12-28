// Controls for dev.html. Options in the address: ?p=3.3&bare&reduced&fixed (fixed = no automatic quality).
import { createScene } from "./scene.js";

const options = new URLSearchParams(location.search);
const scene = await createScene(document.querySelector("#canvas"), {
  reducedMotion: options.has("reduced"),
  adaptive: !options.has("fixed"),
});
window.scene = scene;
document.body.classList.toggle("bare", options.has("bare"));

// Invented shares, only to test the rings.
const COHORTS = {
  "six steps": [1, 0.62, 0.41, 0.24, 0.12, 0.04],
  "two hidden": [1, 0.5, 0.3, null, null],
  "three steps": [1, 0.35, 0.08],
};
const form = document.querySelector("#controls");
const setters = { progress: scene.setProgress, rejected: scene.setRejected, frost: scene.setFrost };
form.addEventListener("input", ({ target }) => {
  setters[target.name](Number(target.value));
  target.nextElementSibling.value = target.value;
});

function addButton(parent, label, action) {
  const button = Object.assign(document.createElement("button"), { type: "button", textContent: label });
  button.addEventListener("click", action);
  document.querySelector(parent).append(button);
}
for (const [label, shares] of Object.entries(COHORTS)) {
  addButton("#cohorts", label, () => scene.setCohorts(shares.map((share) => ({ share }))));
}
for (const outcome of ["blocked", "removed", "repaired", "flagged", "refused"]) {
  addButton("#attacks", outcome, () => scene.attack(outcome));
}
document.querySelector("#dispose").addEventListener("click", scene.dispose);

scene.setCohorts(COHORTS["six steps"].map((share) => ({ share })));
scene.setProgress(Number(options.get("p") ?? 0));
