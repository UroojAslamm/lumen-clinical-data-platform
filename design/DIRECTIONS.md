# Three directions for the LUMEN web app

The laptop has a small integrated graphics chip, so every idea was judged on two things: has anyone seen this in a
data pipeline project, and can it run smoothly with cheap shaders.

## A. The Cell

```
      . - ~ ~ - .
   .'   membrane   '.        question = a molecule that docks on the membrane
  /   ( nucleus: )   \       answer   = the membrane opens and a light comes out
 |    ( the data )    |      refusal  = the membrane freezes
  \                  /       attack   = a virus that antibodies surround
   ' . _      _ . '
```

One living cell floats in white light. Strong for privacy (a membrane decides what may leave), weak for the pipeline:
there is no journey and no order of steps.

## B. The Drop

```
   o  o            question typed into the surface
  ( ~~~~ )  ->  (~~)   (~)        one drop of liquid glass splits into cohort drops
   '----'        382    215
```

A single drop of liquid glass that splits, merges and refracts the text behind it. Beautiful, but real liquid glass
needs ray marching on the whole screen, which this chip cannot do smoothly. It also explains little.

## C. Inside the vessel (chosen)

```
        __________________________________________
  -->  (  you are here  o  o   )|(   o o o    ===>        scroll = blood flow
        ------------------------------------------
        intake     valve     white light     chamber     defence     release
```

*Lumen* means two things: the open space inside a blood vessel, and a unit of light. So the visitor does not look at a
glass vessel. The visitor is **inside** it, one pearl among thousands, and scrolling is the heartbeat that carries
everyone forward. The wall is living glass: it breathes, bends light and reacts.

| Chapter | What happens | What is real |
|---|---|---|
| 1. Intake | Four coloured streams join around you: patients, conditions, medications, lab results | Rows read per file |
| 2. Valve | A heart valve of glass leaflets opens and closes. Bad pearls turn coral and are pushed into a side vessel | Rows removed, repaired and flagged per rule |
| 3. White light | The wall glows. Every pearl loses its colour until all are the same, yours too | Pseudonyms, shifted dates, leak scan result |
| 4. Chamber | The vessel widens into a round chamber. The pearls stop, turn, and regroup into one ring per cohort step | The question, the answer, the waterfall, the stability report |
| 5. Defence | You drop a bad input into the flow. White cells find it, surround it and dissolve it | The real validation code answers, with rule and reason |
| 6. Frost | Ask something that could expose a person. Ice grows from the edges across the whole screen until nothing can be read | The real guard refuses. No number is sent to the browser |

Pearls are illustrative. They never stand for a patient, and the page says so.

Why it wins: the metaphor carries every part of the task, from intake to refusal, and the story has one direction.
Why it can run: pearls are drawn as flat points shaded like spheres, their movement is calculated on the graphics chip,
and the wall is one tube with one shader. No ray marching and no heavy glass passes.

# Look and rules

- Bright only: porcelain `#FBF8F2`, ivory `#F3EEE3`, sage `#8FAE9B`, clinical teal `#0F6B66`, ink `#17302E`. Coral `#E4664F` only for danger. No neon, no dark mode.
- Headings in Fraunces, text and data in Instrument Sans. Both are local files.
- The text is always real HTML above the canvas, so the page works without WebGL, with a keyboard and with a screen reader.
- Reduced motion: no flight. Each chapter is a still picture, and changes fade.
