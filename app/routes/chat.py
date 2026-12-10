import asyncio
import os

import json
import time
import uuid
from collections import defaultdict
from typing import Dict, List

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database import get_db, SessionLocal
from app.models.user import User
from app.models.chat_message import ChatMessage
from app.schemas.chat import ChatRequest, ChatResponse, ChatStreamRequest
from app.services.auth_service import get_current_user, get_optional_current_user
from app.services.chat_service import generate_chat_response
from app.services.guardrails import check_output_guardrail
from app.services.langgraph_agent import (
    run_agent_turn,
    astream_agent_turn,
    _chunk_sentences,
)
from app.services.graph_service import check_graph_connection


router = APIRouter()


# ============================================================
# RATE LIMITING
# ============================================================

_USER_RATE_LIMITS: Dict[int, List[float]] = defaultdict(list)

RATE_LIMIT_MAX_REQUESTS = 20
RATE_LIMIT_WINDOW_SECONDS = 3600.0


def check_chat_rate_limit(user_id: int) -> None:

    now = time.time()
    cutoff = now - RATE_LIMIT_WINDOW_SECONDS

    timestamps = [
        timestamp
        for timestamp in _USER_RATE_LIMITS[user_id]
        if timestamp > cutoff
    ]

    if len(timestamps) >= RATE_LIMIT_MAX_REQUESTS:

        raise HTTPException(
            status_code=429,
            detail="ঘণ্টায় সর্বোচ্চ ২০টি প্রশ্ন করা যাবে। অনুগ্রহ করে পরে চেষ্টা করুন।",
        )

    timestamps.append(now)
    _USER_RATE_LIMITS[user_id] = timestamps


# ============================================================
# STANDARD CHAT
# ============================================================

@router.post("", response_model=ChatResponse)
@router.post("/", response_model=ChatResponse, include_in_schema=False)
def chat_endpoint(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
) -> ChatResponse:

    return chat_agent_endpoint(
        request,
        current_user=current_user,
    )


# ============================================================
# LANGGRAPH AGENT CHAT
# ============================================================

@router.post("/agent", response_model=ChatResponse)
def chat_agent_endpoint(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
) -> ChatResponse:

    check_chat_rate_limit(current_user.id)

    conv_id = request.conversation_id or str(uuid.uuid4())

    history = [
        item.model_dump()
        for item in (request.history or [])
    ]

    context = (
        request.context.model_dump()
        if request.context
        else None
    )

    try:

        agent_res = run_agent_turn(
            user_query=request.message,
            conversation_history=history,
            dashboard_context=context,
            user_id=current_user.id,
        )

        return ChatResponse(
            reply=agent_res["reply"],
            conversation_id=conv_id,
            sources=agent_res.get("sources", []),
            tools_used=agent_res.get("tools_used", []),
            trace_steps=agent_res.get("trace_steps", []),
        )

    except Exception as exc:

        import traceback

        traceback.print_exc()

        print(
            f"AGENT ERROR: {exc}",
            flush=True,
        )

        # Guarded fallback chain: RAG chat_service tries Groq/Gemini, then
        # Ollama (tools disabled, same retrieved context), then its
        # rule-based fallback. Output still passes the output guardrail
        # here (ungrounded doses/leakage stripped) before serving.
        try:
            fb = generate_chat_response(request, user=current_user)
            cleaned, _w = check_output_guardrail(fb.reply, [])
            return ChatResponse(
                reply=cleaned,
                conversation_id=conv_id,
                sources=fb.sources or [],
                tools_used=[],
                trace_steps=["guarded_fallback"],
            )
        except Exception:
            return ChatResponse(
                reply="দুঃখিত, এই মুহূর্তে উত্তর তৈরি করা যাচ্ছে না। অনুগ্রহ করে কিছুক্ষণ পরে আবার চেষ্টা করুন।",
                conversation_id=conv_id,
                sources=[],
                tools_used=[],
                trace_steps=["service_unavailable"],
            )


# ============================================================
# GRAPH STATUS
# ============================================================

@router.get("/graph/status")
def graph_status_endpoint(
    request: Request,
    db: Session = Depends(get_db),
):
    # Public in dev (health probe); authenticated in production (#12).
    if os.getenv("ENVIRONMENT", "").strip().lower() == "production":
        from fastapi.security import HTTPAuthorizationCredentials

        auth_header = request.headers.get("Authorization", "")
        credentials = (
            HTTPAuthorizationCredentials(scheme="Bearer", credentials=auth_header[7:].strip())
            if auth_header.startswith("Bearer ")
            else None
        )
        user = get_optional_current_user(request, credentials, db)
        if not user:
            raise HTTPException(status_code=401, detail="Authentication required")
    status = check_graph_connection()
    try:
        from app.services.ollama_service import ollama_status

        status["ollama"] = ollama_status()
    except Exception:
        status["ollama"] = {"configured": False, "reachable": False, "model": "qwen2.5:3b"}
    return status


# ============================================================
# LANGGRAPH STREAMING CHAT
# ============================================================

@router.post("/stream")
def chat_stream_endpoint(
    request: ChatStreamRequest,
    current_user: User = Depends(get_current_user),
    simulate_failure: bool = Query(
        False,
        description="Simulate a streaming failure for testing",
    ),
) -> StreamingResponse:

    """
    FieldForesight LangGraph Streaming Chat.

    Uses:
        - LangGraph Agent
        - Groq streaming
        - Agricultural tools
        - RAG tools registered in ALL_AGENT_TOOLS
        - Safety guardrail
        - Conversation history
        - SQLAlchemy chat persistence
    """

    check_chat_rate_limit(current_user.id)

    conv_id = request.conversation_id or str(uuid.uuid4())

    history = [
        item.model_dump()
        for item in (request.history or [])
    ]

    context = (
        request.context.model_dump()
        if request.context
        else None
    )

    async def event_generator():

        db: Session = SessionLocal()

        accumulated_text: List[str] = []
        stream_successful = False

        user_msg_record = ChatMessage(
            user_id=current_user.id,
            conversation_id=conv_id,
            role="user",
            content=request.message,
            status="pending",
        )

        try:

            db.add(user_msg_record)
            db.commit()

        except Exception as exc:

            db.rollback()

            print(
                f"USER MESSAGE SAVE ERROR: {exc}",
                flush=True,
            )

        try:

            # --------------------------------------------
            # FAILURE SIMULATION
            # --------------------------------------------

            if (
                simulate_failure
                and os.getenv("ALLOW_SIMULATE_FAILURE", "").strip().lower() in ("1", "true", "yes", "on")
                and request.message == "SIMULATE_IMMEDIATE_FAIL"
            ):

                raise RuntimeError(
                    "Simulated immediate stream failure"
                )

            # --------------------------------------------
            # RUN LANGGRAPH AGENT
            # --------------------------------------------

            async with asyncio.timeout(18):
                async for event in astream_agent_turn(
                    user_query=request.message,
                    conversation_history=history,
                    dashboard_context=context,
                    user_id=current_user.id,
                ):

                    event_type = event.get("type")

                    # ----------------------------------------
                    # TEXT TOKEN
                    # ----------------------------------------

                    if event_type == "token":

                        token_text = event.get("text", "")

                        if not token_text:
                            continue

                        accumulated_text.append(token_text)

                        payload = {
                            "type": "token",
                            "text": token_text,
                        }

                        yield (
                            "data: "
                            + json.dumps(payload, ensure_ascii=False)
                            + "\n\n"
                        )

                    # ----------------------------------------
                    # FINAL TEXT CORRECTION
                    # ----------------------------------------

                    elif event_type == "replace":

                        replacement = event.get("text", "")

                        accumulated_text = [replacement]

                        payload = {
                            "type": "replace",
                            "text": replacement,
                        }

                        yield (
                            "data: "
                            + json.dumps(payload, ensure_ascii=False)
                            + "\n\n"
                        )

                    # ----------------------------------------
                    # COMPLETION
                    # ----------------------------------------

                    elif event_type == "done":

                        sources = event.get("sources", [])

                        sources_payload = {
                            "type": "sources",
                            "sources": sources,
                        }

                        yield (
                            "data: "
                            + json.dumps(
                                sources_payload,
                                ensure_ascii=False,
                            )
                            + "\n\n"
                        )

                        done_payload = {
                            "type": "done",
                            "conversation_id": conv_id,
                            "tools_used": event.get("tools_used", []),
                            "trace_steps": event.get("trace_steps", []),
                        }

                        yield (
                            "data: "
                            + json.dumps(
                                done_payload,
                                ensure_ascii=False,
                            )
                            + "\n\n"
                        )

                        stream_successful = True

                if not stream_successful:

                    raise RuntimeError(
                        "LangGraph stream ended without a completion event"
                    )

        except Exception as exc:

            print(
                f"LANGGRAPH STREAM ERROR: {type(exc).__name__} status={getattr(exc, 'status_code', None)}",
                flush=True,
            )

            # Buffered guarded fallback (Groq/Gemini -> Ollama -> rule-based
            # inside chat_service): generate the FULL reply first, clean it,
            # and only then emit sentence chunks — never raw LLM tokens.
            _fb_ok = False
            _simulate_hook = request.message == "SIMULATE_IMMEDIATE_FAIL"
            try:
                if _simulate_hook:
                    raise RuntimeError("simulated failure (fallback skipped by test hook)")
                _fb = generate_chat_response(request, user=current_user)
                _cleaned, _w = check_output_guardrail(_fb.reply, [])
                if _cleaned.strip():
                    accumulated_text = [_cleaned]
                    for _chunk in _chunk_sentences(_cleaned):
                        yield "data: " + json.dumps({"type": "token", "text": _chunk}, ensure_ascii=False) + "\n\n"
                    yield "data: " + json.dumps({"type": "sources", "sources": _fb.sources or []}, ensure_ascii=False) + "\n\n"
                    yield "data: " + json.dumps(
                        {"type": "done", "conversation_id": conv_id, "tools_used": [], "trace_steps": ["guarded_fallback"]},
                        ensure_ascii=False,
                    ) + "\n\n"
                    stream_successful = True
                    _fb_ok = True
            except Exception:
                _fb_ok = False

            if not _fb_ok:
                error_payload = {
                    "type": "error",
                    "message": "কৃষি সহকারী এখন ব্যস্ত বা উত্তর দিতে দেরি করছে। একটু পর আবার চেষ্টা করুন।",
                }

                yield (
                    "data: "
                    + json.dumps(
                        error_payload,
                        ensure_ascii=False,
                    )
                    + "\n\n"
                )

        finally:

            # --------------------------------------------
            # SAVE CONVERSATION
            # --------------------------------------------

            try:

                if stream_successful:

                    user_msg_record.status = "success"
                    db.add(user_msg_record)

                    assistant_msg = ChatMessage(
                        user_id=current_user.id,
                        conversation_id=conv_id,
                        role="assistant",
                        content="".join(accumulated_text).strip(),
                        status="success",
                    )

                    db.add(assistant_msg)
                    db.commit()

                else:

                    user_msg_record.status = "failed"
                    db.add(user_msg_record)
                    db.commit()

            except Exception as exc:

                db.rollback()

                print(
                    f"CHAT DATABASE ERROR: {exc}",
                    flush=True,
                )

            finally:

                db.close()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
