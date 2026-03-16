"""
Event streaming system for live task updates.

Supports Server-Sent Events (SSE) for real-time event streaming to clients.
"""
import asyncio
import json
import logging
from typing import Dict, Any, Set, AsyncGenerator, Optional
from datetime import datetime
from collections import defaultdict

logger = logging.getLogger(__name__)


class EventStream:
    """Manages event streaming for sessions."""
    
    def __init__(self):
        # session_id -> set of queues for subscribers
        self.subscribers: Dict[str, Set[asyncio.Queue]] = defaultdict(set)
        self._lock = asyncio.Lock()
    
    async def subscribe(self, session_id: str) -> AsyncGenerator[str, None]:
        """
        Subscribe to events for a session.
        
        Args:
            session_id: Session to subscribe to
            
        Yields:
            SSE-formatted event strings
        """
        queue: asyncio.Queue = asyncio.Queue()
        
        async with self._lock:
            self.subscribers[session_id].add(queue)
        
        try:
            logger.info(f"New subscriber for session {session_id}")
            
            # Send initial connection event
            yield self._format_sse({
                'type': 'connected',
                'session_id': session_id,
                'timestamp': datetime.now().isoformat()
            })
            
            # Stream events from queue
            while True:
                try:
                    # Wait for event with timeout to send keepalive
                    event = await asyncio.wait_for(queue.get(), timeout=30.0)
                    yield self._format_sse(event)
                
                except asyncio.TimeoutError:
                    # Send keepalive comment
                    yield ": keepalive\n\n"
        
        except asyncio.CancelledError:
            logger.info(f"Subscriber cancelled for session {session_id}")
        
        finally:
            # Clean up subscriber
            async with self._lock:
                self.subscribers[session_id].discard(queue)
                if not self.subscribers[session_id]:
                    del self.subscribers[session_id]
            
            logger.info(f"Subscriber disconnected from session {session_id}")
    
    async def publish(self, session_id: str, event_type: str, data: Dict[str, Any]):
        """
        Publish an event to all subscribers of a session.
        
        Args:
            session_id: Session to publish to
            event_type: Type of event
            data: Event data
        """
        event = {
            'type': event_type,
            'session_id': session_id,
            'timestamp': datetime.now().isoformat(),
            'data': data
        }
        
        async with self._lock:
            subscribers = self.subscribers.get(session_id, set())
            
            if not subscribers:
                logger.debug(f"No subscribers for session {session_id}, event: {event_type}")
                return
            
            logger.debug(f"Publishing {event_type} to {len(subscribers)} subscribers")
            
            # Put event in all subscriber queues
            for queue in subscribers:
                try:
                    await queue.put(event)
                except Exception as e:
                    logger.error(f"Failed to publish to subscriber: {e}")
    
    def _format_sse(self, event: Dict[str, Any]) -> str:
        """
        Format event as SSE (Server-Sent Events) message.
        
        Args:
            event: Event dictionary
            
        Returns:
            SSE-formatted string
        """
        event_type = event.get('type', 'message')
        data = json.dumps(event)
        
        return f"event: {event_type}\ndata: {data}\n\n"
    
    def get_subscriber_count(self, session_id: str) -> int:
        """Get number of subscribers for a session."""
        return len(self.subscribers.get(session_id, set()))
    
    def get_all_sessions(self) -> Set[str]:
        """Get all session IDs with active subscribers."""
        return set(self.subscribers.keys())


# Global event stream instance
_event_stream: Optional[EventStream] = None


def get_event_stream() -> EventStream:
    """Get or create the global event stream instance."""
    global _event_stream
    if _event_stream is None:
        _event_stream = EventStream()
    return _event_stream


def set_event_stream(stream: EventStream):
    """Set the global event stream instance."""
    global _event_stream
    _event_stream = stream
