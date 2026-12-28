// Entry point of the three.js world. It connects the parts, owns the frame loop and offers the functions in docs/WEB.md.
import { PerspectiveCamera, Scene, Vector4, WebGLRenderer } from "three";
import { createChamber } from "./chamber.js";
import { createCheckpoints } from "./checkpoints.js";
import { createDefence } from "./defence.js";
import { createForeground } from "./foreground.js";
import { createHeart } from "./heart.js";
import { createJourney, LAST_PROGRESS, STILLS } from "./journey.js";
import { createNoiseTile } from "./noise-tile.js";
import { backgroundColor } from "./palette.js";
import { createPearls, PEARL_COUNT, WINDOW } from "./pearls.js";
import { createQuality } from "./quality.js";
import { createSharedUniforms } from "./shading.js";
import { createValve } from "./valve.js";
import { createVessel } from "./vessel.js";

const SPRING = 4.4; // how fast the camera follows the scroll position; lower feels heavier
const FADE_SECONDS = 0.28;
const LEAST_REJECTED = 0.16; // below this share the rejected stream could not be seen
const DEFENCE_CHAPTER = 4;
const POINTER_SPEED = 5; // how fast the scene follows the pointer
const FULL_RUSH = 11; // vessel length per second that counts as full speed

function createRenderer(canvas) {
  const context = canvas.getContext("webgl2", { antialias: true, alpha: false, powerPreference: "high-performance" });
  if (!context) return null;
  const renderer = new WebGLRenderer({ canvas, context });
  renderer.setClearColor(backgroundColor);
  return renderer;
}

// Resolves when the first picture can be drawn, or with null when the browser has no WebGL. Shaders are prepared in
// the background, so the page stays usable in the meantime.
// adaptive: false keeps the best quality; the test page uses it for measurements and pictures.
export async function createScene(canvas, { reducedMotion = false, adaptive = true } = {}) {
  const renderer = createRenderer(canvas);
  if (!renderer) return null;

  const shared = createSharedUniforms();
  const tile = createNoiseTile(renderer);
  const ripple = { value: new Vector4() };
  const world = new Scene();
  const camera = new PerspectiveCamera(50, 1, 0.05, 80);

  const heart = createHeart();
  const journey = createJourney(camera, shared);
  const vessel = createVessel(shared, tile.texture, ripple);
  const pearls = createPearls(shared);
  const chamber = createChamber(shared, tile.texture, pearls.uniforms.uRingScale);
  const valve = createValve(shared, tile.texture);
  const defence = createDefence(shared, tile.texture, ripple, reducedMotion);
  const foreground = createForeground(shared);
  const parts = [vessel, pearls, chamber, valve, defence, foreground, tile];
  world.add(vessel.group, pearls.mesh, foreground.mesh); // what the first screen shows
  const later = [valve.group, chamber.group, defence.group];

  pearls.uniforms.uRejected.value = LEAST_REJECTED;

  let wanted = 0;
  let progress = reducedMotion ? STILLS[0] : 0;
  let velocity = 0;
  let frost = 0;
  let still = STILLS[0]; // reduced motion: the picture to show next
  let fade = 0;
  let time = 0;
  let lastS = null;
  let checkpoints = null; // they join later, because their names need the font of the page
  const finger = { x: 0, y: 0, strength: 0 }; // where the pointer really is
  let last = 0;
  let request = 0;
  let running = false;
  const quality = createQuality(({ pearls: share }) => {
    pearls.setCount(Math.round(PEARL_COUNT * share));
    resize();
  }, adaptive);

  function resize() {
    const width = canvas.clientWidth || 1;
    const height = canvas.clientHeight || 1;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, quality.current().pixelRatio));
    renderer.setSize(width, height, false);
    renderer.getDrawingBufferSize(shared.uResolution.value);
    journey.resize(width, height);
    if (reducedMotion) wake();
  }

  function followScroll(dt) {
    // Critically damped spring: it follows without overshooting, like a body carried by a fluid.
    // Two half steps keep it stable when frames are slow.
    for (let i = 0; i < 2; i++) {
      const pull = SPRING * SPRING * (wanted - progress) - 2 * SPRING * velocity;
      velocity += (pull * dt) / 2;
      progress += (velocity * dt) / 2;
    }
  }

  // Reduced motion: fade out, change the picture, fade in.
  function followStills(dt) {
    const step = dt / FADE_SECONDS;
    fade = still === progress ? Math.max(0, fade - step) : Math.min(1, fade + step);
    if (fade === 1) progress = still;
  }

  // Everything that reacts to the pointer or to speed reads these two smoothed values.
  function feel(dt, s) {
    const blend = 1 - Math.exp(-dt * POINTER_SPEED);
    const pointer = shared.uPointer.value;
    pointer.x += (finger.x - pointer.x) * blend;
    pointer.y += (finger.y - pointer.y) * blend;
    pointer.z += (finger.strength * (1 - frost) - pointer.z) * blend * 0.6;
    if (dt > 0 && lastS !== null) {
      const speed = Math.min(1, Math.max(-1, (s - lastS) / dt / FULL_RUSH));
      shared.uRush.value += (speed - shared.uRush.value) * blend;
    }
    lastS = s;
  }

  function update(dt) {
    if (reducedMotion) followStills(dt);
    else followScroll(dt);
    const atDefence = Math.max(0, 1 - Math.abs(progress - DEFENCE_CHAPTER - 0.3) / 0.6);
    const calm = Math.max(pearls.uniforms.uGather.value, atDefence, defence.active ? 1 : 0);
    const pace = (1 - 0.95 * frost) * (1 - 0.55 * calm);
    const beat = heart.advance(reducedMotion ? 0 : dt, pace);
    if (!reducedMotion) time += dt * (1 - 0.95 * frost);

    shared.uTime.value = time;
    shared.uFlow.value = beat.flow;
    shared.uHeart.value = beat.beats;
    shared.uPulse.value = beat.pulse;
    shared.uFrost.value = frost;
    shared.uFade.value = Math.max(fade, defence.fade);

    const view = journey.place(progress, time, beat.pulse, shared.uPointer.value, shared.uRush.value);
    if (!reducedMotion) feel(dt, view.travelled);
    pearls.uniforms.uGather.value = view.gather;
    pearls.uniforms.uRingScale.value = view.ringScale;
    pearls.update(dt);
    chamber.update(dt, view.gather);
    valve.update(reducedMotion ? 0.35 : beat.valveOpen, view.s);
    defence.update(dt, { camera, s: view.s, presence: atDefence });
    checkpoints?.update(view.s);
    const start = shared.uWindowStart.value;
    vessel.showBetween(start - 1, start + WINDOW + 4);
  }

  function frame(now) {
    request = 0;
    const elapsed = now - last;
    last = now;
    // After a pause the elapsed time is meaningless, so one frame never counts as more than 120 ms.
    update(Math.min(elapsed / 1000, 0.12));
    // A new size empties the canvas, so it must change before the picture is drawn. Otherwise the screen flashes black.
    if (adaptive && !reducedMotion) quality.record(elapsed);
    renderer.render(world, camera);
    if (reducedMotion && settled()) running = false;
    else request = requestAnimationFrame(frame);
  }

  const settled = () => still === progress && fade === 0 && !defence.active && pearls.uniforms.uMorph.value === 1;

  function wake() {
    if (running || document.hidden || renderer.getContext().isContextLost()) return;
    running = true;
    last = performance.now();
    quality.ignoreNextFrames();
    request = requestAnimationFrame(frame);
  }
  function sleep() {
    running = false;
    cancelAnimationFrame(request);
    defence.finishNow(); // nobody should wait for an animation that is not drawn
  }

  const onVisibility = () => (document.hidden ? sleep() : wake());
  const onContextLost = (event) => {
    event.preventDefault(); // allows the browser to give the context back
    sleep();
  };
  const onContextRestored = () => {
    renderer.setClearColor(backgroundColor);
    tile.redraw();
    wake();
  };
  const onPointer = (event) => {
    finger.x = (event.clientX / window.innerWidth) * 2 - 1;
    finger.y = 1 - (event.clientY / window.innerHeight) * 2;
    if (finger.strength === 0) shared.uPointer.value.set(finger.x, finger.y, shared.uPointer.value.z);
    finger.strength = 1;
  };
  const onPointerGone = () => (finger.strength = 0);
  const onFingerUp = (event) => event.pointerType === "touch" && onPointerGone();
  window.addEventListener("pointermove", onPointer, { passive: true });
  window.addEventListener("pointerdown", onPointer, { passive: true });
  window.addEventListener("pointerup", onFingerUp);
  window.addEventListener("pointercancel", onPointerGone);
  document.documentElement.addEventListener("pointerleave", onPointerGone);
  const observer = new ResizeObserver(() => {
    resize();
    if (running) renderer.render(world, camera);
  });
  observer.observe(canvas);
  document.addEventListener("visibilitychange", onVisibility);
  canvas.addEventListener("webglcontextlost", onContextLost);
  canvas.addEventListener("webglcontextrestored", onContextRestored);
  resize();
  update(0);
  await Promise.all([tile.ready, renderer.compileAsync(world, camera)]);
  wake();
  // The other chapters join one by one, each when its shaders are ready, so nothing stutters when it first appears.
  (async () => {
    checkpoints = await createCheckpoints(shared);
    parts.push(checkpoints);
    checkpoints.update(shared.uCameraS.value);
    for (const group of [checkpoints.group, ...later]) {
      await renderer.compileAsync(group, camera, world);
      world.add(group);
      if (reducedMotion) wake();
    }
  })();

  return {
    setProgress(value) {
      wanted = Math.min(LAST_PROGRESS, Math.max(0, value));
      still = STILLS[Math.min(STILLS.length - 1, Math.floor(wanted))];
      wake();
    },
    setRejected(share) {
      pearls.uniforms.uRejected.value = Math.min(1, Math.max(LEAST_REJECTED, share));
      wake();
    },
    setCohorts(steps) {
      pearls.setCohorts(steps, reducedMotion);
      chamber.setCohorts(steps, reducedMotion);
      wake();
    },
    attack(outcome) {
      if (document.hidden || renderer.getContext().isContextLost()) return Promise.resolve();
      const finished = defence.start(outcome);
      wake();
      return finished;
    },
    setFrost(amount) {
      frost = Math.min(1, Math.max(0, amount));
      wake();
    },
    dispose() {
      sleep();
      observer.disconnect();
      window.removeEventListener("pointermove", onPointer);
      window.removeEventListener("pointerdown", onPointer);
      window.removeEventListener("pointerup", onFingerUp);
      window.removeEventListener("pointercancel", onPointerGone);
      document.documentElement.removeEventListener("pointerleave", onPointerGone);
      document.removeEventListener("visibilitychange", onVisibility);
      canvas.removeEventListener("webglcontextlost", onContextLost);
      canvas.removeEventListener("webglcontextrestored", onContextRestored);
      for (const part of parts) part.dispose();
      shared.uPath.value.dispose();
      renderer.dispose();
    },
  };
}
