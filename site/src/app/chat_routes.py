"""EkoAgent page and chat endpoints. Everything needs a signed-in user (deny by default)."""
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from src.app import agent, auth
from src.app.account import render
from src.app.order_routes import read_json

router = APIRouter()
CHAT_LIMIT = auth.RateLimiter(limit=20, window_seconds=600)


def _csrf_ok(request: Request) -> bool:
    return auth.csrf_ok(request, {"csrf_token": request.headers.get("x-csrf-token", "")})


@router.get("/assistant", include_in_schema=False)
async def assistant_page(request: Request):
    return render(request, "assistant.html", active_page="assistant")


@router.post("/api/chat", include_in_schema=False)
async def chat(request: Request):
    user = request.state.user
    if user is None:
        return JSONResponse({"detail": "Not authenticated"}, status_code=401)
    if not _csrf_ok(request):
        auth.log_event("chat", "csrf_rejected", request, email=user.email, uid=user.uid)
        return JSONResponse({"detail": "Please refresh the page and try again."}, status_code=403)
    if CHAT_LIMIT.blocked(user.uid):
        auth.log_event("chat", "rate_limited", request, email=user.email, uid=user.uid)
        return JSONResponse({"detail": "You are sending messages too fast. Please wait a few minutes."}, status_code=429)
    payload = await read_json(request)
    message = payload.get("message") if isinstance(payload, dict) else None
    if not isinstance(message, str) or not message.strip() or len(message) > agent.MAX_MESSAGE:
        return JSONResponse({"detail": f"Write a message of up to {agent.MAX_MESSAGE} characters."}, status_code=422)
    CHAT_LIMIT.record(user.uid)
    result = await run_in_threadpool(agent.respond, user, message)  # the model call can take seconds
    return JSONResponse(result)


@router.post("/api/chat/reset", include_in_schema=False)
async def reset(request: Request):
    user = request.state.user
    if user is None:
        return JSONResponse({"detail": "Not authenticated"}, status_code=401)
    if not _csrf_ok(request):
        return JSONResponse({"detail": "Please refresh the page and try again."}, status_code=403)
    agent.forget(user.uid)
    return JSONResponse({"ok": True})
