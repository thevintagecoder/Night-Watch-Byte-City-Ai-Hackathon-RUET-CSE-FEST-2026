"""Night Watch: GET /health and POST /decide. Run with ONE worker process:
all night state lives in this process's memory."""
import json
import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .pipeline import process
from .session import Session
from .validate import Invalid, validate

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
app = FastAPI(title="Night Watch")
SESSIONS = {}


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/decide")
async def decide(request: Request):
    raw = await request.body()
    try:
        ev = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        return JSONResponse({"error": "MALFORMED_JSON"}, status_code=400)
    try:
        validate(ev, SESSIONS)
    except Invalid as e:
        return JSONResponse({"error": e.code}, status_code=e.status)
    sid = ev["session_id"]
    sess = SESSIONS.get(sid)
    if sess is None:  # only a SESSION_START passes validation without a session
        sess = Session(ev)
        SESSIONS[sid] = sess
    status, body = await sess.submit(ev, process)
    return JSONResponse(body, status_code=status)
