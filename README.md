# 🎙️ Voice Sales Agent

A real-time **multi-agent voice sales assistant** built with **LiveKit Agents**, **Google Gemini**, **Deepgram** (STT) and **Cartesia** (TTS).

Four specialists — **Sales**, **Technical**, **Pricing** and **Escalation** — talk to the caller, hand the call to each other when needed, and share everything learned about the customer across every handoff. 🧠

---

## ✨ Features

- 🗣️ **Real-time voice** — Deepgram STT → Gemini LLM → Cartesia TTS, orchestrated by LiveKit Agents.
- 🤝 **4 specialist agents** with seamless handoffs:
  - 💼 **Sales** — discovers needs and recommends a plan
  - 🛠️ **Technical** — answers technical questions from the FAQ
  - 💰 **Pricing** — quotes exact plans and prices through tools
  - 🚨 **Escalation** — handles discounts, billing, legal, refunds and human callback requests
- 🧠 **Shared customer memory** — name, company, needs, budget, team size and product interest are saved once and available to every agent.
- 🛡️ **Grounded answers** — prices come only from `products.json` via tools; unknown questions must answer *"I don't have that information"*.
- 🧪 **Production guard** — refuses to start with sample context data when `AGENT_ENV=production`.
- ✅ **Unit tests** — offline pytest suite (no API keys needed).
- 🐳 **Docker-ready** — model files downloaded at build time, runs as non-root.

---

## 🏗️ How Handoffs Work

```
                 Caller 🎧
                    │
                    ▼
          ┌───────────────────┐
          │  💼 Sales Agent   │◀──────────────┐
          └───┬───────┬───┬───┘               │
   technical  │       │   │ escalation        │ sales
              ▼       ▼   ▼                   │
     ┌─────────┐ ┌─────────┐ ┌────────────┐   │
     │ 🛠️ Tech │ │ 💰 Price│ │ 🚨 Escalate│───┘
     └─────────┘ └─────────┘ └────────────┘
          │           │            │
          └───────────┴────────────┘
           🔁 full chat history + shared
              CustomerState.userdata
```

1. 💬 **Conversation** — the new agent receives the full chat history.
2. 🧠 **Facts** — `save_customer_info` stores details in `session.userdata`; they are written into the next agent's instructions automatically.
3. 📝 **End of call** — saved details are logged (and a transcript is stored if `SAVE_TRANSCRIPTS=1`).

---

## 📂 Project Structure

```text
multi_voice_agent/
├── agent.py               # 🎙️ LiveKit voice agent, 4 agents & handoffs
├── config.py              # ⚙️ Env-based settings
├── knowledge.py           # 📚 Loads context/, pricing helpers
├── state.py               # 🧠 CustomerState shared across handoffs
├── prompts.py             # 💬 Prompts for every agent
├── context/               # 🏢 YOUR company knowledge (replace samples!)
│   ├── company_overview.md
│   ├── technical_faq.md
│   ├── sales_policies.md
│   └── products.json      # 💲 Exact prices (read through tools)
├── tests/                 # 🧪 Offline pytest suite
├── transcripts/           # 📝 Saved call transcripts (optional)
├── Dockerfile             # 🐳 Production image
├── .dockerignore          # 🚫 Keeps .env and caches out of the image
├── .env.example           # 📝 Environment template
├── .gitignore
├── pytest.ini
├── requirements.txt
├── requirements-dev.txt   # 🧪 runtime + pytest
├── LICENSE
└── README.md
```

---

## 🚀 Getting Started

### ✅ Prerequisites

- Python 3.12+
- API keys: LiveKit, Google Gemini, Deepgram, Cartesia
  - LiveKit keys are only needed for `dev` / `start` (not `console`)

### 1️⃣ Set up

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1     # Windows
# source .venv/bin/activate    # macOS / Linux

pip install -r requirements.txt        # app only
# pip install -r requirements-dev.txt  # app + tests
```

### 2️⃣ Configure keys

```powershell
copy .env.example .env     # Windows
# cp .env.example .env     # macOS / Linux
```

Fill in `.env`:

```env
LIVEKIT_URL=wss://your-project.livekit.cloud
LIVEKIT_API_KEY=...
LIVEKIT_API_SECRET=...
GOOGLE_API_KEY=...
DEEPGRAM_API_KEY=...
CARTESIA_API_KEY=...
```

> ⚠️ Never commit `.env` — it is already in `.gitignore` and `.dockerignore`.

### 3️⃣ Replace the sample company data (important)

Everything in `context/` is marked `SAMPLE_CONTENT`. Replace it with your real information and delete the marker lines (and `"_sample"` in `products.json`).

- 💲 Prices live **only** in `products.json`; agents read them through tools.
- 📏 Keep `.md` files short — everything is sent on every turn (`MAX_CONTEXT_CHARS`, default 12000).
- 🚫 With `AGENT_ENV=production` the agent refuses to start while sample data remains.

Supported knowledge files in `context/`: `.md`, `.txt`, `.csv`, `.json` (other types are ignored and reported at startup).

---

## ▶️ Run

```powershell
python agent.py console      # 💻 talk in the terminal (works without LiveKit keys)
python agent.py dev          # 🛠️ connect to LiveKit, auto-reload
python agent.py start        # 🚀 production mode
python agent.py download-files  # 📥 pre-download VAD/model files
```

🧪 Tests:

```powershell
python -m pytest
```

🐳 Docker:

```powershell
docker build -t voice-sales-agent .
docker run --env-file .env -p 7880:7880 voice-sales-agent
```

> ℹ️ The image sets `AGENT_ENV=production`, so the container **will not start** until sample data is removed from `context/` and real keys are provided at runtime.

---

## ⚙️ Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `AGENT_ENV` | `development` | `production` blocks sample context data |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Gemini model ID (verify it exists for your key) |
| `GEMINI_THINKING_LEVEL` | `low` | Set empty (`GEMINI_THINKING_LEVEL=`) if unsupported |
| `GEMINI_MAX_OUTPUT_TOKENS` | `500` | Reply length cap |
| `DEEPGRAM_MODEL` | `nova-3` | Speech-to-text model |
| `DEEPGRAM_LANGUAGE` | `en` | STT language |
| `CARTESIA_VOICE` | — | Cartesia voice ID |
| `MAX_CONTEXT_CHARS` | `12000` | Cap on context pasted into prompts |
| `PREEMPTIVE_TTS` | `0` | `1` enables preemptive TTS |
| `ENDPOINTING_MIN_DELAY` | `0.5` | Turn endpointing min delay (s) |
| `ENABLE_NOISE_CANCELLATION` | `0` | `1` enables LiveKit BVC (needs extra plugin) |
| `SAVE_TRANSCRIPTS` | `0` | `1` saves call transcripts as JSON |

---

## 🧪 Production Checklist

- [ ] Real data in `context/` with all `SAMPLE_CONTENT` markers removed
- [ ] `AGENT_ENV=production`
- [ ] Test a full `console` call: greeting, handoff to pricing, unknown question → *"I don't have that information"*
- [ ] Confirm `GEMINI_MODEL` exists for your key (if it rejects `thinking_config`, set `GEMINI_THINKING_LEVEL=` empty)
- [ ] Optional: `ENABLE_NOISE_CANCELLATION=1` (needs LiveKit Cloud + `livekit-plugins-noise-cancellation`)
- [ ] Optional: `SAVE_TRANSCRIPTS=1` only if your privacy policy and caller consent allow storing calls
- [ ] Docker: `docker build -t voice-sales-agent .`

---

## 🛡️ Notes & Limitations

- Customer facts and optional transcripts contain personal data — handle retention and consent per your privacy policy.
- Agents only answer from `context/` and tool results; update `context/` to teach them new information.
- Check that your `GEMINI_MODEL` supports the `thinking_config` option, or disable it via env.

---

## ⚖️ License

MIT — see [LICENSE](LICENSE).
