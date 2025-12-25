import pytest
from pathlib import Path
import sys
import asyncio
# Ensure project root is on sys.path so `import app` works during test collection
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from types import SimpleNamespace

import app.services as services


def test_create_idea_monkeypatched(monkeypatch):
    async def _run():
        # fake mongo insert_one
        async def fake_insert_one(data):
            return SimpleNamespace(inserted_id="507f1f77bcf86cd799439011")

        fake_collection = SimpleNamespace(insert_one=fake_insert_one)
        fake_db = {"ideas": fake_collection}

        class FakeMongo:
            def __init__(self):
                self.db = fake_db

        # fake qdrant client
        class FakeQdrant:
            def upsert(self, collection_name, points):
                # record that upsert was called
                self.last = (collection_name, points)

        fake_q = SimpleNamespace(qdrant=FakeQdrant())

        # fake redis logger
        async def fake_log_event(ev, payload):
            fake_log_event.called = (ev, payload)

        # monkeypatch the modules
        monkeypatch.setattr(services, 'mongo', FakeMongo())
        monkeypatch.setattr(services, 'qdrant', fake_q)
        monkeypatch.setattr(services, 'redis', SimpleNamespace(log_event=fake_log_event))

        data = {"title": "Test idea", "description": "desc", "tags": ["x"], "priority": 1}
        out = await services.create_idea(data)

        assert out['id'] == "507f1f77bcf86cd799439011"
        assert out['title'] == "Test idea"
        assert hasattr(fake_q.qdrant, 'last')
        assert fake_log_event.called[0] == 'created'

    asyncio.run(_run())


def test_semantic_search_handles_qdrant_failure(monkeypatch):
    async def _run():
        # fake embed to return simple vector
        monkeypatch.setattr(services, 'embed_text', lambda t: [0.1, 0.2])

        # fake qdrant that raises
        class FakeQ:
            def search(self, *args, **kwargs):
                raise RuntimeError("qdrant down")

        monkeypatch.setattr(services, 'qdrant', SimpleNamespace(qdrant=FakeQ()))

        # fake mongo with no docs
        class FakeCollection:
            async def find(self, *args, **kwargs):
                return SimpleNamespace(to_list=lambda length: [])

        monkeypatch.setattr(services, 'mongo', SimpleNamespace(db={"ideas": FakeCollection()}))

        out = await services.semantic_search("anything")
        assert out == []

    asyncio.run(_run())


def test_ideas_per_stage(monkeypatch):
    async def _run():
        # fake aggregation response
        class FakeCollection:
            def aggregate(self, pipeline):
                async def to_list(length):
                    return [{"_id": "Backlog", "count": 2}, {"_id": "Done", "count": 1}]
                return SimpleNamespace(to_list=to_list)

        monkeypatch.setattr(services, 'mongo', SimpleNamespace(db={"ideas": FakeCollection()}))

        out = await services.ideas_per_stage()
        assert isinstance(out, list)
        assert any(item['stage'] == 'Backlog' for item in out)

    asyncio.run(_run())
