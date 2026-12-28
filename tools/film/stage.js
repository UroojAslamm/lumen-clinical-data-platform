/* The film, as a function of time. record.py loads this into the real web app and asks for one frame after another.

Every moment comes from cues.json, in beats, so the picture and the score (score.py) always agree.
Every number comes from the report of the run, and every verdict from the real attack API.
In the page: window.CUES, window.RUN_LOG. The patched scene reads window.__cam and gives window.__shared, __scene. */

const C = window.CUES;
const SECOND = C.bpm / 60; // beats in one second
const TAU = Math.PI * 2;
const root = document.documentElement;
const $ = (selector) => document.querySelector(selector);
const number = (value) => Math.round(value).toLocaleString("en-US");

// --- Curves ---------------------------------------------------------------------------------------

const clamp = (x) => Math.min(1, Math.max(0, x));
const mix = (a, b, t) => a + (b - a) * t;
const part = (b, from, to) => clamp((b - from) / (to - from));
const smooth = (t) => t * t * (3 - 2 * t);
const out = (t) => (t >= 1 ? 1 : 1 - 2 ** (-10 * t));
const into = (t) => t * t * t;
const back = (t) => 1 + 2.4 * (t - 1) ** 3 + 1.4 * (t - 1) ** 2;
const random = (n) => { const x = Math.sin(n * 127.1 + 11.7) * 43758.5453; return x - Math.floor(x); };

/** Keyframes [beat, value, curve to this value]. */
const track = (keys) => (b) => {
  const next = keys.findIndex(([at]) => at > b);
  if (next === 0) return keys[0][1];
  if (next < 0) return keys.at(-1)[1];
  const [from, a] = keys[next - 1];
  const [to, z, curve = smooth] = keys[next];
  return mix(a, z, curve((b - from) / (to - from)));
};

// --- Camera ---------------------------------------------------------------------------------------

const PROGRESS = track([
  [0, 0], [C.drop - 6, 0.05], [C.drop, 0.12, into], [C.drop + 3, 0.4, out], [C.files, 0.55],
  [C.clean, 1.06], [C.removed, 1.5], [C.balance, 1.62], [C.hide - 1, 1.72, into], [C.hide + 3, 2.08, out],
  [C.vanish, 2.45], [C.ask, 2.98, into], [C.ask + 4, 3.12, out], [C.narrow, 3.2], [C.reveal, 3.3], [C.attack, 3.7, into],
  [C.attack + 4, 4.08, out], [C.barrage, 4.3], [C.twice - 2, 4.52], [C.twice + 4, 5.2, smooth],
  [C.proof, 5.62], [C.finale, 5.78], [C.logo - 0.01, 5.95, into], [C.logo, 0.75], [C.logo + 3, 0.5, out], [C.end, 0.32],
]);
const ROLL = track([
  [0, 0], [C.drop - 4, -0.05], [C.drop, -0.35, into], [C.drop + 4, 0.06, out], [C.files, 0],
  [C.files + 1, 0.1], [C.stream4, TAU - 0.16], [C.clean + 1, TAU], [C.removed, TAU + 0.12], [C.hide - 1, TAU - 0.12],
  [C.hide + 3, TAU + 0.5, out], [C.vanish, TAU], [C.ask + 3, TAU - 0.5, out], [C.narrow, TAU], [C.hush, TAU + 0.42],
  [C.reveal - 0.05, TAU + 0.5], [C.reveal + 7, TAU - 0.25, out], [C.attack, TAU, into], [C.attack + 4, TAU * 2 - 0.1, out],
  [C.vial, TAU * 2], [C.barrage, TAU * 2 - 0.08], [C.score, TAU * 2 + 0.16], [C.twice, TAU * 2], [C.finale, TAU * 2 + 0.1], [C.logo, TAU * 2 + 0.5], [C.logo + 4, TAU * 2 - 0.04, out], [C.end, TAU * 2 - 0.16],
]);
const LENS = track([ // added to the field of view, in degrees
  [0, -16], [C.drop - 4, -20], [C.drop, 34, into], [C.drop + 3, 0, out], [C.files, 6], [C.stream4, 16], [C.clean + 2, -6],
  [C.balance, -10], [C.hide - 1, 26, into], [C.hide + 3, 2, out], [C.vanish, -4], [C.ask, 22, into], [C.ask + 4, 0, out],
  [C.narrow, 0], [C.hush, -14], [C.reveal - 0.05, -24, into], [C.reveal + 1.5, 8, out], [C.trust, 0], [C.attack, 34, into], [C.attack + 4, 0, out],
  [C.barrage, 4], [C.score, -6], [C.twice, 0], [C.freeze, -8], [C.finale, 0], [C.logo, 36, into], [C.logo + 3, 0, out], [C.end, 12],
]);
const ORBIT = track([ // around the place where the attacks happen
  [C.vial, 0], [C.barrage, 0.12], [C.barrage + 2.5, -0.28], [C.barrage + 5, 0.4], [C.score, -0.3], [C.twice, 0],
]);
const DOLLY = track([ // towards what the camera sees
  [C.ask, 0], [C.narrow, 0], [C.step2, 0.8], [C.step3, 1.7], [C.step4, 2.7], [C.hush, 3.4], [C.reveal - 0.05, 4.4, into], [C.reveal + 2, 1.2, out],
  [C.trust + 7, 2, smooth], [C.attack, 0, into],
]);
const SHIFT = track([ // where the vanishing point is; positive is to the right
  [0, 0], [C.files, 0.1], [C.clean, 0.32], [C.hide - 1, 0.3], [C.hide + 3, 0.34], [C.vanish + 2, 0.1], [C.ask, 0], [C.attack + 4, 0.05],
  [C.vial, 0.36], [C.barrage, 0.34], [C.barrage + 1, 0], [C.end, 0],
]);
const WHITE = track([
  [0, 1], [C.heart, 1], [C.records + 2, 0.72], [C.secrets, 0.62], [C.drop - 1, 0.94], [C.drop - 0.01, 0.98], [C.drop + 0.6, 0, out],
  [C.hush, 0], [C.hush + 1.5, 0.35], [C.reveal - 0.1, 0.55], [C.reveal + 1.2, 0, out],
  [C.twice, 0], [C.circle1, 0.42], [C.remembers, 0.3], [C.freeze, 0], [C.proof, 0], [C.proof + 2, 0.4], [C.finale, 0.1], [C.logo - 0.1, 0.9, into], [C.logo + 1, 0, out],
  [C.end - 3, 0], [C.end - 0.6, 1],
]);
const BARS = track([
  [0, 1], [C.drop, 1], [C.drop + 1.5, 0, out], [C.files, 0], [C.files + 2, 1], [C.ask, 1], [C.ask + 2, 0], [C.hush, 0], [C.reveal, 1],
  [C.attack, 1], [C.vial, 0], [C.barrage, 0], [C.barrage + 1, 1], [C.freeze - 1, 1], [C.freeze + 1, 0], [C.finale, 0], [C.finale + 3, 1], [C.end, 1],
]);

/* Colour grading: how strong the coloured edges are, and their tint. Teal, warm under attack, blue in the ice. */
const GRADE = track([
  [0, 0], [C.drop, 0], [C.drop + 2, 0.4], [C.ask, 0.35], [C.hush, 0.7], [C.reveal, 0.8], [C.reveal + 2, 0.35, out], [C.attack, 0.4],
  [C.attack + 4, 0.85], [C.score, 0.95], [C.through, 0.8], [C.twice, 0.8], [C.proof, 0.85], [C.finale, 0.6], [C.logo, 0.35], [C.end, 0.3],
]);
const WARM = track([[0, 0], [C.vial, 0], [C.vial + 3, 0.75, out], [C.barrage, 0.6], [C.barrage + 1, 1], [C.score, 1], [C.through + 0.5, 0, out],
  [C.subtract, 0], [C.person, 0.9, into], [C.remembers, 0.3], [C.remembers + 1, 0], [C.end, 0]]);
const tint = (b) => [[88, 170, 160], [236, 132, 108]].reduce((a, z) => a.map((x, i) => Math.round(mix(x, z[i], WARM(b))))).join(" ");

/** Blows that shake the camera and flash: [beat, strength]. */
const HITS = [
  [C.records, 0.25], [C.question, 0.3], [C.answer, 0.3], [C.drop, 1.5], [C.title, 0.7],
  [C.stream1, 0.4], [C.stream2, 0.4], [C.stream3, 0.4], [C.stream4, 0.5],
  [C.removed, 0.7], [C.repaired, 0.7], [C.flagged, 0.7], [C.balance, 0.6], [C.hide, 1], [C.vanish, 0.5],
  [C.click, 0.4], [C.narrow, 0.35], [C.step1 + 1.5, 0.45], [C.step2 + 1.5, 0.55], [C.step3 + 1.5, 0.65], [C.reveal, 1.8],
  [C.trust, 0.4], [C.trust2, 0.4], [C.trust3, 0.4], [C.same, 0.6], [C.attack, 1.1], [C.vial + 3, 0.6],
  [C.score, 0.8], [C.through, 1.4], [C.circle1, 0.25], [C.circle2, 0.25], [C.person, 0.8], [C.remembers, 0.7], [C.freeze, 1],
  [C.still, 0.5], [C.fact1, 0.5], [C.fact2, 0.5], [C.fact3, 0.5], [C.logo, 1.2],
];

function blow(b) {
  let sum = 0;
  for (const [at, strength] of HITS) if (b >= at && b < at + 6) sum += strength * Math.exp(-(b - at) * 1.9);
  return sum;
}

function cameraAt(b) {
  const jolt = blow(b);
  const t = b / SECOND;
  const wobble = (seed) => Math.sin(t * 31 + seed) * 0.6 + Math.sin(t * 47 + seed * 2.3) * 0.4;
  return {
    progress: PROGRESS(b),
    roll: ROLL(b) + jolt * 0.018 * wobble(1),
    yaw: 0.012 * Math.sin(t * 0.7) + jolt * 0.012 * wobble(2),
    pitch: 0.01 * Math.sin(t * 0.9 + 1) + jolt * 0.012 * wobble(3),
    fov: LENS(b) - jolt * 5,
    orbit: ORBIT(b),
    dolly: DOLLY(b),
    shift: SHIFT(b),
  };
}

// --- Type -----------------------------------------------------------------------------------------

/* The ways a title comes in. Each gives the state of one letter: t from 0 to 1, i its place, n the number of letters. */
const ENTRANCES = {
  slam: (t) => ({ z: mix(900, 0, out(t)), blur: mix(22, 0, out(t)), alpha: clamp(t * 6) }),
  rise: (t, i, n) => { const u = out(clamp(t * 1.7 - (i / n) * 0.7)); return { y: mix(90, 0, u), rx: mix(-95, 0, u), alpha: clamp(u * 1.5) }; },
  arrive: (t, i, n) => { const u = out(clamp(t * 1.8 - Math.abs(i / n - 0.5) * 1.2)); return { scale: mix(0.3, 1, u), blur: mix(10, 0, u), alpha: u, rz: mix((random(i) - 0.5) * 70, 0, u) }; },
  gather: (t, i) => { const u = out(clamp(t * 1.5 - random(i) * 0.5)); return { x: mix((random(i + 5) - 0.5) * 1500, 0, u), y: mix((random(i + 9) - 0.5) * 900, 0, u), z: mix(700, 0, u), blur: mix(14, 0, u), alpha: u, rz: mix((random(i + 3) - 0.5) * 240, 0, u) }; },
  spread: (t, i, n) => ({ x: mix((i - n / 2) * 34, 0, out(t)), blur: mix(12, 0, out(t)), alpha: smooth(clamp(t * 1.6)) }),
  pop: (t) => ({ scale: t <= 0 ? 0 : back(t), alpha: clamp(t * 5) }),
};
const EXITS = {
  fly: (t) => ({ z: mix(0, 1040, into(t)), blur: mix(0, 16, t), alpha: 1 - into(t) }),
  fade: (t) => ({ alpha: 1 - t, blur: 8 * t }),
  burst: (t, i) => ({ x: (random(i) - 0.5) * 1700 * into(t), y: (random(i + 4) - 0.5) * 1100 * into(t), z: 900 * into(t), rz: (random(i + 2) - 0.5) * 300 * into(t), alpha: 1 - t, blur: 10 * t }),
  sink: (t) => ({ shrink: 1 - 0.55 * into(t), alpha: 1 - t, blur: 6 * t }),
  cut: (t) => ({ alpha: t > 0 ? 0 : 1 }),
};

const shots = [];
/** Add a title. lines: [[class, text or function of the beat], ...]. x and y in percent of the screen from the middle. */
function title(from, to, lines, options = {}) {
  const node = Object.assign(document.createElement("div"), { className: "shot" });
  if (options.glow !== false && !options.card) node.append(Object.assign(document.createElement("div"), { className: "glow" }));
  const chars = [];
  const live = [];
  if (options.card) {
    chars.push(Object.assign(document.createElement("div"), { className: `card char ${lines[0][0]}`, innerHTML: lines[0][1] }));
    node.append(chars[0]);
    lines = [];
  }
  for (const [style, content] of lines) {
    const line = Object.assign(document.createElement("span"), { className: `line ${style}` });
    node.append(line);
    if (typeof content === "function") {
      line.classList.add("char");
      live.push([line, content]);
      chars.push(line);
      continue;
    }
    for (const letter of content) {
      const char = Object.assign(document.createElement("span"), { className: "char", textContent: letter });
      line.append(char);
      chars.push(char);
    }
  }
  $("#stage").append(node);
  shots.push({ from, to, node, chars, live, x: 0, y: 0, enter: "rise", exit: "fly", enterBeats: 2, exitBeats: 1, tilt: 0, grow: 0.012, ...options });
}

function drawShot(shot, b) {
  const { from, to, node, chars, live } = shot;
  const visible = b >= from && b < to;
  node.style.visibility = visible ? "visible" : "hidden";
  if (!visible) return;
  for (const [line, content] of live) line.innerHTML = content(b);
  const coming = clamp((b - from) / shot.enterBeats);
  const going = clamp((b - (to - shot.exitBeats)) / shot.exitBeats);
  const scale = 1 + (b - from) * shot.grow;
  const drift = Math.sin(b * 0.35 + from) * 2.2;
  node.style.transform = `translate(-50%, -50%) translate3d(${shot.x}vw, ${shot.y}vh, 0) rotateY(${shot.tilt + drift}deg) rotateX(${-drift * 0.5}deg) scale(${scale})`;
  node.style.setProperty("opacity", 1);
  let brightest = 0;
  chars.forEach((char, i) => {
    const a = ENTRANCES[shot.enter](coming, i, chars.length);
    const z = going > 0 ? EXITS[shot.exit](going, i, chars.length) : {};
    const sum = (key) => (a[key] ?? 0) + (z[key] ?? 0);
    const alpha = (a.alpha ?? 1) * (z.alpha ?? 1);
    brightest = Math.max(brightest, alpha);
    char.style.opacity = alpha;
    char.style.filter = sum("blur") > 0.3 ? `blur(${sum("blur").toFixed(1)}px)` : "none";
    char.style.transform = `translate3d(${sum("x").toFixed(1)}px, ${sum("y").toFixed(1)}px, ${sum("z").toFixed(1)}px) rotateX(${sum("rx").toFixed(1)}deg) rotateZ(${sum("rz").toFixed(1)}deg) scale(${(a.scale ?? 1) * (z.shrink ?? 1)})`;
  });
  const glow = node.querySelector(".glow");
  if (glow) glow.style.opacity = (shot.glowStrength ?? 1) * brightest;
}

/** A line crosses the old words out, then the new words take their place. t from 0 to 1. */
function swapped(before, after, t) {
  const strike = smooth(part(t, 0, 0.35));
  const gone = smooth(part(t, 0.45, 0.65));
  const here = out(part(t, 0.55, 1));
  return `<span class="swap"><span style="opacity:${1 - gone};filter:blur(${gone * 6}px)">${before}<i style="scale:${strike} 1"></i></span>`
    + `<span class="teal" style="opacity:${here};translate:0 ${(1 - here) * 40}px">${after}</span></span>`;
}

function writeTitles({ report, attacks }) {
  const total = report.files.reduce((sum, file) => sum + file.read, 0);
  const patients = report.files.find(({ file }) => file === "patients").read;
  const rows = (action) => report.rules.filter((rule) => rule.action === action).reduce((sum, rule) => sum + rule.rows, 0);
  const steps = [patients, ...report.waterfall.map(({ count }) => count)];
  const count = report.answer.count;

  // The hook.
  title(C.records, C.question, [["huge figure", (b) => number(total * out(part(b, C.records, C.records + 2.5)))], ["mid", "medical records"]], { enter: "spread", enterBeats: 0.8, exit: "sink", exitBeats: 0.6, glow: false });
  title(C.question, C.answer, [["huge", "One question."]], { enter: "slam", exit: "sink", exitBeats: 0.6, enterBeats: 1.2, glow: false });
  title(C.answer, C.secrets, [["huge", "One answer."]], { enter: "slam", exit: "sink", exitBeats: 0.6, enterBeats: 1.2, glow: false });
  title(C.secrets, C.drop, [["big", "And two numbers"]], { enter: "rise", exit: "burst", exitBeats: 1.2, y: -8, glow: false });
  title(C.never, C.drop, [["big teal", "we will never show you."]], { enter: "rise", exit: "burst", exitBeats: 1.2, y: 8, glow: false });

  title(C.title, C.files, [["giant", "LUMEN"]], { enter: "gather", exit: "fly", enterBeats: 2.6, exitBeats: 1.4, y: -7, grow: 0.01 });
  title(C.tagline, C.files, [["mid", "Ask thousands of records. Never see a person."]], { enter: "rise", exit: "fade", y: 27, grow: 0 });

  // Files.
  const names = { patients: "patients", conditions: "conditions", medications: "prescriptions", observations: "lab results" };
  const places = [[-24, -12], [22, 12], [-22, 14], [0, -4]];
  report.files.forEach(({ file, read }, i) => {
    const at = C[`stream${i + 1}`];
    title(at, at + 4.9, [["huge figure", number(read)], ["mid", names[file]]], { enter: "arrive", exit: "fly", enterBeats: 0.9, exitBeats: 0.8, x: places[i][0], y: places[i][1], tilt: -places[i][0] * 0.5 });
  });

  // Clean.
  title(C.clean, C.removed - 0.5, [["big", "Messy rows"], ["big", "get caught."]], { enter: "slam", exit: "fly", x: -20, enterBeats: 1.2 });
  [["removed", "removed", "danger"], ["repaired", "repaired", "teal"], ["flagged", "flagged", ""]].forEach(([cue, action, colour], i) => {
    title(C[cue], C.balance, [[`big figure ${colour}`, number(rows(action))], ["label", action]], { enter: "slam", exit: "sink", enterBeats: 0.9, exitBeats: 0.8, x: -27, y: -23 + i * 23, tilt: 14 });
  });
  title(C.balance, C.hide, [["big figure", `${number(total)} rows in.`], ["big teal", "Every one explained."]], { enter: "rise", exit: "fly", x: -12, tilt: 8 });

  // Hide.
  title(C.hide, C.swap1 - 0.4, [["huge", "Names"], ["huge", "disappear."]], { enter: "slam", exit: "burst", enterBeats: 1.2, x: -14 });
  [["swap1", "Name and address", "removed"], ["swap2", "Patient ID", "keyed pseudonym"], ["swap3", "Real dates", "shifted in time"]].forEach(([cue, before, after], i) => {
    title(C[cue] - 0.6, C.vanish + 1.6, [["big", (b) => swapped(before, after, part(b, C[cue] + 0.8, C[cue] + 2.6))]], { enter: "rise", exit: "burst", x: -20, y: -20 + i * 20, tilt: 10 });
  });
  title(C.vanish + 1.6, C.ask + 1.4, [["mid", "Only counts ever leave."]], { enter: "spread", exit: "fly" });

  // Ask. The number of people falls, step by step.
  const words = ["patients", "with type 2 diabetes", "on metformin", "18 or over at the start"];
  steps.slice(0, 4).forEach((value, i) => {
    const at = [C.narrow, C.step1 + 1.5, C.step2 + 1.5, C.step3 + 1.5][i];
    const end = [C.step1 + 1.5, C.step2 + 1.5, C.step3 + 1.5, C.hush][i];
    title(at, end, [["huge figure", (b) => number(mix(i ? steps[i - 1] : 0, value, out(part(b, at, at + 1.3))))], ["mid", words[i]]], { enter: "pop", exit: i === 3 ? "sink" : "cut", enterBeats: 0.8, exitBeats: i === 3 ? 1.2 : 0.01, glowStrength: 0.85 });
  });
  title(C.hush + 0.6, C.reveal, [["mid", "and later, HbA1c above 5.7%"]], { enter: "spread", exit: "cut", exitBeats: 0.01, enterBeats: 1.6 });
  title(C.reveal, C.attack, [["giant figure", number(count)]], { enter: "slam", exit: "fly", enterBeats: 1.6, exitBeats: 1.2, y: -4, grow: 0.008, glowStrength: 0.9 });
  title(C.reveal + 1, C.trust, [["mid", "patients"]], { enter: "rise", exit: "fade", y: 20, exitBeats: 0.6, grow: 0 });
  title(C.reveal + 3, C.trust, [["mid teal", "One answer."]], { enter: "rise", exit: "fade", y: 32, exitBeats: 0.6, grow: 0 });
  [["trust", "Raw files"], ["trust2", "Clean data"], ["trust3", "Shifted dates"]].forEach(([cue, text], i) => {
    title(C[cue], C.attack, [["mid", `${text} <span class="teal">${number(count)}</span>`]], { card: true, enter: "pop", exit: "fade", enterBeats: 0.8, x: [-29, -1, 29][i], y: 21, grow: 0 });
  });
  title(C.same, C.attack, [["label", "Checked three ways. The same people every time."]], { enter: "rise", exit: "fade", y: 33, grow: 0 });

  // Attack.
  title(C.attack, C.vial - 0.4, [["giant", "Break it."]], { enter: "gather", exit: "burst", enterBeats: 1.6 });
  attacks.forEach(({ title: name, outcome }, i) => {
    const at = C.barrage + i * C.barrageStep;
    title(at, at + 1.5, [["mid", `${name}<span class="stamp ${outcome === "repaired" || outcome === "flagged" ? "teal" : "danger"}">${outcome}</span>`]], {
      card: true, enter: "slam", exit: "fly", enterBeats: 0.55, exitBeats: 0.6,
      x: [-17, 13, -14, 15][i % 4], y: [-25, 24, -11, 12, -28][i % 5], tilt: [12, -12, 8, -14][i % 4], grow: 0.03,
    });
  });
  title(C.score, C.through, [["huge figure", `${attacks.length} attacks.`]], { enter: "slam", exit: "sink", enterBeats: 1, exitBeats: 0.6 });
  title(C.through, C.twice, [["huge teal", "None got through."]], { enter: "slam", exit: "fly", enterBeats: 1.1 });

  // The guard with a memory.
  title(C.twice, C.circle1 + 0.4, [["big", "But what if you ask twice?"]], { enter: "spread", exit: "fade", enterBeats: 2, glowStrength: 0.7 });
  title(C.subtract - 2.4, C.person, [["big", "Subtract."]], { enter: "rise", exit: "cut", exitBeats: 0.01, y: 34, enterBeats: 1.2, glow: false });
  title(C.person, C.remembers, [["big danger", "one person."]], { enter: "slam", exit: "fade", y: 34, enterBeats: 1, glow: false });
  title(C.remembers, C.freeze, [["huge", "LUMEN"], ["huge teal", "remembers."]], { enter: "slam", exit: "sink", enterBeats: 1.2 });
  title(C.callback, C.proof, [["big", "Those two numbers?"]], { enter: "rise", exit: "fade", y: -9 });
  title(C.still, C.proof, [["huge teal", "Still frozen."]], { enter: "arrive", exit: "fade", y: 9 });

  // Proof.
  title(C.proof, C.proof + 6.5, [["mid", "One command. One minute."]], { enter: "rise", exit: "fade", y: -40, grow: 0, glowStrength: 0.8 });
  [["fact1", "800+ tests", -30], ["fact2", "0 leaks found", -2], ["fact3", "0 rows published", 29]].forEach(([cue, text, x]) => {
    title(C[cue], C.finale + 0.6, [["mid teal", text]], { card: true, enter: "pop", exit: "fly", enterBeats: 0.8, x, y: 38, grow: 0 });
  });

  title(C.logo, C.end - 0.4, [["giant", "LUMEN"]], { enter: "gather", exit: "fade", enterBeats: 2.6, y: -9, grow: 0.006 });
  title(C.logo + 2, C.end - 0.4, [["mid", "Ask thousands of records. Never see a person."]], { enter: "rise", exit: "fade", y: 19, grow: 0 });
  title(C.credit, C.end - 0.4, [["label", "Urooj Aslam · Dumroo Hackathon 2026 · Problem 3"], ["note", "Real pipeline, real app, synthetic records (Coherent Data Set, MITRE). Every frame and every sound was made with code."]], { enter: "rise", exit: "fade", y: 33, grow: 0 });
}

// --- Lens: zoom blur, floating light, the heart line ------------------------------------------------

const lens = Object.assign(document.createElement("canvas"), { id: "lens", width: 2560, height: 1440 });
const pen = lens.getContext("2d");
pen.scale(2, 2);
const copy = Object.assign(document.createElement("canvas"), { width: 1920, height: 1080 });
const copyPen = copy.getContext("2d");
const bubble = document.createElement("canvas");

function drawBubble() {
  bubble.width = bubble.height = 128;
  const p = bubble.getContext("2d");
  const light = p.createRadialGradient(64, 64, 8, 64, 64, 62);
  light.addColorStop(0, "rgba(255,255,255,.35)");
  light.addColorStop(0.8, "rgba(255,255,255,.55)");
  light.addColorStop(0.93, "rgba(255,255,255,.9)");
  light.addColorStop(1, "rgba(255,255,255,0)");
  p.fillStyle = light;
  p.fillRect(0, 0, 128, 128);
}

function drawLens(b, camera) {
  pen.globalAlpha = 1;
  pen.clearRect(0, 0, 1280, 720);
  const speed = Math.abs(window.__shared.uRush.value);
  const amount = clamp(speed * 1.1 - 0.12) + blow(b) * 0.28;
  const cx = 640 + camera.shift * 640;
  if (amount > 0.03) {
    // Many small steps, so the blur is one soft movement and not a row of copies.
    for (let i = 1; i <= 24; i++) {
      const size = 1 + i * 0.0083 * amount;
      pen.globalAlpha = Math.min(1, amount * 2) * (1 / (i + 1));
      pen.drawImage(copy, cx - cx * size, 360 - 360 * size, 1280 * size, 720 * size);
    }
  }
  // Light that floats between the camera and the scene shows how fast the camera moves.
  const s = window.__shared.uCameraS.value;
  const strength = 1 - part(b, C.circle1 - 1, C.circle1);
  for (let i = 0; i < 46; i++) {
    const depth = (((random(i) * 9 - s * 0.9) % 9) + 9) % 9 + 0.25;
    const angle = random(i + 50) * TAU - camera.roll;
    const radius = (0.35 + random(i + 90) * 0.9) * 520 / depth;
    const size = (5 + 17 * random(i + 20)) / depth ** 0.7 * 1.8;
    pen.globalAlpha = strength * 0.5 * clamp(depth - 0.25) * clamp((9 - depth) / 2);
    pen.drawImage(bubble, cx + Math.cos(angle) * radius * 1.4 - size, 360 + Math.sin(angle) * radius - size, size * 2, size * 2);
  }
  // A streak of light across the picture with every strong blow.
  const flare = Math.max(0, blow(b) - 0.35);
  if (flare > 0.02) {
    const streak = pen.createLinearGradient(0, 0, 1280, 0);
    streak.addColorStop(0, "rgba(255,255,255,0)");
    streak.addColorStop(clamp(cx / 1280), "rgba(255,255,255,1)");
    streak.addColorStop(1, "rgba(255,255,255,0)");
    pen.fillStyle = streak;
    for (const [height, alpha] of [[90, 0.16], [26, 0.3], [5, 0.8]]) {
      pen.globalAlpha = Math.min(1, flare) * alpha;
      pen.fillRect(0, 360 - (height * flare) / 2, 1280, height * flare);
    }
  }
}

/** The line of the heart monitor that opens the film. */
const beatShape = (x) => {
  const u = ((x % 1) + 1) % 1;
  const peak = (at, width, height) => height * Math.exp(-(((u - at) / width) ** 2));
  return peak(0.3, 0.03, 0.12) + peak(0.42, 0.008, -0.18) + peak(0.45, 0.012, 1) + peak(0.485, 0.01, -0.32) + peak(0.62, 0.04, 0.2);
};
function drawHeartLine(b) {
  const line = $("#heartline");
  const shown = part(b, 0.2, 5) * 1.05;
  const leaving = part(b, C.drop - 1, C.drop);
  line.style.opacity = b < C.drop ? mix(1, 0.4, part(b, C.records, C.question)) * (1 - leaving) : 0;
  if (b >= C.drop) return;
  let path = "";
  for (let x = 0; x <= 1280 * shown; x += 4) {
    const y = 575 - beatShape(x / 427 + 0.05) * mix(230, 95, smooth(part(b, C.records - 1, C.records + 1)));
    path += `${path ? "L" : "M"}${x} ${y.toFixed(1)}`;
  }
  line.querySelector("path").setAttribute("d", path || "M0 575");
}

// --- Shots of the real web app ----------------------------------------------------------------------

function showBeat(index) {
  const beat = document.querySelectorAll(".beat")[index];
  const { top, height } = beat.getBoundingClientRect();
  scrollTo({ top: top + scrollY + (height - innerHeight) * 0.4, behavior: "instant" });
}
const rig = (x, y, z, turnY, turnX, scale) => `perspective(1300px) translate3d(${x}px, ${y}px, ${z}px) rotateY(${turnY}deg) rotateX(${turnX}deg) scale(${scale})`;

function moveApp(b) {
  let visible = 0;
  if (b >= C.ask && b < C.narrow + 1) {
    const u = smooth(part(b, C.ask + 1, C.narrow));
    visible = part(b, C.ask + 1, C.ask + 2.4) * (1 - part(b, C.click + 2, C.narrow));
    root.style.setProperty("--rig", rig(mix(150, 5, u), mix(60, -10, u), mix(-700, 160, out(part(b, C.ask + 1, C.ask + 6))) + 900 * into(part(b, C.click + 1.5, C.narrow)), mix(-38, 9, u), mix(16, -4, u), 1.02));
  } else if (b >= C.vial - 1 && b < C.barrage + 1) {
    const u = smooth(part(b, C.vial - 1, C.barrage));
    visible = part(b, C.vial - 1, C.vial) * (1 - part(b, C.barrage - 0.8, C.barrage));
    root.style.setProperty("--rig", rig(mix(60, 85, u), 0, mix(-420, 60, out(part(b, C.vial - 1, C.vial + 3))) + 700 * into(part(b, C.barrage - 1.5, C.barrage)), mix(24, 5, u), mix(-9, 2, u), 0.98));
  }
  root.style.setProperty("--app", visible);
}

function moveCursor(b) {
  const cursor = $("#cursor");
  const aim = (selector) => { const r = $(selector).getBoundingClientRect(); return [r.left + r.width * 0.5, r.top + r.height * 0.55]; };
  let at = null;
  if (b > C.click - 4 && b < C.click + 1.6) at = [[1150, 640], aim("#ask"), C.click - 4, C.click];
  if (b > C.vial && b < C.vial + 3.2) at = [[1100, 300], aim("[data-featured] .vial"), C.vial, C.vial + 2];
  cursor.style.opacity = at ? 1 : 0;
  if (!at) return;
  const [start, goal, from, to] = at;
  const u = smooth(part(b, from, to));
  const press = Math.exp(-(((b - to) / 0.25) ** 2));
  cursor.style.transform = `translate(${mix(start[0], goal[0], u)}px, ${mix(start[1], goal[1], u) - 60 * Math.sin(u * Math.PI)}px) scale(${1.1 - 0.4 * press})`;
}

// --- Drawings: two questions, one person; the terminal ----------------------------------------------

function drawVenn(b) {
  const venn = $("#venn");
  venn.style.opacity = part(b, C.circle1 - 0.5, C.circle1 + 0.5) * (1 - part(b, C.remembers - 0.4, C.remembers + 0.2));
  const second = back(part(b, C.circle2, C.circle2 + 1.2));
  const together = smooth(part(b, C.subtract - 2, C.subtract));
  const away = into(part(b, C.subtract, C.person));
  const first = back(part(b, C.circle1, C.circle1 + 1.2));
  const left = mix(-215, -13, together);
  const right = mix(215, 13, together);
  $("#q1").setAttribute("transform", `translate(${640 + left} 330) scale(${first})`);
  $("#q2").setAttribute("transform", `translate(${640 + right} 330) scale(${b < C.circle2 ? 0 : second})`);
  $("#hole").setAttribute("transform", `translate(${640 + right} 330) scale(${second})`);
  $("#q2").style.opacity = 1 - away;
  $("#q1 circle").style.fillOpacity = mix(0.24, 0.1, away);
  $("#sliver").style.opacity = away;
  $("#sliver").setAttribute("transform", `translate(${640 + left} 330)`);
  for (const label of document.querySelectorAll("#venn text")) label.style.opacity = 1 - together;
  $("#alone").setAttribute("transform", `translate(${640 + left - 192} 330) scale(${b < C.person ? 0 : back(part(b, C.person, C.person + 1))})`);
}

function drawTerminal(b) {
  const terminal = $("#terminal");
  terminal.style.opacity = part(b, C.proof, C.proof + 1) * (1 - part(b, C.finale, C.finale + 0.8));
  const u = smooth(part(b, C.proof, C.finale));
  terminal.style.transform = `perspective(1300px) translateZ(${mix(-500, 0, out(part(b, C.proof, C.proof + 3))) + 700 * into(part(b, C.finale - 0.4, C.finale + 0.8))}px) rotateY(${mix(-22, 7, u)}deg) rotateX(${mix(12, -2, u)}deg)`;
  if (terminal.style.opacity === "0") return;
  const command = "python run.py --data data/coherent-clinical-data-csv";
  const typed = command.slice(0, Math.floor(part(b, C.proof + 0.3, C.proof + 1.6) * command.length));
  const shown = Math.floor(part(b, C.proof + 1.8, C.fact1) * window.RUN_LOG.length);
  const lines = window.RUN_LOG.slice(0, shown);
  const pre = terminal.querySelector("pre");
  pre.innerHTML = [`<b>$ ${typed}</b>`, ...lines.map((line) => line.replace(/[&<>]/g, (c) => `&#${c.charCodeAt(0)};`))].slice(-17).join("\n");
}

// --- The clock --------------------------------------------------------------------------------------

/* Things that happen once, in order. A function may wait for the app. */
const until = async (test) => { while (!test()) await new Promise((resolve) => setTimeout(resolve, 5)); };
const raiseStage = () => { $("#stage").hidePopover(); $("#stage").showPopover(); };
let cohorts = [];
const rings = (n) => window.__scene.setCohorts(cohorts.slice(0, n));
const EVENTS = [
  [C.ask - 2, () => { showBeat(4); rings(1); }],
  [C.click, () => $("#ask").click()],
  [C.step1 + 1.5, () => rings(2)], [C.step2 + 1.5, () => rings(3)], [C.step3 + 1.5, () => rings(4)], [C.reveal, () => rings(5)],
  [C.attack + 1, () => showBeat(6)],
  [C.vial + 2, async () => { $("[data-featured] .vial").click(); await until(() => $("#verdict").dataset.state === "blocked"); }],
  ...["refused", "removed", "blocked"].map((outcome, i) => [C.barrage + i * 3, () => void window.__scene.attack(outcome)]),
  [C.freeze - 6, () => showBeat(7)],
  [C.freeze, async () => { $("#freeze").click(); await until(() => $("#frost-screen").open); raiseStage(); }],
  [C.proof - 0.6, () => $("#thaw").click()],
].sort((x, y) => x[0] - y[0]);

const yieldToPage = () => new Promise((resolve) => setTimeout(resolve, 0));

window.film = {
  /** Go to a beat. draw: false only moves the world on, to reach a later part of the film quickly. */
  async step(b, milliseconds, draw) {
    window.__skip = !draw;
    while (EVENTS.length && EVENTS[0][0] <= b) await EVENTS.shift()[1]();
    window.__cam = cameraAt(b);
    root.style.setProperty("--ice-text", 1 - part(b, C.callback - 1.6, C.callback - 0.5));
    root.style.setProperty("--ice-zoom", mix(1.7, 1.3, out(part(b, C.freeze, C.freeze + 3))) + (b - C.freeze) * 0.02);
    root.style.setProperty("--grade", GRADE(b));
    root.style.setProperty("--tint", tint(b));
    if (draw) moveApp(b);
    window.__step(milliseconds);
    if (draw) copyPen.drawImage($("#scene"), 0, 0, 1920, 1080); // now, because the browser empties the canvas later
    await yieldToPage();
    if (!draw) return;
    drawLens(b, window.__cam);
    drawHeartLine(b);
    for (const shot of shots) drawShot(shot, b);
    drawVenn(b);
    drawTerminal(b);
    moveCursor(b);
    $("#white").style.opacity = Math.min(1, WHITE(b) + 0.5 * Math.max(0, blow(b) - 0.5) * (b > C.drop ? 1 : 0));
    for (const bar of document.querySelectorAll(".bar")) bar.style.scale = `1 ${BARS(b)}`;
    await window.__painted();
  },
};

export async function prepare() {
  const post = (url) => fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }).then((r) => r.json());
  const [report, list] = await Promise.all(["api/report", "api/attacks"].map((url) => fetch(url).then((r) => r.json())));
  const attacks = [];
  for (const { name, title: label } of list) attacks.push({ title: label, outcome: (await post(`api/attacks/${name}`)).outcome });
  const patients = report.files.find(({ file }) => file === "patients").kept;
  cohorts = [{ share: 1 }, ...report.waterfall.map(({ count }) => ({ share: count / patients }))];

  root.classList.add("film");
  // The app scrolls softly to an answer. Here only the film decides where the page is.
  const jump = window.scrollTo.bind(window);
  window.scrollTo = (place) => place.behavior === "instant" && jump(place);
  $("#scene").after(lens, Object.assign(document.createElement("div"), { id: "grade" }));
  drawBubble();
  document.body.insertAdjacentHTML("beforeend", `<div id="stage" popover="manual">
    <div id="white"></div>
    <svg id="heartline" viewBox="0 0 1280 720" style="inset:0;width:100%;height:100%"><path fill="none" stroke="#0f6b66" stroke-width="3" stroke-linejoin="round" stroke-linecap="round" d="M0 575"/></svg>
    <svg id="venn" viewBox="0 0 1280 720">
      <defs><mask id="cut" maskUnits="userSpaceOnUse" x="0" y="0" width="1280" height="720"><rect width="1280" height="720" fill="#fff"/><g id="hole"><circle r="196" fill="#000"/></g></mask></defs>
      <g id="q1"><circle r="196" fill="#0f6b66" fill-opacity=".24" stroke="#0f6b66" stroke-width="3"/><text y="-8">Question 1</text><text y="38" class="ok">✓ allowed</text></g>
      <g id="q2"><circle r="196" fill="#8fae9b" fill-opacity=".36" stroke="#0f6b66" stroke-width="3"/><text y="-8">Question 2</text><text y="38" class="ok">✓ allowed</text></g>
      <g mask="url(#cut)"><g id="sliver"><circle r="196" fill="#e4664f"/></g></g>
      <g id="alone"><circle r="58" fill="#fff" fill-opacity=".85" stroke="#e4664f" stroke-width="4"/><circle cy="-14" r="13" fill="#a93a26"/><path d="M-24 30a24 24 0 0 1 48 0z" fill="#a93a26"/></g>
    </svg>
    <div id="terminal"><pre></pre></div><div id="cursor"></div>
    <div class="bar top"></div><div class="bar bottom"></div></div>
    <style>#venn text{font:400 36px var(--serif);fill:var(--ink);text-anchor:middle}#venn .ok{font:600 22px var(--sans);fill:var(--teal)}.bar.top{transform-origin:top}.bar.bottom{transform-origin:bottom}</style>`);
  $("#stage").showPopover();
  writeTitles({ report, attacks });
}
