# Demo script: three minutes

The answer first, then the attacks. Every number below comes from the given files.

**Before you start:** run the pipeline once and open the web app, so nothing has to load. Use the Python from `.venv`.
Have a second terminal ready. The live run writes to its own folder, `out/demo`, so it cannot disturb the open app. If anything fails, play the video from the public page.

| Time | Show | Say |
|---|---|---|
| 0:00 | Web app, opening screen. Move the mouse through the pearls | "This is LUMEN. Ask thousands of medical records a question. Get the answer. Never see a person." |
| 0:10 | Terminal: `python run.py --data data/coherent-clinical-data-csv --out out/demo` | "One command. It reads 1.9 million rows, cleans them, hides the identities and checks itself. While it runs, let me show you the answer." |
| 0:25 | Web app, press **Ask** in the top bar, then **Ask the data** | "The research question is one sentence. The answer is 66 patients. The raw files, the cleaned data and the date-shifted release all give the same patients." |
| 0:45 | The strip under the answer | "382 people have type 2 diabetes. 215 of them were prescribed metformin, all as adults. 66 had a high HbA1c on a later day." |
| 0:55 | Press **Why trust this number?** | "Does the answer depend on our choices? Two variants are the same. Two are hidden, because they are so close to 66 that the difference would point to a few people." |
| 1:15 | Press **Attack** in the top bar. Drag **Impossible HbA1c value** into the vessel | "Now try to break it. An HbA1c of 570 is blocked, with the rule and the reason. This is the real validation code, not an animation." |
| 1:30 | Press **SQL hidden in a result** | "A command hidden in a result is kept as text. It never runs." |
| 1:40 | Press **Two questions, one subtraction** | "Two allowed questions can expose a person when you subtract them. The guard remembers earlier answers, so it refuses." |
| 1:55 | Press **Protect** in the top bar, then **Ask about too few people** | "If a question is about too few people, the screen freezes. The number is not hidden. It was never sent." |
| 2:10 | Press **Clean**, then **See every rule** | "Nothing disappears in silence. Every removed, repaired or flagged row is in the log, and for each file the rows add up." |
| 2:25 | Terminal: the finished run | "The run is done: every check passed, and the same 66." |
| 2:35 | Press **Hide** | "This data is pseudonymized, not anonymous. So researchers get counts, never records. And three answers combined with care could still be a risk. We say so, and we wrote down how to fix it." |
| 2:55 | Opening screen | "LUMEN. Thank you." |

## If they ask for a live change

Edit a copy of a file in `queries/examples/`, then run it. The guard also applies here.

```
python run.py query queries/examples/type_2_diabetes.yaml
python run.py redteam
```

The first command gives 382. The second runs 17 attacks, and none gets through.

## The video

`docs/lumen-demo.mp4` is a trailer of two minutes with music, sound effects and captions. Play it with the sound on. The
web app, the numbers, the verdicts and the terminal output are real. The camera, the titles and the colours are added.
It was drawn frame by frame, so its smoothness says nothing about speed, and the waiting time of the run is cut.
