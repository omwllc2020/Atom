"""
Shared pytest fixtures for local TestClient-based testing.

Provides a TestClient-backed `local_api_client` fixture (and matching mock DB)
so that tests which normally target the external staging server can be run
entirely in-process without a live MongoDB or Stripe connection.
"""
import sys
from pathlib import Path
import pytest

# Ensure `backend/` and the workspace root are on sys.path so that `server`
# and its transitive imports resolve correctly.
_backend_path = Path(__file__).parent.parent        # …/backend
_workspace_path = _backend_path.parent              # …/Atom
for _p in (str(_backend_path), str(_workspace_path)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


# ---------------------------------------------------------------------------
# Minimal async-compatible in-memory MongoDB mock
# ---------------------------------------------------------------------------

def _get_nested(doc, dotted_key):
    """Traverse a dotted key path in a dict (e.g. 'subscription.plan')."""
    parts = dotted_key.split(".")
    val = doc
    for part in parts:
        if not isinstance(val, dict):
            return None
        val = val.get(part)
    return val


def _apply_projection(doc, projection):
    """Apply a MongoDB-style projection dict to a document copy."""
    if not projection:
        return dict(doc)
    result = dict(doc)
    for key, include in projection.items():
        if not include:
            result.pop(key, None)
    return result


def _matches_query(doc, query):
    """Check whether a document matches a simple MongoDB query.

    Supports: plain equality, dotted paths, $in, $gte, $lte, $ne.
    """
    for key, value in query.items():
        doc_val = _get_nested(doc, key)
        if isinstance(value, dict):
            if "$in" in value:
                if doc_val not in value["$in"]:
                    return False
            if "$gte" in value:
                if doc_val is None or doc_val < value["$gte"]:
                    return False
            if "$lte" in value:
                if doc_val is None or doc_val > value["$lte"]:
                    return False
            if "$ne" in value:
                if doc_val == value["$ne"]:
                    return False
        else:
            if doc_val != value:
                return False
    return True


class UpdateResult:
    def __init__(self, modified_count):
        self.modified_count = modified_count
        self.matched_count = modified_count


class MockCursor:
    """Async-iterable cursor returned by MockCollection.find() / aggregate()."""

    def __init__(self, docs):
        self._docs = list(docs)

    def sort(self, *args, **kwargs):
        return self

    def limit(self, n):
        if n:
            self._docs = self._docs[:n]
        return self

    def skip(self, n):
        self._docs = self._docs[n:]
        return self

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self._docs:
            raise StopAsyncIteration
        return self._docs.pop(0)

    async def to_list(self, length=None):
        if length is not None:
            return self._docs[:length]
        return list(self._docs)


class MockCollection:
    """Async in-memory MongoDB collection mock."""

    def __init__(self):
        self._docs = []

    async def find_one(self, query, projection=None):
        for doc in self._docs:
            if _matches_query(doc, query):
                return _apply_projection(doc, projection)
        return None

    async def insert_one(self, doc):
        self._docs.append(dict(doc))
        return type("InsertResult", (), {"inserted_id": doc.get("id")})()

    async def update_one(self, query, update, upsert=False):
        for doc in self._docs:
            if _matches_query(doc, query):
                if "$set" in update:
                    for k, v in update["$set"].items():
                        parts = k.split(".")
                        target = doc
                        for part in parts[:-1]:
                            target = target.setdefault(part, {})
                        target[parts[-1]] = v
                if "$inc" in update:
                    for k, delta in update["$inc"].items():
                        parts = k.split(".")
                        target = doc
                        for part in parts[:-1]:
                            target = target.setdefault(part, {})
                        target[parts[-1]] = target.get(parts[-1], 0) + delta
                return UpdateResult(1)
        if upsert:
            new_doc = {k: v for k, v in query.items() if not isinstance(v, dict)}
            if "$set" in update:
                new_doc.update(update["$set"])
            self._docs.append(new_doc)
            return UpdateResult(1)
        return UpdateResult(0)

    async def delete_one(self, query):
        for i, doc in enumerate(self._docs):
            if _matches_query(doc, query):
                self._docs.pop(i)
                return UpdateResult(1)
        return UpdateResult(0)

    async def delete_many(self, query):
        before = len(self._docs)
        self._docs = [d for d in self._docs if not _matches_query(d, query)]
        return UpdateResult(before - len(self._docs))

    def find(self, query=None, projection=None, *args, **kwargs):
        query = query or {}
        matched = [_apply_projection(d, projection) for d in self._docs
                   if _matches_query(d, query)]
        return MockCursor(matched)

    async def count_documents(self, query=None):
        query = query or {}
        return sum(1 for d in self._docs if _matches_query(d, query))

    def aggregate(self, pipeline):
        """No-op aggregate: returns empty cursor (sufficient for tests that
        only assert on response structure, not aggregation results)."""
        return MockCursor([])

    def clear(self):
        self._docs.clear()


class MockDB:
    """Top-level async DB mock providing named collections used by server.py."""

    def __init__(self):
        self.users = MockCollection()
        self.usage_logs = MockCollection()
        self.payment_transactions = MockCollection()
        self.payment_history = MockCollection()
        self.conversations = MockCollection()
        self.projects = MockCollection()
        self.video_generations = MockCollection()
        self.image_generations = MockCollection()
        self.checkout_sessions = MockCollection()

    def clear_all(self):
        for attr in vars(self).values():
            if isinstance(attr, MockCollection):
                attr.clear()


# ---------------------------------------------------------------------------
# Pytest fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def mock_db():
    """Fresh in-memory DB per test module."""
    db = MockDB()
    yield db
    db.clear_all()


@pytest.fixture(scope="module")
def local_api_client(mock_db):
    """
    FastAPI TestClient with `server.db` patched to the in-memory mock.

    Test files delegate to this in their own `api_client` fixture:

        @pytest.fixture(scope="module")
        def api_client(local_api_client):
            return local_api_client
    """
    from unittest.mock import patch
    from fastapi.testclient import TestClient
    import server

    with patch.object(server, "db", mock_db):
        with TestClient(server.app, raise_server_exceptions=False) as client:
            yield client
