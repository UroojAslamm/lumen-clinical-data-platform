"""Film the web app frame by frame: python tools/film/record.py OUT_FOLDER [options]

The running app is loaded into Chromium, stage.js directs it, and every frame is one step of a
virtual clock. The computer may be as slow as it likes. Start the app first: python run.py serve
"""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from playwright.sync_api import Page, Route, sync_playwright

HERE = Path(__file__).resolve().parent
SIZE = {"width": 1280, "height": 720}

# Time stands still until __step moves it on. Chance always falls the same way.
CLOCK = """(() => {
  let now = 1000, id = 0, seed = 7;
  const waiting = new Map();
  const realFrame = window.requestAnimationFrame.bind(window);
  Math.random = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  performance.now = () => now;
  window.requestAnimationFrame = (f) => { waiting.set(++id, f); return id; };
  window.cancelAnimationFrame = (i) => waiting.delete(i);
  Element.prototype.scrollIntoView = () => {};
  window.__painted = () => new Promise((done) => realFrame(() => done()));
  window.__step = (ms) => {
    now += ms;
    const frames = [...waiting.values()];
    waiting.clear();
    for (const frame of frames) frame(now);
    for (const animation of document.getAnimations()) {
      if (animation.playState === "running") { animation.pause(); animation.__time = 0; }
      if (animation.playState !== "paused") continue;
      animation.__time = (animation.__time ?? 0) + ms;
      const end = animation.effect.getComputedTiming().endTime;
      if (animation.__time >= end) animation.finish();
      else animation.currentTime = animation.__time;
    }
  };
})()"""

# The film needs a camera that is free, and access to the scene. Each text must occur exactly once.
PATCHES = {
    "scene/journey.js": [
        (
            "      camera.fov = fov + RUSH_FOV * Math.abs(rush);",
            """      const cam = window.__cam;
      camera.translateZ(-3.4);
      camera.rotateY(cam.orbit);
      camera.translateZ(3.4 - cam.dolly);
      camera.rotateY(cam.yaw);
      camera.rotateX(cam.pitch);
      camera.rotateZ(cam.roll);
      camera.fov = Math.min(118, Math.max(18, fov + cam.fov + RUSH_FOV * Math.abs(rush)));""",
        ),
        (
            'elements[8] = -chapterValue("shiftX", progress) * wide;',
            "elements[8] = -cam.shift;",
        ),
        (
            'chapterValue("quietX", progress) * wide, chapterValue("quietY", progress)',
            "0, 0",
        ),
        (
            "camera.up.set(Math.sin(time * 0.17) * 0.02 + rush * 0.16",
            "camera.up.set(0 * rush",
        ),
    ],
    "scene/scene.js": [
        ("    else followScroll(dt);", "    else progress = window.__cam.progress;"),
        (
            "    renderer.render(world, camera);\n    if (reducedMotion",
            "    if (!window.__skip) renderer.render(world, camera);\n    if (reducedMotion",
        ),
        (
            "  const shared = createSharedUniforms();",
            "  const shared = (window.__shared = createSharedUniforms());",
        ),
        (
            "      world.add(group);\n",
            "      world.add(group);\n      window.__groups = (window.__groups ?? 0) + 1;\n",
        ),
    ],
    # The scene is drawn as sharp as the picture, and the page leaves the rings to the film.
    "scene/quality.js": [("{ pixelRatio: 1.25, pearls: 1 }", "{ pixelRatio: 4, pearls: 1 }")],
    "js/main.js": [
        ("animated: () => !reducedMotion &&", "animated: () => !window.film && !reducedMotion &&"),
        (
            "setCohorts: (steps) => scene.setCohorts(steps),",
            "setCohorts: (steps) => window.film || scene.setCohorts(steps),",
        ),
        ("onAsked: () => goTo(", "onAsked: () => window.film || goTo("),
        ("{ reducedMotion })", "{ reducedMotion, adaptive: false })"),
        ("const scene = sceneWhenReady();", "const scene = (window.__scene = sceneWhenReady());"),
    ],
}


def patched(route: Route) -> None:
    name = next(name for name in PATCHES if route.request.url.endswith(name))
    response = route.fetch()
    text = response.text()
    for old, new in PATCHES[name]:
        if text.count(old) != 1:
            raise ValueError(f"{name} has changed. Not found exactly once: {old}")
        text = text.replace(old, new)
    route.fulfill(response=response, body=text)


def open_film(page: Page, url: str, run_log: list[str]) -> None:
    cues = json.loads((HERE / "cues.json").read_text())
    page.add_init_script(CLOCK)
    page.add_init_script(
        f"window.CUES = {json.dumps(cues)}; window.RUN_LOG = {json.dumps(run_log)};"
        "window.__cam = { progress: 0, roll: 0, yaw: 0, pitch: 0,"
        " fov: 0, orbit: 0, dolly: 0, shift: 0 };"
    )
    for name in PATCHES:
        page.route(f"**/{name}", patched)
    page.route(
        "**/stage.js", lambda r: r.fulfill(path=HERE / "stage.js", content_type="text/javascript")
    )
    page.goto(url)
    # The app prepares its scene between frames, so the clock must tick, without moving on.
    page.evaluate(
        "async () => { const waiting = () => document.documentElement.matches('.waiting');"
        " while (window.__groups !== 4 || waiting())"
        " { __step(0); await new Promise((next) => setTimeout(next, 20)); } }"
    )
    page.add_style_tag(path=HERE / "stage.css")
    page.evaluate("import('/stage.js').then((stage) => stage.prepare())")


def film(job: tuple) -> list[str]:
    url, out, fps, scale, run_log, wanted = job
    beats_per_frame = json.loads((HERE / "cues.json").read_text())["bpm"] / 60 / fps
    problems = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path="/opt/pw-browsers/chromium",
            args=[
                "--use-angle=swiftshader",
                "--enable-unsafe-swiftshader",
                "--ignore-gpu-blocklist",
            ],
        )
        page = browser.new_page(viewport=SIZE, device_scale_factor=scale, bypass_csp=True)
        page.on("pageerror", lambda error: problems.append(str(error)))
        open_film(page, url, run_log)
        done = 0
        for frame in wanted:
            # Skipped frames still move the world on, so every process sees the same film.
            page.evaluate(
                "async ([from, to, beat, ms]) => { for (let i = from; i < to; i++)"
                " await film.step(i * beat, ms, false); await film.step(to * beat, ms, true); }",
                [done, frame, beats_per_frame, 1000 / fps],
            )
            done = frame + 1
            page.screenshot(
                path=f"{out}/{frame:05d}.jpg", type="jpeg", quality=96, animations="allow"
            )
        browser.close()
    return problems


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--url", default="http://127.0.0.1:8000/")
    parser.add_argument("--run-log", type=Path, required=True, help="saved output of run.py")
    parser.add_argument("--fps", type=int, default=60)
    parser.add_argument("--scale", type=float, default=2, help="2 gives 2560x1440")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--beats", type=float, nargs="+", help="only the frames at these beats")
    parser.add_argument("--span", type=float, nargs=2, help="only the frames between two beats")
    options = parser.parse_args()

    cues = json.loads((HERE / "cues.json").read_text())
    options.out.mkdir(parents=True, exist_ok=True)
    per_beat = options.fps * 60 / cues["bpm"]
    first, last = options.span or (0, cues["end"])
    frames = list(range(round(first * per_beat), round(last * per_beat)))
    if options.beats:
        frames = sorted(round(beat * per_beat) for beat in options.beats)
    frames = [f for f in frames if not (options.out / f"{f:05d}.jpg").exists()]
    log = options.run_log.read_text(encoding="utf-8").splitlines()
    size = -(-len(frames) // options.jobs)
    jobs = [
        (options.url, str(options.out), options.fps, options.scale, log, frames[i : i + size])
        for i in range(0, len(frames), size or 1)
    ]
    with ProcessPoolExecutor(options.jobs) as pool:
        for problems in pool.map(film, jobs):
            print("done", *problems[:3], sep="\n  ")


if __name__ == "__main__":
    main()
