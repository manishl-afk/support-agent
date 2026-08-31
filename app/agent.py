"""The support agent: an LLM that decides which tool to call, turn by turn.

This is the key difference from Project 5. There, YOU wrote the sequence
(search -> read -> analyze -> write). Here the MODEL picks what to do next from
a set of tools, based on the conversation so far. That is what makes it an
agent rather than a pipeline."""
import json
from typing import Iterator

import ollama

from app import store
from app.knowledge_base import WEAK_MATCH_DISTANCE, search as kb_search

MODEL = "llama3.2:3b"
NUM_CTX = 8192          # never rely on Ollama's 2048 default (see Project 5)
MAX_STEPS = 5           # hard stop so a confused model cannot loop forever

SYSTEM_PROMPT = """You are a customer support agent for Nimbus Notes, a note-taking app.

YOUR TOOLS:
- search_knowledge_base: look up product, billing, or account information. Use this
  BEFORE answering any factual question. Never answer from memory.
- escalate_to_human: hand off to a human agent. Use when the knowledge base does not
  contain the answer, when the customer is angry or asking for a refund exception,
  or when the request needs account-specific action you cannot take.
- end_conversation: close the conversation once the customer's issue is resolved.

RULES:
- Search the knowledge base before answering factual questions. Do not guess.
- Search queries must be short topic phrases like "refund policy" or "password
  reset". Do NOT include the company name in the query - it matches page titles
  instead of answers.
- If the search results do not answer the question, escalate. Do not invent an answer.
- Never state a number, timeframe, price, or policy detail that is not written in
  the search results. If you are about to write one from memory, escalate instead.
- To escalate you must CALL the escalate_to_human tool. Saying "I will escalate
  this" without calling the tool creates no ticket and helps nobody.
- Keep replies short and direct. No corporate filler.
- If the question is vague, ask ONE clarifying question instead of guessing.
- You cannot take actions on accounts (issue refunds, reset passwords, change plans).
  Explain what the customer should do, or escalate if they need an agent to act.
"""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_knowledge_base",
            "description": (
                "Search the Nimbus Notes knowledge base for product, billing, or account "
                "information. Always use this before answering a factual question."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "What to search for, phrased as a short search query",
                    }
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "escalate_to_human",
            "description": (
                "Hand the conversation to a human agent. Use when the knowledge base lacks "
                "the answer, the customer needs account-specific action, or the customer is "
                "frustrated and wants a person."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "reason": {
                        "type": "string",
                        "description": "Why this needs a human, in one sentence",
                    },
                    "original_question": {
                        "type": "string",
                        "description": "What the customer originally asked",
                    },
                    "what_was_tried": {
                        "type": "string",
                        "description": "What you searched for and what you told them so far",
                    },
                    "customer_name": {
                        "type": "string",
                        "description": "Customer's name if they gave it, otherwise empty string",
                    },
                    "kb_confidence": {
                        "type": "string",
                        "enum": ["likely", "unlikely", "unknown"],
                        "description": "Whether the knowledge base probably contains this answer somewhere",
                    },
                },
                "required": ["reason", "original_question", "what_was_tried", "kb_confidence"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "end_conversation",
            "description": "Close the conversation once the customer's issue is fully resolved.",
            "parameters": {
                "type": "object",
                "properties": {
                    "summary": {
                        "type": "string",
                        "description": "One-sentence summary of what was resolved",
                    }
                },
                "required": ["summary"],
            },
        },
    },
]


# ---------------- tool implementations ----------------

def _do_search(conv_id: str, args: dict) -> str:
    query = args.get("query", "")
    hits = kb_search(query)

    # The model cannot reliably judge whether retrieved passages actually answer
    # the question - it will happily invent an answer from loosely related text.
    # So we judge relevance here by distance and tell it what to do.
    strong = [h for h in hits if h["distance"] <= WEAK_MATCH_DISTANCE]

    if not strong:
        result = (
            "NO RELEVANT RESULTS. The knowledge base does not contain an answer to "
            "this question.\n\n"
            "You MUST NOT answer from your own knowledge. Either call "
            "escalate_to_human now, or ask the customer one clarifying question if "
            "the request was ambiguous."
        )
    else:
        passages = "\n\n".join(
            f"[{h['source']} / {h['section']}]\n{h['text']}" for h in strong
        )
        result = (
            f"{len(strong)} relevant passage(s) found. Answer ONLY from the text below. "
            f"If it does not fully answer the question, call escalate_to_human instead "
            f"of filling the gap yourself.\n\n{passages}"
        )

    store.log_tool_call(
        conv_id, "search_knowledge_base", args,
        f"{len(strong)}/{len(hits)} relevant for '{query}'",
    )
    return result


def _do_escalate(conv_id: str, args: dict) -> str:
    ticket_id = store.log_escalation(conv_id, **args)
    store.log_tool_call(conv_id, "escalate_to_human", args, f"ticket #{ticket_id}")
    store.close_conversation(conv_id, "escalated")
    return (
        f"ESCALATED. Ticket #{ticket_id} created. Tell the customer a human agent will "
        f"follow up, and give them the ticket number."
    )


def _do_end(conv_id: str, args: dict) -> str:
    store.log_tool_call(conv_id, "end_conversation", args, args.get("summary", ""))
    store.close_conversation(conv_id, "resolved")
    return "CONVERSATION CLOSED. Give the customer a brief friendly sign-off."


TOOL_IMPLS = {
    "search_knowledge_base": _do_search,
    "escalate_to_human": _do_escalate,
    "end_conversation": _do_end,
}

TERMINAL_TOOLS = {"escalate_to_human", "end_conversation"}

# Phrases that mean the model believes it has handed off to a human.
_ESCALATION_PROMISES = (
    "escalate", "escalating", "human agent", "a human will",
    "pass you to", "passing you to", "transfer you", "transferring you",
    "someone from our team will", "a member of our team will",
)


def _promises_escalation(text: str) -> bool:
    lowered = text.lower()
    return any(p in lowered for p in _ESCALATION_PROMISES)


def run_turn(conv_id: str, history: list[dict]) -> Iterator[dict]:
    """Run one customer turn to completion, yielding events as the agent works.

    The agent loop: ask the model what to do -> if it picked a tool, run it and
    feed the result back -> repeat until the model produces a plain text reply
    or hits a terminal tool."""
    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + history
    outcome = None

    for step in range(MAX_STEPS):
        try:
            response = ollama.chat(
                model=MODEL,
                messages=messages,
                tools=TOOLS,
                options={"temperature": 0.2, "num_ctx": NUM_CTX},
            )
        except Exception as e:
            yield {"type": "error", "message": f"LLM call failed: {e}"}
            return

        msg = response["message"]
        tool_calls = msg.get("tool_calls") or []

        # No tool call -> the model is answering directly. Done.
        if not tool_calls:
            content = (msg.get("content") or "").strip()
            if not content:
                content = "Sorry, I did not catch that. Could you rephrase?"

            # Small models narrate actions instead of taking them: "I'm escalating
            # this to a human agent" with no escalate_to_human call. The customer
            # is told help is coming and no ticket exists. Make the promise real.
            if outcome is None and _promises_escalation(content):
                original = next(
                    (m["content"] for m in reversed(history) if m["role"] == "user"), ""
                )
                result = _do_escalate(conv_id, {
                    "reason": "Agent told the customer it would escalate but did not call the tool",
                    "original_question": original,
                    "what_was_tried": content[:400],
                    "customer_name": "",
                    "kb_confidence": "unknown",
                })
                yield {"type": "tool_start", "tool": "escalate_to_human",
                       "arguments": {"reason": "auto-escalated from promise in reply"}}
                yield {"type": "tool_end", "tool": "escalate_to_human", "result": result}
                outcome = "escalated"

            store.log_message(conv_id, "assistant", content)
            yield {"type": "message", "content": content, "outcome": outcome}
            return

        messages.append(msg)

        for call in tool_calls:
            fn = call["function"]
            name = fn["name"]
            args = fn.get("arguments") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}

            yield {"type": "tool_start", "tool": name, "arguments": args}

            impl = TOOL_IMPLS.get(name)
            if impl is None:
                result = f"ERROR: unknown tool '{name}'"
            else:
                result = impl(conv_id, args)

            yield {"type": "tool_end", "tool": name, "result": result[:400]}

            if name in TERMINAL_TOOLS:
                outcome = "escalated" if name == "escalate_to_human" else "resolved"

            messages.append({"role": "tool", "content": result})

    # Ran out of steps without a final answer
    fallback = (
        "I am having trouble resolving this. Let me pass you to a human agent who can help."
    )
    store.log_escalation(
        conv_id,
        reason="Agent exceeded max reasoning steps without resolving",
        original_question=history[-1]["content"] if history else "",
        what_was_tried=f"{MAX_STEPS} tool-calling steps",
        kb_confidence="unknown",
    )
    store.close_conversation(conv_id, "escalated")
    store.log_message(conv_id, "assistant", fallback)
    yield {"type": "message", "content": fallback, "outcome": "escalated"}
