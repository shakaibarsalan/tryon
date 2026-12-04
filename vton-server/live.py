"""Live try-on sessions: the garment is prepared once, then each camera keyframe is rendered on its own.

The mirror in the extension sends a keyframe whenever the previous one has come back, and warps the
newest render onto every camera frame in between (the LiveMirror design, Nov 2026). So a session
is short-lived and keyframes are never queued: one in flight per session, and a keyframe that
arrives while the GPU is busy is turned away at once (the client simply sends its next one).
Nothing is kept: the garment's prepared tensors live with the session (5 minutes after its last
keyframe), and keyframes and renders only for as long as one render takes.
"""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass
from typing import Callable, Dict, Optional, Tuple

SESSION_TTL_S = 5 * 60
MAX_SESSIONS = 4

# prepare(garment_bytes, category, photo_type) -> prepared garment state (runner-specific)
Prepare = Callable[[bytes, str, str], object]
# render(prepared, person_bytes, steps, seed) -> (JPEG bytes, timings in seconds)
Render = Callable[[object, bytes, int, int], Tuple[bytes, Dict[str, float]]]


class Busy(Exception):
    """A keyframe for this session is already rendering, or the GPU is busy with something else."""


class SessionNotFound(Exception):
    pass


class TooManySessions(Exception):
    pass


@dataclass
class LiveSession:
    id: str
    category: str
    steps: int
    seed: int
    prepared: object
    created: float
    last_used: float
    busy: bool = False
    frames: int = 0


class LiveService:
    def __init__(
        self,
        prepare: Prepare,
        render: Render,
        ttl_s: float = SESSION_TTL_S,
        max_sessions: int = MAX_SESSIONS,
        clock: Callable[[], float] = time.time,
    ):
        self._prepare = prepare
        self._render = render
        self._ttl = ttl_s
        self._max = max_sessions
        self._clock = clock
        self._lock = threading.Lock()
        self._sessions: Dict[str, LiveSession] = {}

    def open(self, garment: bytes, category: str, photo_type: str, steps: int, seed: int) -> LiveSession:
        with self._lock:
            self._sweep()
            if len(self._sessions) >= self._max:
                raise TooManySessions()
        prepared = self._prepare(garment, category, photo_type)  # may raise RenderError or Busy
        now = self._clock()
        session = LiveSession(id=uuid.uuid4().hex, category=category, steps=steps, seed=seed, prepared=prepared, created=now, last_used=now)
        with self._lock:
            self._sweep()
            if len(self._sessions) >= self._max:
                raise TooManySessions()
            self._sessions[session.id] = session
        return session

    def frame(self, session_id: str, person: bytes) -> Tuple[bytes, Dict[str, float]]:
        with self._lock:
            self._sweep()
            session = self._sessions.get(session_id)
            if session is None:
                raise SessionNotFound()
            if session.busy:
                raise Busy()
            session.busy = True
        try:
            return self._render(session.prepared, person, session.steps, session.seed)
        finally:
            with self._lock:
                session.busy = False
                session.frames += 1
                session.last_used = self._clock()

    def close(self, session_id: str) -> bool:
        with self._lock:
            return self._sessions.pop(session_id, None) is not None

    def get(self, session_id: str) -> Optional[LiveSession]:
        with self._lock:
            self._sweep()
            return self._sessions.get(session_id)

    def count(self) -> int:
        with self._lock:
            self._sweep()
            return len(self._sessions)

    def _sweep(self) -> None:
        now = self._clock()
        for sid in [s.id for s in self._sessions.values() if not s.busy and now - s.last_used > self._ttl]:
            del self._sessions[sid]
