# Caregiver AI Dashboard

A medication board for a family caregiver, kept up to date by a language model.

The caregiver types what changed in plain words ("Urgent care gave him Bactrim DS twice a day for 7 days"). The model re-checks every medicine against every other one and against the patient's conditions, kidney function, age and allergies, then rebuilds the board:

- **Daily pill schedule** (morning, midday, evening, bedtime, as needed)
- **Medicine list** with a status for each: active, new, changed, ask doctor, stopped
- **Needs attention**: alerts ranked by severity, each with a reason and what to do
- **Keep an eye on**: what to monitor and when
- **Ask at the next visit**: questions for the doctor or pharmacist
- **Care log**: what the caregiver reported and what the board concluded

The board fills in live while the model is still writing, and the status bar streams the model's reasoning and shows real token counts and speed.

The patient in this repo (Ernesto R. Santos, 79) is **synthetic**. The board is a demo of what a model can do, **not medical advice**. The model is told never to stop or change a prescription; it marks a medicine "ask doctor" and says why.

![Desktop view](docs/screenshot-desktop.png)

## Demo video

[`docs/demo.mp4`](docs/demo.mp4) (1920×1080, 1 min 43 s). Two updates were typed into the board:

1. "Dr. Romero found atrial fibrillation and started warfarin 5 mg every evening. Dad also takes ibuprofen most days for his knee."
2. "Urgent care gave him Bactrim DS, one tablet twice a day for 7 days, for a urinary infection."

On the second update the model flagged Bactrim with warfarin (INR and bleeding), Bactrim with lisinopril and his kidney disease (potassium), and ibuprofen and aspirin on top of warfarin. Typing and results play in real time. The model's thinking (27–32×) and writing (4–5×) are sped up, with an on-screen caption saying so.

The demo used **Ling Sante 3.1 Flash** through pre-release API access. Real numbers from the run:

| Update | Tokens in | Tokens out | Speed | Total time |
|---|---|---|---|---|
| Warfarin + ibuprofen | 1,246 | 7,767 | 26.9 tok/s | 4 m 48 s |
| Bactrim | 2,339 | 10,455 | 31.1 tok/s | 5 m 36 s |

The model's full answers are in [`fixtures/`](fixtures/).

## Run it

There are no dependencies beyond the Python 3 standard library. The board works with any OpenAI-compatible chat endpoint (a hosted API, vLLM, SGLang, llama.cpp, TabbyAPI…). Use a model that can follow a JSON format; a reasoning model works best.

```bash
export LING_BASE_URL=https://your-endpoint/v1
export LING_API_KEY=...                # optional for local servers
export LING_MODEL=lingsante-3.1-flash
export HW_LABEL="Pre-release API access"   # shown in the header
python3 app/server.py                  # http://127.0.0.1:8766
```

| Variable | Default | Meaning |
|---|---|---|
| `LING_BASE_URL` | `http://127.0.0.1:8000/v1` | OpenAI-compatible base URL |
| `LING_API_KEY` | `none` | Bearer token, kept on the server and never sent to the page |
| `LING_MODEL` | `lingsante-3.1-flash` | Model ID |
| `HW_LABEL` | empty | Label in the header (where the model runs) |
| `PORT` | `8766` | Port; the server binds to 127.0.0.1 |
| `MAX_TOKENS` | `24000` | Output cap per update, reasoning included |

The server binds to localhost only. To open it from another device, use an SSH tunnel, or Tailscale (`tailscale serve --bg --https=8443 http://127.0.0.1:8766`).

### Use your own patient

Edit [`app/patient.json`](app/patient.json): patient facts, conditions, labs, allergies, medicines and the starting care log. The page keeps its state in the browser (localStorage). **Reset board** in the care log returns it to `patient.json`.

## How it works

- `app/server.py` serves the page and relays one chat call per update. It streams server-sent events: reasoning text, answer text, then usage and timing.
- The model answers with one JSON object (headline, medications, alerts, monitoring, questions, care-log entry). The exact format is in the system prompt in `server.py`.
- **No tool calling is needed.** The page parses the JSON as it streams, so the board updates live.
- **A failed or cut-off answer never changes the board.** The update is marked "not applied" in the care log, and the error is shown.
- **The model can't make a medicine vanish.** A medicine it leaves out stays on the list, marked "ask doctor".
- **Free-form answers are mapped safely.** Times, statuses and severities in other wording are mapped onto the board's values. Anything unrecognised goes to "as needed" or "low" rather than being dropped.
- **Model text can't run in the page.** Everything the model writes is HTML-escaped.

## Layout

- **Desktop:** three columns (input and care log, schedule and medicines, alerts).
- **Phones and tablets (under 1280 px):** a single scrolling page ordered for a caregiver: input, headline, alerts, schedule, medicine cards, monitoring, questions, log.
- **No panel ever scrolls on its own.**

![Phone view](docs/screenshot-phone.png)

## Tools

These need Playwright and Chrome (`pip install playwright && playwright install chrome`). `edit_dash.py` also needs ffmpeg.

| Script | What it does |
|---|---|
| `tools/probe.py <server> [names]` | Adversarial probe: sends tricky updates and checks the JSON format. The updates are a prompt injection, a vague "pink pill", a self-stopped medicine, a non-medicine event, a dose change and a Spanish message. It checks that no medicine is dropped and that every time, status and severity is valid. |
| `tools/qa.py <server> <broken-server> <out>` | Browser QA: parser unit checks, the failure path (the board must stay unchanged), an attempt to run code typed into the page, persistence, reset and phone overflow. |
| `tools/qa_mobile.py <server> <out>` | Fills the board from a fixture, then checks 6–8 screen sizes for sideways overflow, panels that scroll on their own, small tap targets and tiny text. It saves screenshots. |
| `tools/rec_dash.py <server> <outdir>` | Records a 1920×1080 video of real updates being typed and answered, with a scroll tour of the result. |
| `tools/edit_dash.py <outdir> <out.mp4>` | Cuts the recording. Typing and results stay in real time; thinking and writing are sped up, with captions that say so. |

## License

The code is MIT; see [LICENSE](LICENSE). The bundled fonts (Fraunces, Instrument Sans, JetBrains Mono) are under the SIL Open Font License 1.1.
