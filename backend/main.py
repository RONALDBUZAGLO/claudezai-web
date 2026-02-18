"""
CLAUDEZAI WEB - Backend PTY Interativo
Terminal completo: Claude Code / Qwen Code / Kimi Code / Codex via pseudo-terminal no browser
"""

import asyncio
import fcntl
import json
import os
import pty
import select
import struct
import subprocess
import termios
import uuid
from pathlib import Path
from typing import Dict, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

app = FastAPI(title="CLAUDEZAI WEB")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = Path(__file__).parent.parent / "frontend" / "static"
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# ── Ferramentas suportadas ─────────────────────────────────────────────────────

TOOLS = {
    "claude": {
        "cmd": ["claude"],
        "remove_env": ["CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"],
    },
    "qwen": {
        "cmd": ["qwen"],
        "remove_env": [],
    },
    "kimi": {
        "cmd": ["kimi"],
        "remove_env": [],
    },
    "codex": {
        "cmd": ["codex"],
        "remove_env": [],
    },
}

# Sessoes ativas: "tool:session_id" → PTYSession
sessions: Dict[str, "PTYSession"] = {}


class PTYSession:
    """Sessao com pseudo-terminal completo."""

    def __init__(self, session_key: str):
        self.session_key = session_key
        self.master_fd: Optional[int] = None
        self.proc: Optional[subprocess.Popen] = None

    def start(self, tool: str, cols: int = 200, rows: int = 50):
        """Inicia a ferramenta escolhida dentro de um PTY."""
        cfg = TOOLS.get(tool)
        if not cfg:
            raise ValueError(f"Ferramenta desconhecida: {tool}")

        master_fd, slave_fd = pty.openpty()
        self.master_fd = master_fd
        self._set_winsize(master_fd, rows, cols)

        env = os.environ.copy()
        env["TERM"] = "xterm-256color"
        env["COLORTERM"] = "truecolor"
        env["COLUMNS"] = str(cols)
        env["LINES"] = str(rows)
        for var in cfg["remove_env"]:
            env.pop(var, None)

        self.proc = subprocess.Popen(
            cfg["cmd"],
            stdin=slave_fd,
            stdout=slave_fd,
            stderr=slave_fd,
            close_fds=True,
            preexec_fn=os.setsid,
            env=env,
            cwd="/root",
        )
        os.close(slave_fd)

    def is_alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def _set_winsize(self, fd: int, rows: int, cols: int):
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))

    def resize(self, rows: int, cols: int):
        if self.master_fd is not None:
            try:
                self._set_winsize(self.master_fd, rows, cols)
            except OSError:
                pass

    def write(self, data: bytes):
        if self.master_fd is not None:
            try:
                os.write(self.master_fd, data)
            except OSError:
                pass

    def read_blocking(self) -> Optional[bytes]:
        if self.master_fd is None:
            return None
        try:
            r, _, _ = select.select([self.master_fd], [], [], 0.5)
            if r:
                data = os.read(self.master_fd, 4096)
                return data if data else None
            return b""
        except OSError:
            return None

    def kill(self):
        if self.proc:
            try:
                self.proc.terminate()
                self.proc.wait(timeout=3)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass
        if self.master_fd is not None:
            try:
                os.close(self.master_fd)
            except Exception:
                pass
            self.master_fd = None
        self.proc = None


# ── Rotas ──────────────────────────────────────────────────────────────────────

@app.get("/")
async def root():
    frontend_path = Path(__file__).parent.parent / "frontend" / "index.html"
    if frontend_path.exists():
        return HTMLResponse(
            content=frontend_path.read_text(),
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
        )
    return {"error": "Frontend not found"}


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "tools": list(TOOLS.keys()),
        "sessions": len(sessions),
        "alive": sum(1 for s in sessions.values() if s.is_alive()),
    }


@app.delete("/api/session/{tool}/{session_id}")
async def close_session(tool: str, session_id: str):
    key = f"{tool}:{session_id}"
    if key in sessions:
        sessions[key].kill()
        del sessions[key]
    return {"status": "ok"}


@app.websocket("/ws/{tool}/{session_id}")
async def websocket_endpoint(websocket: WebSocket, tool: str, session_id: str):
    if tool not in TOOLS:
        await websocket.close(code=4000, reason=f"Ferramenta invalida: {tool}")
        return

    await websocket.accept()
    loop = asyncio.get_event_loop()

    key = f"{tool}:{session_id}"
    session = sessions.get(key)
    if session is None or not session.is_alive():
        session = PTYSession(key)
        session.start(tool)
        sessions[key] = session

    async def pty_to_ws():
        while True:
            data = await loop.run_in_executor(None, session.read_blocking)
            if data is None:
                break
            if data:
                try:
                    await websocket.send_bytes(data)
                except Exception:
                    break

    async def ws_to_pty():
        while True:
            try:
                raw = await websocket.receive_text()
            except WebSocketDisconnect:
                break
            except Exception:
                break
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if msg.get("type") == "input":
                payload = msg.get("data", "")
                if isinstance(payload, str):
                    session.write(payload.encode("utf-8", errors="replace"))
            elif msg.get("type") == "resize":
                session.resize(
                    int(msg.get("rows", 24)),
                    int(msg.get("cols", 80)),
                )

    pty_task = asyncio.create_task(pty_to_ws())
    ws_task  = asyncio.create_task(ws_to_pty())

    try:
        await asyncio.wait(
            {pty_task, ws_task},
            return_when=asyncio.FIRST_COMPLETED,
        )
    finally:
        for task in (pty_task, ws_task):
            if not task.done():
                task.cancel()
                try:
                    await task
                except (asyncio.CancelledError, Exception):
                    pass


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8081, log_level="info")
