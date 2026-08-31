# How to run Nimbus Support — daily checklist

## Fastest path — 3 steps

1. **Start Ollama** (tray icon or `ollama serve`)
2. **Open project in VS Code**
3. **Press F5 → "Run app (backend + frontend)"** → browser opens at http://localhost:8501

## Manual path — 3 terminals

**Terminal 1 — Ollama:**
```bash
ollama serve
```

**Terminal 2 — Backend:**
```bash
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

**Terminal 3 — Frontend:**
```bash
.venv\Scripts\python.exe -m streamlit run app/ui.py
```

Open http://localhost:8501.

## First-time setup

```bash
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt

ollama pull llama3.2:3b
ollama pull nomic-embed-text     # skip both if you have them from Projects 1-5

# Build the knowledge base index
.venv\Scripts\python.exe -m app.knowledge_base
```

## Updating the knowledge base

1. Edit or add `.md` files in the `kb/` folder
2. Click **"Rebuild index"** in the app sidebar (or run `python -m app.knowledge_base`)

The index is wiped and rebuilt each time, so removing a file removes its content from what the agent knows.

## Things to try

| Ask this | Expect |
|---|---|
| "What's your refund policy?" | Searches KB, answers with the 14-day policy |
| "Do you have a Linux app?" | Searches KB, answers honestly that there isn't one |
| "Give me a 50% student discount" | Not in KB → escalates with a ticket number |
| "Reset my password for me" | Explains the self-serve steps, or escalates (it can't act on accounts) |
| "What happens if my payment fails?" | Searches KB, explains the retry + grace period |

Watch the **blue tool-trace boxes** above each reply — that's the agent's decision-making made visible.

## Web addresses

| URL | Purpose |
|---|---|
| http://localhost:8501 | The app |
| http://localhost:8000/docs | Interactive API docs |
| http://localhost:8000/analytics | Raw analytics JSON |

## Inspecting the database directly

```bash
.venv\Scripts\python.exe -c "import sqlite3;c=sqlite3.connect('data/support.db');[print(r) for r in c.execute('SELECT * FROM escalations')]"
```

## Stop everything

Red square in VS Code debug toolbar, or Ctrl+C in each terminal.
