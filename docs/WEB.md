# Web app: structure and interfaces

Design: `design/DIRECTIONS.md`, direction C. No build step, no network access, no inline scripts except the import map.

| File | Responsibility |
|---|---|
| `web/index.html` | All text and controls as real HTML, in six chapters (`<section data-chapter="intake">` and so on). Each chapter has beats: one message on one screen. Details are in `<dialog class="sheet">` |
| `web/style.css` | Look, layout, reduced motion, phone layout |
| `web/js/client.js` | The only module that fetches data |
| `web/js/chapters.js` | Fills the chapters with data and handles the controls |
| `web/js/sequence.js` | Plays the way to the answer, filter by filter. A key or a click skips it |
| `web/js/frost.js` | The ice that covers the screen when a query is refused (2D canvas, works without WebGL) |
| `web/js/main.js` | Starts everything, connects scroll position, beats and scene, and lets the text react to the pointer |
| `web/scene/` | The three.js scene. It knows nothing about the API |

## Scene

```js
import { createScene } from "../scene/scene.js";

const scene = createScene(canvas, { reducedMotion });   // null if WebGL is missing
scene.setProgress(p);          // 0 to 6, the chapter number plus the position inside it; the scene smooths it
scene.setRejected(share);      // 0 to 1, share of pearls that the valve pushes out; at least a few are always shown
scene.setCohorts(steps);       // [{ share: 0.108 }, { share: null }]; null means hidden, drawn as a frosted ring
                               // share: 0 draws only the thread; dense: true draws one closely filled ring
scene.attack(outcome);         // "blocked" | "removed" | "repaired" | "flagged" | "refused"; resolves when finished
scene.setFrost(amount);        // 0 to 1, whitens and slows the scene while the screen is frozen
scene.dispose();
```

Chapters: 0 intake, 1 valve, 2 light, 3 chamber, 4 defence, 5 frost and closing.
The scene lowers its own resolution and pearl count when frames take longer than 20 ms, and it stops drawing when the
tab is hidden.

Four glass rings with the names of the stages stand along the vessel (`web/scene/checkpoints.js`).

The scene follows the pointer by itself. Pearls slip aside and light up, the wall gives way, the rings lean, and the
camera moves like a head, so near things shift more than far ones. A fast scroll widens the view and draws the pearls
out. With reduced motion all of this is off. The button in the corner overrides the system setting.

`createScene()` is asynchronous: the shaders are prepared in the background. Until it is ready, `web/first.jpg` stands in
for it, and `sceneWhenReady()` in `main.js` keeps the last value of each setting. `web/vendor/three.module.js` is three.js
r188 with only the parts in use: a file that re-exports the names the scene imports, built with
`esbuild entry.js --bundle --minify --format=esm --legal-comments=inline`. A new import from "three" needs a new build.

## Client

```js
import { client } from "./client.js";

await client.report();         // contents of report.json
await client.options();        // { diagnoses: [{code, name}], drugs: [{name}], labs: [{code, name}] }
await client.count(query);     // { status: "answered", count } | { status: "refused", rule, message }
await client.attacks();        // [{ name, title, description }]
await client.runAttack(name);  // { input, outcome, rule, reason }
client.mode;                   // "live" or "static"
```

`<html data-mode="static">` switches the client to recorded files in `demo/`, for GitHub Pages. The page then shows a
clear label, and only the recorded questions can be asked. `python tools/make_demo.py` records them and copies the app
to `docs/app/`. Run it again after every change in `web/`; a test compares the two folders.

## Rules

- The four stages have the same names in the menu and on the vessel: Intake, Cleanse, Pseudonymize, Release. The third
  one is pseudonymization, and the page says so.
- The page always says whether it is the live application or a recorded copy.
- The answer keeps one place and one size. Scrolling shows it finished; only asking plays the way to it.
- An attack ends in a glass bubble: held, dissolved, healed or frozen, depending on its result.
- One message per screen, in words that a first-time visitor understands. Details open on demand.
- Every number comes from the client. The page holds no result, and a refused answer never contains a number.
- Pearls are illustrative and never stand for a patient. The page says so.
- Hidden steps are shown as hidden, with the reason.
- Everything works with the keyboard, without WebGL and with reduced motion.
