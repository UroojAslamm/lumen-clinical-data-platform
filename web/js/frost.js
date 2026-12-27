/* The ice that covers the screen when a query is refused.

Crystals grow from the edges like frost on a window: stems with branches, branches with barbs, always
at sixty degrees, until they meet other ice or the warm centre. The growth is calculated once, as
short line segments in the order of their birth. Each frame only draws the segments that were born
since the last one, so the cost stays small on weak graphics. Fog grows with the stems, on a second,
very small canvas that the browser scales up. */

const GROWTH_MS = 2000;
const THAW_MS = 900;
const LARGEST_SIDE = 1600; // pixels of the drawing; the browser scales it up on larger screens
const FOG_SCALE = 1 / 8;
const STEP = 6; // length of one segment, and the size of one cell in the map of the ice
const SIXTY_DEGREES = Math.PI / 3;
const LEVELS = [
  { width: 2.8, ticksPerStep: 1, longest: Infinity }, // stems
  { width: 1.5, ticksPerStep: 2, longest: Infinity }, // branches grow at half the speed
  { width: 0.9, ticksPerStep: 2, longest: 5 }, // barbs
];
const INKS = [
  { style: "rgba(255, 255, 255, .13)", offset: 0, thickness: 6 }, // the body of the ice
  { style: "rgba(40, 104, 108, .34)", offset: 0.9, thickness: 1.2 }, // its shaded side
  { style: "rgba(255, 255, 255, 1)", offset: 0, thickness: 1 },
];

const between = (low, high) => low + Math.random() * (high - low);
const nextFrame = () => new Promise(requestAnimationFrame);

/** `onAmount` receives 0 to 1 while the ice grows and melts. */
export function createFrost(dialog, { reducedMotion, onAmount }) {
  const [fogLayer, iceLayer] = [...dialog.querySelectorAll("canvas")].map((canvas) => canvas.getContext("2d"));
  let run = 0; // a newer animation stops the older one

  async function freeze({ reason, explanation }) {
    if (dialog.open) return;
    dialog.querySelector("h2").textContent = reason;
    dialog.querySelector("#frost-detail").textContent = explanation;
    dialog.classList.remove("thawing");
    fitCanvas(iceLayer.canvas, 1);
    fitCanvas(fogLayer.canvas, FOG_SCALE);
    const segments = crystals(iceLayer.canvas);
    dialog.showModal();
    requestAnimationFrame(() => dialog.classList.add("frozen"));
    const grow = growth(iceLayer, fogLayer, segments);
    if (reducedMotion) onAmount(grow(1));
    else await animate(GROWTH_MS, grow);
  }

  async function thaw() {
    if (!dialog.open || dialog.classList.contains("thawing")) return;
    dialog.classList.add("thawing");
    dialog.classList.remove("frozen");
    if (!reducedMotion) await animate(THAW_MS, melting([iceLayer, fogLayer]));
    onAmount(0);
    dialog.close(); // the browser gives the focus back to the control that had it
  }

  async function animate(duration, draw) {
    const current = ++run;
    const start = await nextFrame();
    for (let progress = 0; progress < 1 && current === run;) {
      progress = Math.min(1, Math.max(0, (await nextFrame()) - start) / duration);
      onAmount(draw(progress));
    }
  }

  dialog.querySelector("button").addEventListener("click", thaw);
  dialog.addEventListener("cancel", (event) => {
    event.preventDefault();
    thaw();
  });
  // The page behind must not scroll while it cannot be seen.
  for (const type of ["wheel", "touchmove"]) {
    dialog.addEventListener(type, (event) => event.preventDefault(), { passive: false });
  }
  return { freeze, thaw };
}

function fitCanvas(canvas, resolution) {
  const scale = resolution * Math.min(1, LARGEST_SIDE / Math.max(innerWidth, innerHeight));
  canvas.width = Math.round(innerWidth * scale);
  canvas.height = Math.round(innerHeight * scale);
}

// --- Growing ----------------------------------------------------------------------------------

/** Grow all tips together, one tick at a time. Return the segments in the order of their birth. */
function crystals({ width, height }) {
  const segments = [];
  const ice = iceMap(width, height);
  let tips = seeds(width, height);
  for (let tick = 0; tips.length > 0; tick += 1) {
    const next = [];
    for (const tip of tips) {
      if (tick < tip.start || tick % LEVELS[tip.level].ticksPerStep !== 0) {
        next.push(tip);
        continue;
      }
      const from = { x: tip.x, y: tip.y };
      tip.angle += tip.bend;
      tip.x += Math.cos(tip.angle) * STEP;
      tip.y += Math.sin(tip.angle) * STEP;
      if (!ice.claim(tip)) continue;
      segments.push({ from, to: { x: tip.x, y: tip.y }, level: tip.level, tick });
      tip.steps += 1;
      if (tip.steps < LEVELS[tip.level].longest) next.push(tip);
      if (tip.level < LEVELS.length - 1 && tip.steps % 2 === 0) next.push(...sideTips(tip, tick));
    }
    tips = next;
  }
  return segments;
}

/** Points along the four edges, each looking inwards. */
function seeds(width, height) {
  const gap = Math.max(width, height) / 13;
  const found = [];
  const add = (x, y, inwards) => found.push({
    x, y, level: 0, steps: 0, parent: null,
    angle: inwards + between(-0.6, 0.6),
    bend: between(-0.016, 0.016),
    start: Math.floor(between(0, 22)),
  });
  for (let x = gap / 2; x < width; x += gap) {
    add(x + between(-gap, gap) / 3, 0, Math.PI / 2);
    add(x + between(-gap, gap) / 3, height, -Math.PI / 2);
  }
  for (let y = gap / 2; y < height; y += gap) {
    add(0, y + between(-gap, gap) / 3, 0);
    add(width, y + between(-gap, gap) / 3, Math.PI);
  }
  return found;
}

function sideTips(parent, tick) {
  return [-1, 1].map((side) => ({
    x: parent.x, y: parent.y, level: parent.level + 1, steps: 0, parent,
    angle: parent.angle + side * SIXTY_DEGREES,
    bend: -side * between(0, 0.012),
    start: tick + 1,
  }));
}

/** Remembers which tip froze each cell. Ice cannot grow through other ice, or into the centre. */
function iceMap(width, height) {
  const columns = Math.ceil(width / STEP);
  const owners = new Array(columns * Math.ceil(height / STEP));
  const isClear = clearCentre(width, height);
  return {
    claim(tip) {
      const { x, y, parent } = tip;
      if (x < 0 || y < 0 || x >= width || y >= height || isClear(x, y)) return false;
      const cell = Math.floor(y / STEP) * columns + Math.floor(x / STEP);
      const owner = owners[cell];
      if (owner && owner !== tip && owner !== parent && owner.parent !== parent) return false;
      owners[cell] = tip;
      return true;
    },
  };
}

/** The message stands in an ellipse in the middle. Its edge is uneven, like real ice. */
function clearCentre(width, height) {
  const radiusX = Math.min(width * 0.46, Math.max(width * 0.29, 260));
  const radiusY = height * 0.32;
  const phase = between(0, 6);
  return (x, y) => {
    const dx = (x - width / 2) / radiusX;
    const dy = (y - height / 2) / radiusY;
    const angle = Math.atan2(dy, dx);
    const edge = 1 + 0.07 * Math.sin(angle * 4 + phase) + 0.05 * Math.sin(angle * 9 - phase);
    return Math.hypot(dx, dy) < edge;
  };
}

// --- Drawing ----------------------------------------------------------------------------------

/** Return a function that draws the ice up to a progress from 0 to 1. */
function growth(iceLayer, fogLayer, segments) {
  const lastTick = segments.at(-1).tick;
  const fog = fogSprite(Math.max(fogLayer.canvas.width, fogLayer.canvas.height) / 4);
  let drawn = 0;
  return (progress) => {
    // Ice starts fast and slows down as it meets the warm centre.
    const tick = lastTick * (1 - (1 - progress) ** 1.6);
    const born = [];
    while (drawn < segments.length && segments[drawn].tick <= tick) {
      born.push(segments[drawn]);
      drawn += 1;
    }
    drawFog(fogLayer, fog, born);
    drawIce(iceLayer, born);
    return progress;
  };
}

function drawIce(context, segments) {
  context.lineCap = "round";
  for (const { style, offset, thickness } of INKS) {
    context.strokeStyle = style;
    LEVELS.forEach(({ width }, level) => {
      context.lineWidth = width * thickness;
      context.beginPath();
      for (const { from, to } of segments.filter((segment) => segment.level === level)) {
        context.moveTo(from.x + offset, from.y + offset);
        context.lineTo(to.x + offset, to.y + offset);
      }
      context.stroke();
    });
  }
}

function drawFog(context, fog, segments) {
  for (const { to, level, tick } of segments) {
    if (level > 0 || tick % 5 !== 0) continue;
    context.drawImage(fog, to.x * FOG_SCALE - fog.width / 2, to.y * FOG_SCALE - fog.height / 2);
  }
}

function fogSprite(size) {
  const sprite = new OffscreenCanvas(size, size);
  const context = sprite.getContext("2d");
  const fog = context.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  fog.addColorStop(0, "rgba(208, 226, 224, .3)");
  fog.addColorStop(1, "rgba(208, 226, 224, 0)");
  context.fillStyle = fog;
  context.fillRect(0, 0, size, size);
  return sprite;
}

/** Return a function that melts both layers from the warm centre outwards. */
function melting(layers) {
  return (progress) => {
    for (const context of layers) {
      const { width, height } = context.canvas;
      const radius = Math.max(1, Math.hypot(width, height) * 0.7 * progress);
      const warmth = context.createRadialGradient(
        width / 2, height / 2, radius * 0.55, width / 2, height / 2, radius);
      warmth.addColorStop(0, "rgba(0, 0, 0, .5)");
      warmth.addColorStop(1, "rgba(0, 0, 0, 0)");
      context.globalCompositeOperation = "destination-out";
      context.fillStyle = warmth;
      context.fillRect(0, 0, width, height);
      context.globalCompositeOperation = "source-over";
    }
    return 1 - progress;
  };
}
