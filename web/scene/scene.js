// Entry point of the three.js world. It connects the parts, owns the frame loop and offers the functions in docs/WEB.md.
import { PerspectiveCamera, Scene, Vector4, WebGLRenderer } from "three";
import { createChamber } from "./chamber.js";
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

const SPRING = 3.4; // how fast the camera follows the scroll position; lower feels heavier
const FADE_SECONDS = 0.28;
const LEAST_REJECTED = 0.16; // below this share the rejected stream could not be seen
const DEFENCE_CHAPTER = 4;

function createRenderer(canvas) {
  const context = canvas.getContext("webgl2", { antialias: true, alpha: false, powerPreference: "high-performance" });
  if (!context) return null;
  const renderer = new WebGLRenderer({ canvas, context });
  renderer.setClearColor(backgroundColor);
  return renderer;
}

// adaptive: false keeps the best quality; the test page uses it for measurements and pictures.
export function createScene(canvas, { reducedMotion = false, adaptive = true } = {}) {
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
  world.add(vessel.group, pearls.mesh, chamber.group, valve.group, defence.group, foreground.mesh);

  pearls.uniforms.uRejected.value = LEAST_REJECTED;

  let wanted = 0;
  let progress = reducedMotion ? STILLS[0] : 0;
  let velocity = 0;
  let frost = 0;
  let still = STILLS[0]; // reduced motion: the picture to show next
  let fade = 0;
  let time = 0;
  let last = 0;
  let request = 0;
  let running = false;
  const quality = createQuality(({ pearls: share }) => {
    pearls.setCount(Math.round(PEARL_COUNT * share));
    resize();
  });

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
    const pull = SPRING * SPRING * (wanted - progress) - 2 * SPRING * velocity;
    velocity += pull * dt;
    progress += velocity * dt;
  }

  // Reduced motion: fade out, change the picture, fade in.
  function followStills(dt) {
    const step = dt / FADE_SECONDS;
    fade = still === progress ? Math.max(0, fade - step) : Math.min(1, fade + step);
    if (fade === 1) progress = still;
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

    const view = journey.place(progress, time, beat.pulse);
    pearls.uniforms.uGather.value = view.gather;
    pearls.uniforms.uRingScale.value = view.ringScale;
    pearls.update(dt);
    chamber.update(dt, view.gather);
    valve.update(reducedMotion ? 0.35 : beat.valveOpen, view.s);
    defence.update(dt, { camera, s: view.s, presence: atDefence });
    const start = shared.uWindowStart.value;
    vessel.showBetween(start - 1, start + WINDOW + 4);
  }

  function frame(now) {
    request = 0;
    const elapsed = now - last;
    last = now;
    // After a pause the elapsed time is meaningless, so one frame never counts as more than 50 ms.
    update(Math.min(elapsed / 1000, 0.05));
    renderer.render(world, camera);
    if (adaptive && !reducedMotion) quality.record(elapsed);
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
  const observer = new ResizeObserver(resize);
  observer.observe(canvas);
  document.addEventListener("visibilitychange", onVisibility);
  canvas.addEventListener("webglcontextlost", onContextLost);
  canvas.addEventListener("webglcontextrestored", onContextRestored);
  resize();
  update(0);
  renderer.compile(world, camera); // all shaders now, so no chapter stutters when it first appears
  wake();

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
      document.removeEventListener("visibilitychange", onVisibility);
      canvas.removeEventListener("webglcontextlost", onContextLost);
      canvas.removeEventListener("webglcontextrestored", onContextRestored);
      for (const part of parts) part.dispose();
      shared.uPath.value.dispose();
      renderer.dispose();
    },
  };
}
