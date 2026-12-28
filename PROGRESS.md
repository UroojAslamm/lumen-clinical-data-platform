# Progress

Read this first after any interruption. Do not restart finished work.

Deadline: 28 December 2026, 5:30 PM Dubai time. Everything must be ready by 12:00 PM Dubai time that day.

## Done

- **Phases 1 to 3**: `pipeline/`, `privacy/`, `api/`, `queries/`, `verify/`, `redteam/`, `run.py`. Audited and fixed.
- **Phase 4, web app**: rebuilt after the entrant's review, with one message per screen and 3D that reacts to scrolling
  and pointing. Checked with all attacks, refusals, keyboard, reduced motion and no WebGL, on laptop, tablet and phone. Not checked: frame times on a real graphics chip.
- **Phase 5, submission package**: `README.md`, `docs/proposal.pdf`, `docs/DEMO_SCRIPT.md`, the static demo
  `docs/app/` (the public link opens it) and the video `docs/lumen-demo.mp4` on `docs/video.html`.
- The code runs on Linux and Windows. On Linux all tests pass, and the full run gives the same row counts and answer.

## Left for the entrant

- After every push to `main`: update the live server at lumen.uroojaslam.me. GitHub Pages updates itself.
- Open the live app once on the laptop and scroll through it.
- Submit the form. `SUBMIT.md` and `docs/FINALS_PREP.md` are git-ignored and were sent as files.

## Making the public files again

```
python tools/make_demo.py        # static demo, after any change in web/, the pipeline or the attacks
python tools/make_proposal.py    # proposal.pdf from tools/proposal.html

# The film: save the output of a run, start the app, then draw the frames (slow), compose the sound, join both.
# score.py also needs numpy and scipy. tools/film/cues.json holds the timing of picture and sound.
python run.py --data <folder> > run.txt
python tools/film/record.py frames --run-log run.txt
python tools/film/score.py score.wav
ffmpeg -framerate 30 -i frames/%05d.jpg -i score.wav -c:v libx264 -preset slow -crf 25 -maxrate 3000k -bufsize 7000k -pix_fmt yuv420p -c:a aac -b:a 224k -shortest -movflags +faststart docs/lumen-demo.mp4
```

## Rules that stay in force

- Only the given data and test data created from it. No invented patients.
- Never commit data, keys, outputs or patient rows. Never write the expected answer or a patient ID into code or tests.
- The guard hides two stability variants. Never write their numbers in a public file.
- No force-push. Do not touch other repositories. The entrant submits the form.
- No further questions to the entrant: choose the safest option and record it in `DECISIONS.md`.

## Moving to another computer or a cloud session

Not in git, and not needed from the laptop: `data/`, `out/`, `.lumen/secret.key`, `.venv/`. Create them again:

```
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt && playwright install chromium
mkdir -p data && curl -L -c cookies.txt -b cookies.txt -A "Mozilla/5.0" -o data/data.zip "<link from the problem PDF>&download=1"
unzip data/data.zip -d data && rm cookies.txt
python run.py --data data/coherent-clinical-data-csv
```

- The zip has 44,870,871 bytes. Lines including headers: conditions 35,875, medications 371,211, observations 1,480,410,
  patients 3,540.
- A new key gives new pseudonyms and an empty guard history. The answer stays the same.
- If the organisers' link is blocked, the same four files are in the public Coherent Data Set bucket:
  `https://synthea-open-data.s3.amazonaws.com/coherent/unzipped/csv/<file>.csv`.
- A cloud machine has no graphics chip, so its frame times say nothing about real speed.
- The problem PDF and the entrant's build plan are not in the repository. Ask for them only if they are missing.

## Commands

On Windows use `.venv\Scripts\python.exe` instead of `python`.

```
python run.py --data data/coherent-clinical-data-csv
python run.py serve
python run.py query queries/examples/type_2_diabetes.yaml
python run.py redteam
python -m pytest
ruff check . && ruff format --check .
```

- Test the web app on a copy of `out/` (`run.py serve --out <copy>`), so experiments do not fill the real guard history.
- DuckDB 2.0 relations have no `fetchone()`. Use `connection.execute(...).fetchone()`.
