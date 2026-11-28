# Caregiver AI Dashboard

![Caregiver AI Dashboard: desktop view after two updates](docs/screenshot-desktop.png)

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

## Recommended models

The dashboard works with any OpenAI-compatible model (see [Use another LLM](#use-another-llm)). The preferred models are the **Ling Sante 3.1** medical models from inclusionAI:

| Model | Original weights | Quantized for one machine (REXL3, by vcruz305) |
|---|---|---|
| **Ling Sante 3.1 Flash** (recommended) | [inclusionAI/LingSante-3.1-flash](https://huggingface.co/inclusionAI/LingSante-3.1-flash) | [vcruz305/LingSante-3.1-Flash-REXL3-SAGE-1.51bpw](https://huggingface.co/vcruz305/LingSante-3.1-Flash-REXL3-SAGE-1.51bpw): 1.51 bpw, about 106 GiB, fits one 128 GB unified-memory machine |
| **Ling Sante 3.1 Air VL** | [inclusionAI/LingSante-3.1-air-VL](https://huggingface.co/inclusionAI/LingSante-3.1-air-VL) | [vcruz305/LingSante-3.1-Air-VL-REXL3-SAGE-5.12bpw](https://huggingface.co/vcruz305/LingSante-3.1-Air-VL-REXL3-SAGE-5.12bpw): 5.12 bpw, about 74 GiB, fits one 96 GB GPU or a 128 GB unified-memory machine |

Flash is the stronger reasoner. It was used for the demo video and the tests in this repo. Air VL is smaller and faster, and it's a vision model too. Serve either one behind any OpenAI-compatible server, then point the dashboard at it.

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

There are no dependencies beyond the Python 3 standard library.

```bash
python3 app/server.py          # then open http://127.0.0.1:8766
```

Click the model badge in the top-right corner (it opens on its own the first time) and enter an endpoint. That's all. To set a default endpoint on the server instead, so nobody has to type it:

```bash
export LING_BASE_URL=https://your-endpoint/v1
export LING_API_KEY=...                # optional for local servers
export LING_MODEL=lingsante-3.1-flash
export HW_LABEL="Pre-release API access"   # shown in the header
python3 app/server.py                  # http://127.0.0.1:8766
```

| Variable | Default | Meaning |
|---|---|---|
| `LING_BASE_URL` (or `OPENAI_BASE_URL`) | none | OpenAI-compatible base URL |
| `LING_API_KEY` (or `OPENAI_API_KEY`) | none | Bearer token, kept on the server and never sent to the page |
| `LING_MODEL` (or `OPENAI_MODEL`) | `lingsante-3.1-flash` | Model ID |
| `HW_LABEL` | empty | Label in the header (where the model runs) |
| `ALLOW_CLIENT_ENDPOINT` | `1` | Set to `0` to ignore endpoints entered in the page and always use the server default |
| `PORT` | `8766` | Port; the server binds to 127.0.0.1 |
| `MAX_TOKENS` | `24000` | Output cap per update, reasoning included |

The server binds to localhost only. To open it from another device, use an SSH tunnel, or Tailscale (`tailscale serve --bg --https=8443 http://127.0.0.1:8766`).

## Use another LLM

Any model behind an OpenAI-compatible `/v1/chat/completions` endpoint works. Hosted APIs, vLLM, SGLang, TabbyAPI, llama.cpp `llama-server`, Ollama, LM Studio and OpenRouter all qualify.

1. Click the model badge in the top-right corner.
2. **Base URL:** the endpoint's `/v1` address. Presets fill in the usual local ports: vLLM/SGLang `:8000`, Ollama `:11434`, LM Studio `:1234`, llama.cpp `:8080`, and OpenRouter.
3. **API key:** if the endpoint needs one. Local servers usually don't.
4. **Model:** type the model ID, or press **Load models** to pick from the endpoint's list.
5. **Header label** (optional): for example "Running locally on my GPU".
6. Press **Save**. Settings stay in your browser. **Use server default** clears them.

Notes:

- **The call is relayed through the dashboard server.** Your browser sends the endpoint and key to `app/server.py`, which makes the call, so there are no browser CORS problems. It also means `localhost` in the Base URL means the machine running `server.py`.
- **Reasoning display:** reasoning from `reasoning_content`/`reasoning` fields, or from `<think>…</think>` inside the answer, is shown in the status bar and kept out of the board.
- **Model choice:** the model must reply with one JSON object in the format set by the system prompt. Reasoning models of about 30B parameters and up do this reliably. Small models may give answers that can't be parsed; the board then shows "Not applied" and changes nothing.
- **Shared servers:** if you run the server for others, set `ALLOW_CLIENT_ENDPOINT=0` so it only calls the endpoint you configured.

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
| `tools/qa_settings.py <server> <fake-endpoint> <out>` | Settings QA against `tools/fake_openai.py`: a bad URL is rejected, a wrong key shows an error, models load, settings are saved, the board updates through the custom endpoint, and `<think>` tags stay out of the board. |
| `tools/fake_openai.py <port> <fixture>` | A tiny fake OpenAI-compatible server for offline tests. It streams `<think>` reasoning and a fixture answer. |
| `tools/rec_dash.py <server> <outdir>` | Records a 1920×1080 video of real updates being typed and answered, with a scroll tour of the result. |
| `tools/edit_dash.py <outdir> <out.mp4>` | Cuts the recording. Typing and results stay in real time; thinking and writing are sped up, with captions that say so. |

## License

The code is MIT; see [LICENSE](LICENSE). The bundled fonts (Fraunces, Instrument Sans, JetBrains Mono) are under the SIL Open Font License 1.1.
