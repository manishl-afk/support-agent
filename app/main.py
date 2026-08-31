"""FastAPI backend. /message streams agent events (tool calls + final reply)."""
import json
import uuid

from fastapi import FastAPI
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from app import store
from app.agent import run_turn
from app.knowledge_base import index_kb, kb_stats

app = FastAPI(title="Autonomous Support Agent")
store.init_db()


class Message(BaseModel):
    role: str
    content: str


class TurnRequest(BaseModel):
    conversation_id: str | None = None
    history: list[Message]


@app.get("/")
def root():
    return {"status": "ok", "kb": kb_stats()}


@app.post("/index")
def reindex():
    """Rebuild the knowledge base index from files in kb/."""
    return index_kb()


@app.get("/kb/stats")
def kb_statistics():
    return kb_stats()


@app.get("/analytics")
def get_analytics():
    return store.analytics()


@app.post("/message")
def message(req: TurnRequest):
    """Run one customer turn. Streams tool calls then the final reply."""
    conv_id = req.conversation_id or uuid.uuid4().hex[:12]
    store.start_conversation(conv_id)

    history = [m.model_dump() for m in req.history]
    if history and history[-1]["role"] == "user":
        store.log_message(conv_id, "user", history[-1]["content"])

    def event_stream():
        yield {"data": json.dumps({"type": "conversation_id", "id": conv_id})}
        for event in run_turn(conv_id, history):
            yield {"data": json.dumps(event, default=str)}

    return EventSourceResponse(event_stream())
