# Project 6 — Nimbus Support (Autonomous Customer Support Agent)

An AI support agent that reads a knowledge base, answers what it can, and **escalates what it can't** — with a full handoff summary for the human who picks it up.

**100% local. No API keys.**

## Pipeline vs. agent — the distinction that matters

Project 5 was a **pipeline**. You wrote the sequence:

```
Searcher → Reader → Analyst → Writer     (always, every time)
```

This is an **agent**. There is no fixed sequence — the model decides each turn:

```
Customer message
      ↓
  Model decides:
  ├─ search_knowledge_base   → run it, feed results back, loop
  ├─ escalate_to_human       → create ticket, close conversation
  ├─ end_conversation        → close with summary
  └─ (no tool)               → answer directly, done
```

You never write `if "refund" in message: search()`. You describe the tools and the model routes. That's **tool calling** (a.k.a. function calling), and it's the mechanism behind essentially every production AI agent today.

## What the agent can do

| Tool | Purpose |
|---|---|
| `search_knowledge_base` | Semantic search over the Markdown files in `kb/` |
| `escalate_to_human` | Log a ticket with reason, original question, what was tried, and a confidence rating on whether the KB *should* have had the answer |
| `end_conversation` | Close out with a summary |

## The escalation summary is the product

Anyone can build a bot that says "I don't know." What makes this sellable is **what the human receives** when it escalates:

- The customer's original question
- What the agent searched for and what it found
- What it already told the customer
- A confidence rating: *does the KB probably contain this answer somewhere?*

That last field is the useful one. `kb_confidence: "likely"` means the KB has the answer but retrieval failed — a search problem. `"unlikely"` means it's a genuine content gap — go write that doc.

## Logging is what makes it improvable

Every conversation, message, tool call, and escalation goes into SQLite (`data/support.db`). The Ops dashboard surfaces:

- Resolution rate (resolved vs escalated)
- Which tools get used and how often
- **Recent escalations grouped by confidence** — your knowledge-base backlog, generated automatically

Deploy this, let it run a week, and the escalation list tells you exactly which five documents to write next. That's the £200-500/month retainer: KB maintenance driven by real data instead of guesswork.

## Guardrails

Small models get confused. Three protections:

1. **`MAX_STEPS = 5`** — a hard cap on tool-calling iterations. Exceeded → auto-escalate with reason "exceeded max reasoning steps" rather than looping forever.
2. **`num_ctx = 8192`** — Ollama's 2048 default silently truncates long KB passages. (Learned the hard way in Project 5.)
3. **System prompt forbids answering from memory** — "Search the knowledge base before answering factual questions. Do not guess." Combined with "If the search results do not answer the question, escalate," the agent has no sanctioned path to hallucinate.

## Stack

- **Ollama** — Llama 3.2:3b with native tool calling
- **ChromaDB + nomic-embed-text** — the knowledge base index (same RAG pattern as Project 1, smaller chunks for FAQ content)
- **SQLite** — conversations, messages, tool calls, escalations
- **FastAPI + SSE** — streams tool calls to the UI as they happen
- **Streamlit** — customer chat plus an ops dashboard

## Setup

```bash
git clone https://github.com/manishl-afk/support-agent.git
cd support-agent

python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt

ollama pull llama3.2:3b
ollama pull nomic-embed-text

python -m app.knowledge_base    # build the index
```

## Run

See [RUN.md](RUN.md).

## Making it yours

The sample knowledge base is a fictional note-taking app. To repoint it at a real business:

1. Delete the files in `kb/`
2. Drop in their actual FAQs, policies, and product docs as `.md` files
3. Click **Rebuild index** in the sidebar
4. Update `SYSTEM_PROMPT` in `app/agent.py` with the company name and any rules specific to them

Nothing else changes. That's the whole customization for a new client.

## Project structure

```
06-support-agent/
├── app/
│   ├── knowledge_base.py   # Chunk, embed, search the KB
│   ├── store.py            # SQLite: conversations, tool calls, escalations
│   ├── agent.py            # Tool definitions + the agent loop
│   ├── main.py             # FastAPI with SSE
│   └── ui.py               # Streamlit chat + ops dashboard
├── kb/                     # The knowledge base (edit these!)
│   ├── billing.md
│   ├── account.md
│   └── product.md
├── data/                   # ChromaDB + SQLite (git-ignored)
├── requirements.txt
├── RUN.md
└── README.md
```

## Part of the 10 AI Projects series

- Project 1 — [rag-document-qa](https://github.com/manishl-afk/rag-document-qa)
- Project 2 — [structured-extractor](https://github.com/manishl-afk/structured-extractor)
- Project 3 — [local-assistant](https://github.com/manishl-afk/local-assistant)
- Project 4 — [website-generator](https://github.com/manishl-afk/website-generator)
- Project 5 — [research-pipeline](https://github.com/manishl-afk/research-pipeline)
- **Project 6 — Nimbus Support (this repo)**
