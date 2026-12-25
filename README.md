# PflegeVoice

Nurses speak a short note in their own language. PflegeVoice writes the German care record, shows it for review, and saves it only after the nurse confirms. The ward manager gets warnings about falls, wounds, vital signs and nutrition.

This is a working prototype. It is **not cleared for real patient data**. See [Before the pilot](#before-the-pilot).

## Start

You need Docker with Compose, about 10 GB of disk and 10 GB of free memory.

```bash
python3 scripts/create_env.py
```

```bash
docker compose up -d --build
```

The first start downloads 5.1 GB of model weights and checks their checksums. Then load the demo, an invented ward with eight residents and seven weeks of records:

```bash
docker compose exec app python -m app.cli seed-demo
```

Open <http://localhost:8000>. The password for every demo account is `demo-pflege-2026`.

| User | Role | App language |
|---|---|---|
| `ayse` | nurse | Turkish |
| `maria` | nurse | Tagalog |
| `omar` | nurse | Arabic |
| `pflege` | nurse | German |
| `leitung` | ward manager | German |

Try: *"Mrs. Weber, wound on left leg cleaned, slight redness, pain 3 out of 10."*

**On phones** the browser allows the microphone only over HTTPS. Point a domain at the server and create the settings with it. The proxy then gets its certificate by itself:

```bash
python3 scripts/create_env.py --domain pflege.example.de
```

`create_env.py` never overwrites an existing `.env`. **Keep a copy of `PV_ENCRYPTION_KEYS`** away from the database backups. Without it the records cannot be read.

## How it works

```
microphone ─► Whisper turbo ─► names removed ─► Gemma 4 + house standards ─► checks ─► nurse confirms ─► PostgreSQL ─► risk module ─► ward manager
               (sherpa-onnx)                     (llama.cpp)                                              + pgvector
```

| Step | What to know | Code |
|---|---|---|
| Speech | Runs on the server. Audio is never stored. Silence is filtered out first, because Whisper invents text for it. | `pipeline/speech.py` |
| Draft | The names of the ward's residents are replaced before the model sees the note. Only matching sections of the house standards are added. | `pipeline/extract.py`, `standards.py` |
| Checks | Rules, not a second model: numbers, left/right, body part, implausible values, wrong person, missing details. Values the report does not support are removed. | `care/checks.py`, `care/complete.py` |
| Review | Drafts are not stored on the server. The text is translated back by a call that never sees the original note. Corrected values are carried over into the German text. | `frontend/src/dictation`, `lib/report.ts` |
| Record | Encrypted. A database trigger blocks changes to confirmed entries; corrections are new versions. | `records.py`, `migrations/` |
| Search | By meaning and across languages, also inside one ward only. | `records.py` |
| Warnings | Advisory only. Every warning shows its reasons and the entries behind it. | `risk/` |
| Pilot report | Measures time per entry, corrections per field and cost. Time saved stays empty until a comparison without PflegeVoice is entered. | `reports.py` |

### Fall risk

There is no pilot data yet, so nothing was trained on invented records. The model is a logistic regression with weights from published studies:

| Factor | Odds ratio used | Source |
|---|---|---|
| Fall in the last 6 months | 3.06 | Deandrea 2013, nursing homes |
| Walking aid | 2.08 | Deandrea 2013 |
| Needs help with mobility | 2.08 | Deandrea 2013 (moderate disability) |
| Sedatives | 1.90 | Heinzmann 2024, **hospitals** |
| Disorientation | 1.30 | Ferrara 2025 (a hazard ratio) |
| Dizziness, unsteady gait | 1.5 each | **assumption**, Shao 2023 reports a weak to moderate link |
| Restlessness | 1.5 | **assumption** |

The base rate of 5 % in 30 days and the alert thresholds of 20 % and 40 % are assumptions. The factors overlap, so the result is a ranking aid, not a measured probability. Once the pilot has recorded at least 30 falls, the weights can be adapted to the facility's own data:

```bash
docker compose exec app python -m app.cli train-fall-model --output /tmp/fall_model.json
```

```bash
docker compose cp app:/tmp/fall_model.json models/fall_model.json
```

The new model is used only after someone has reviewed it and set `PV_FALL_MODEL_PATH=/models/fall_model.json` in `.env`.

## Operation

```bash
docker compose exec app python -m app.cli --help
```

- **Real facility:** `add-facility`, `add-user`, `add-resident`. The risk module is off for new facilities until you run `risk-module on`.
- **Daily job:** the `maintenance` service updates warnings that depend on time and indexes entries again if that failed.
- **Another model:** set `PV_LLM_BASE_URL`, `PV_LLM_MODEL` and `PV_LLM_API_KEY` in `.env`. Any server with the OpenAI protocol and JSON schemas works. If it is a provider, notes leave your server, so it needs a data processing contract. Switch off hidden reasoning, and run the model tests.
- **Smaller model:** `PV_LLM_SIZE=e2b` is faster and less accurate. It was not tested.
- **Cost:** `PV_COST_PER_AUDIO_MINUTE` and `PV_COST_PER_MILLION_TOKENS` in `.env` make the pilot report show money.
- **New encryption key:** put it in front of the old one in `.env`, separated by a comma.
- **After changing `.env`:** run `docker compose up -d`.

### Speed

Measured on 4 CPU cores without a GPU: 3 to 5 s for speech and 8 to 25 s for the draft, about 30 s for the first draft after a start. One draft is written at a time, so nurses on a busy ward would queue. Plan a GPU for the pilot.

## Development

```bash
docker run -d --name pv-dev-db -p 127.0.0.1:5433:5432 -e POSTGRES_USER=pflegevoice -e POSTGRES_PASSWORD=pflegevoice pgvector/pgvector:pg17
```

```bash
cd backend && uv sync && uv run pytest && uv run mypy app && uv run ruff check
```

```bash
cd frontend && npm ci && npm test && npm run lint && npm run build
```

`uv run pytest -m models` runs real sentences in five languages through the real language model. It takes one to two minutes. Run it after every change of model or prompt. It needs a model server on port 8081:

```bash
docker compose run --rm -d -p 127.0.0.1:8081:8080 llm
```

## Before the pilot

**Legal**
- The risk module may count as a medical device and as high-risk AI under the EU AI Act. It needs a legal review first, which is why it is off by default.
- Data protection impact assessment, contracts, retention periods and works council are open.

**Clinical**
- A physician must review the limits for vital signs in `risk/vitals.py`.
- Nobody has measured how accurate the records are with real nurses, accents and background noise. The tests used computer voices.
- **Spoken Tagalog was never tested**, because no test voice was available. Typed Tagalog was.

**Care software**
- There is no export or interface yet.

**Language**
- Warnings are written in German only, also when the manager uses the app in English.
- A native speaker with care experience must check the Turkish, Arabic and Tagalog texts in `frontend/src/lib/i18n.tsx` and `care/catalogue.py`.

**Security**
- The app encrypts names, birth dates, notes, records and warnings. Search vectors, room numbers, times and staff names are not encrypted. Use an encrypted disk.
- Removing names is best effort. Rare spellings and names of relatives can get through to the language model.
- There has been no external security test, and there is no single sign-on or second factor.
