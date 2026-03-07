import asyncio
from typing import Dict, Optional

from atom_platform.models import DevelopmentSession, SessionEvent, utc_now_iso


class SessionMemory:
    """In-memory session store; can be swapped with DB-backed storage later."""

    def __init__(self):
        self._sessions: Dict[str, DevelopmentSession] = {}
        self._lock = asyncio.Lock()

    async def create_session(self, title: str, user_id: Optional[str] = None) -> DevelopmentSession:
        async with self._lock:
            session = DevelopmentSession(title=title, user_id=user_id)
            self._sessions[session.id] = session
            return session

    async def get_session(self, session_id: str) -> Optional[DevelopmentSession]:
        async with self._lock:
            return self._sessions.get(session_id)

    async def save_session(self, session: DevelopmentSession) -> DevelopmentSession:
        async with self._lock:
            session.updated_at = utc_now_iso()
            self._sessions[session.id] = session
            return session

    async def append_event(self, session_id: str, event_type: str, payload: dict) -> Optional[DevelopmentSession]:
        async with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                return None
            session.events.append(SessionEvent(type=event_type, payload=payload))
            session.updated_at = utc_now_iso()
            self._sessions[session.id] = session
            return session

