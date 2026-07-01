# local-question

A fast, **fully local** "ask the computer anything" setup for macOS (Apple Silicon).

Two ways to use it:

- **Type it:** `q what is the latest version of node` → answer streams into your terminal.
- **Say it:** hold **Ctrl + /**, talk, release → your speech is transcribed locally and piped into the same brain, answer pops up in a new terminal window.

Everything runs on your machine — a local [Ollama](https://ollama.com) model does the thinking, [whisper.cpp](https://github.com/ggml-org/whisper.cpp) does the speech-to-text, DuckDuckGo does web search (no API key). **No cloud, no API keys, free.**

The model isn't just a chatbot — it has **three tools** and decides when to use them:

| Tool | What it does | Example |
|------|--------------|---------|
| 🔎 `web_search` | DuckDuckGo search (no key) | "latest version of node" |
| 🌐 `fetch_url` | curls a page/API and reads it | "summarize example.com" |
| 💻 `run_shell` | runs a command on your Mac | "how much disk do I have", "what time is it here" |

Simple questions ("capital of France") answer instantly with no tools; only questions that need fresh or local info trigger one.

---

## 🤖 For the AI installing this

**You are being handed this README to reproduce the author's setup on a new macOS machine.** Work through the steps below in order. Most are copy-paste shell commands. Stop and ask the human only for: (1) the two macOS permission grants (Accessibility + Microphone), which require clicking in System Settings, and (2) picking a model / mic / hotkey if the defaults don't fit. Do **not** invent API keys — this project needs none.

Architecture (what calls what):

```
  q "question"  ───────────────┐
                                ▼
  Ctrl+/ (Hammerspoon)          q.fish ──► q-web/venv/python qweb.py "question"
     │  record mic (ffmpeg)                       │
     │  transcribe (whisper.cpp)                  ├─ ollama.chat(model, tools, stream)
     ▼                                            │     tools: web_search / fetch_url / run_shell
  qheard.fish ─► q (reads /tmp/qtalk.txt) ────────┘     (DuckDuckGo, urllib, subprocess)
```

---

## Requirements

- macOS on Apple Silicon (built/tested on an M3 Max; anything M-series is fine)
- [Homebrew](https://brew.sh)
- ~25 GB free disk for the default model (it's an MoE; runs comfortably on 16 GB+ unified memory)
- Shell: the voice path assumes **fish** is your login shell (the `q` command is a fish function). If you use zsh/bash, see [Other shells](#other-shells).

---

## Install

### 1. Install the tools

```bash
brew install ollama whisper-cpp ffmpeg uv
brew install --cask hammerspoon      # only needed for the Ctrl+/ voice hotkey
```

Start the Ollama server (and have it run on login):

```bash
brew services start ollama
```

### 2. Pull the model

The default is `qwen3.5:35b-a3b` — a Mixture-of-Experts model (~3B active params) that is fast *and* smart, and supports tool-calling. ~23 GB download.

```bash
ollama pull qwen3.5:35b-a3b
```

> Want smaller/faster? `qwen3.5:9b` (6.6 GB) or `qwen3.5:4b` (3.4 GB) also work — just set the same tag in `q-web/qweb.py` (`MODEL = ...`). Any tool-calling Ollama model is fine.

### 3. Download a whisper model (for the voice feature)

```bash
mkdir -p ~/whisper-models
curl -L -o ~/whisper-models/ggml-small.en.bin \
  https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.en.bin
```

`small.en` is a good speed/accuracy balance. `base.en` is faster/less accurate; `medium.en` is slower/more accurate.

### 4. Set up the Python brain (`qweb.py`)

Copy the `q-web/` folder to `~/.config/fish/q-web/` and create an isolated venv:

```bash
mkdir -p ~/.config/fish/q-web
cp q-web/qweb.py q-web/requirements.txt ~/.config/fish/q-web/
uv venv ~/.config/fish/q-web/venv
VIRTUAL_ENV=~/.config/fish/q-web/venv uv pip install -r ~/.config/fish/q-web/requirements.txt
```

Smoke test (should print an answer, streaming):

```bash
~/.config/fish/q-web/venv/bin/python ~/.config/fish/q-web/qweb.py "in one sentence, what is a mitochondria"
```

### 5. Install the `q` and `qheard` commands (fish)

```bash
cp fish/q.fish fish/qheard.fish ~/.config/fish/functions/
```

Open a new terminal, then:

```fish
q what time is it in tokyo
```

> ⚠️ If you already have a `q` defined inside `~/.config/fish/config.fish`, it will **override** the function file. Remove/rename the inline one so the autoloaded `q.fish` wins.

### 6. Install the voice hotkey (Hammerspoon)

The provided `hammerspoon/init.lua` is a complete, standalone config. If you have no Hammerspoon config yet:

```bash
mkdir -p ~/.hammerspoon
cp hammerspoon/init.lua ~/.hammerspoon/init.lua
```

If you **already** have a `~/.hammerspoon/init.lua`, append the contents of this repo's `init.lua` to yours instead of overwriting.

Launch Hammerspoon (`open -a Hammerspoon`), then grant permissions:

- **Accessibility** (required for the hotkey): System Settings → Privacy & Security → **Accessibility** → enable **Hammerspoon**.
- **Microphone**: the first time you hold Ctrl+/, macOS prompts "Hammerspoon wants to use the microphone" → **Allow**.
- **Automation** (to open your terminal): first fire will prompt to let Hammerspoon control iTerm/Terminal → **OK**.

Reload the config (Hammerspoon menubar → **Reload Config**, or press ⌃⌥⌘R). You'll see a "🎙 qtalk ready" popup.

**Use it:** hold **Ctrl + /** → wait for the big red **🔴 TALK NOW** + beep (that's when the mic is genuinely live) → speak → release. The answer opens in a new terminal window.

---

## Configuration — make it yours

| What | Where | Default |
|------|-------|---------|
| **Ollama model** | `q-web/qweb.py` → `MODEL` | `qwen3.5:35b-a3b` |
| **System prompt / tool behavior** | `q-web/qweb.py` → `SYSTEM` | tuned for concise terminal answers |
| **Push-to-talk hotkey** | `hammerspoon/init.lua` → `hs.hotkey.bind({ "ctrl" }, "/", ...)` | Ctrl + / |
| **Microphone** | `hammerspoon/init.lua` → `MIC` | `"MacBook Pro Microphone"` (change to `"Yeti Stereo Microphone"`, etc.) |
| **Whisper model** | `hammerspoon/init.lua` → `MODEL` | `~/whisper-models/ggml-small.en.bin` |
| **Terminal app opened** | `hammerspoon/init.lua` → `launchTerminal()` | iTerm (change `"iTerm"` to `"Terminal"`) |

To list your mic names: `ffmpeg -f avfoundation -list_devices true -i ""`

---

## How it works (a few non-obvious bits)

- **Mic warmup is real.** A cold mic takes ~1–2s to physically power on *before any audio exists* — words spoken in that window are lost. The Hammerspoon config therefore does **not** trust the keypress; it watches ffmpeg's flushed `-progress` output and only shows **🔴 TALK NOW** (+ beep) once audio is actually flowing. Speak after the beep. A 5s watchdog prevents it ever hanging on "opening mic".
- **Streaming.** `qweb.py` streams the model's final answer token-by-token, with a `🤔 thinking` spinner (on stderr) until the first token or tool call.
- **Search backend.** DuckDuckGo via the `ddgs` package = no key, free. If it rate-limits under heavy use, swap `web_search()` for a keyed API (Brave/Tavily) — it's a self-contained function.

---

## ⚠️ Security note: `run_shell`

The model can run shell commands on your machine via the `run_shell` tool (30s timeout each). This is what lets it answer "how much disk do I have" or "what time is it here." It's your own model on your own box, but it **can** run destructive commands if a prompt leads it there. If you don't want that, delete the `run_shell` entry from `TOOLS` and from `DISPATCH` in `q-web/qweb.py`. There are **no** secrets or API keys anywhere in this project.

---

## <a name="other-shells"></a>Other shells (zsh / bash)

`q` and `qheard` are fish functions. To port:
- `q`: a one-liner wrapper — `~/.config/fish/q-web/venv/bin/python ~/.config/fish/q-web/qweb.py "$@"`.
- `qheard`: `q "$(cat /tmp/qtalk.txt)"`.
- In `hammerspoon/init.lua`, `launchTerminal()` runs `qheard`; point it at your shell's equivalent, or make sure your login shell exposes `qheard`.

---

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| `q` runs some other/old command | An inline `function q` in `config.fish` is shadowing it — remove it. |
| Voice says "didn't catch anything" | Mic capture produced nothing → check Hammerspoon has Microphone permission. |
| Sticks on "opening mic" then "mic didn't start" | ffmpeg couldn't open the device → wrong `MIC` name or missing mic permission. |
| Answers are stale/guessed | The model didn't search — it's a judgment call; rephrase to signal you want current info. |
| DuckDuckGo errors under load | Rate-limited — wait, or switch `web_search()` to a keyed API. |
