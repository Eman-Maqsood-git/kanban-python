from .db import qdrant, redis
from .utils import embed_text
from fastapi import HTTPException
import uuid

# in-memory fallback store used when MongoDB is not connected (for quick local/dev usage)
IN_MEMORY_DB = {"ideas": {}}

# Import ObjectId lazily / provide a safe fallback so tests and lightweight runs don't require `bson`.
try:
    from bson import ObjectId
except Exception:
    class _ObjIdFallback:
        def __call__(self, v):
            return v
        @staticmethod
        def is_valid(v):
            return True
    ObjectId = _ObjIdFallback()


def _db_available():
    return getattr(mongo, 'db', None) is not None


def _ensure_db():
    if not _db_available():
        raise HTTPException(status_code=503, detail='MongoDB is not connected')


async def create_idea(data):
    # validate/normalize defaults
    data.setdefault("description", "")
    data.setdefault("tags", [])
    data.setdefault("priority", 3)
    data.setdefault("stage", "Backlog")

    if not _db_available():
        # use in-memory fallback
        _id = uuid.uuid4().hex
        # shift in-memory priorities >= chosen priority up by 1
        new_p = data.get('priority', 3)
        for k, v in IN_MEMORY_DB['ideas'].items():
            if v.get('priority', 999) >= new_p:
                v['priority'] = v.get('priority', 999) + 1
                IN_MEMORY_DB['ideas'][k] = v

        IN_MEMORY_DB['ideas'][_id] = {"id": _id, **data}

        # best-effort: create embedding and upsert to qdrant
        try:
            vec = embed_text(data.get("title", ""))
            point = {"id": _id, "vector": vec}
            qdrant.qdrant.upsert(collection_name="ideas_vectors", points=[point])
        except Exception:
            pass

        # log event (best-effort)
        try:
            await redis.log_event("created", {"id": _id, **data})
        except Exception:
            pass

        return {"id": _id, **data}

    # Mongo path: shift priorities >= new priority up by 1, then insert
    new_p = data.get('priority', 3)
    try:
        await mongo.db['ideas'].update_many({"priority": {"$gte": new_p}}, {"$inc": {"priority": 1}})
    except Exception:
        # best-effort: ignore failures
        pass

    res = await mongo.db['ideas'].insert_one(data)
    _id = str(res.inserted_id)

    # create embedding and upsert to qdrant
    try:
        vec = embed_text(data.get("title", ""))
        point = {"id": _id, "vector": vec}
        qdrant.qdrant.upsert(collection_name="ideas_vectors", points=[point])
    except Exception:
        pass

    await redis.log_event("created", {"id": _id, **data})
    return {"id": _id, **data}


async def get_ideas(limit: int = 100):
    if not _db_available():
        # Return in-memory ideas sorted by ascending priority (1 is highest priority)
        docs = sorted(IN_MEMORY_DB['ideas'].values(), key=lambda d: d.get('priority', 999))[:limit]
        return docs

    cursor = mongo.db['ideas'].find().sort([('priority', 1)])
    docs = await cursor.to_list(length=limit)
    out = []
    for d in docs:
        d['id'] = str(d.get('_id'))
        d.pop('_id', None)
        out.append(d)
    return out


async def get_idea(idea_id: str):
    if not _db_available():
        return IN_MEMORY_DB['ideas'].get(idea_id)

    doc = await mongo.db['ideas'].find_one({"_id": ObjectId(idea_id)})
    if not doc:
        return None
    doc['id'] = str(doc.get('_id'))
    doc.pop('_id', None)
    return doc


async def update_idea(idea_id: str, data: dict):
    if not _db_available():
        orig = IN_MEMORY_DB['ideas'].get(idea_id)
        if not orig:
            return None
        old_p = orig.get('priority', 999)
        new_p = data.get('priority', old_p)
        # if priority changed, shift other items accordingly
        if 'priority' in data and new_p != old_p:
            if new_p < old_p:
                # increment priorities in [new_p, old_p-1]
                for k, v in IN_MEMORY_DB['ideas'].items():
                    if k == idea_id: continue
                    p = v.get('priority', 999)
                    if p >= new_p and p < old_p:
                        v['priority'] = p + 1
                        IN_MEMORY_DB['ideas'][k] = v
            else:
                # new_p > old_p: decrement priorities in [old_p+1, new_p]
                for k, v in IN_MEMORY_DB['ideas'].items():
                    if k == idea_id: continue
                    p = v.get('priority', 999)
                    if p > old_p and p <= new_p:
                        v['priority'] = p - 1
                        IN_MEMORY_DB['ideas'][k] = v

        orig.update(data)
        IN_MEMORY_DB['ideas'][idea_id] = orig

        try:
            if 'title' in data:
                vec = embed_text(orig.get('title', ''))
                point = {"id": idea_id, "vector": vec}
                qdrant.qdrant.upsert(collection_name="ideas_vectors", points=[point])
        except Exception:
            pass

        try:
            if 'stage' in data and data.get('stage') != orig.get('stage'):
                await redis.log_event('stage_changed', {"id": idea_id, "from": orig.get('stage'), "to": data.get('stage')})
        except Exception:
            pass

        try:
            await redis.log_event('updated', {"id": idea_id, **data})
        except Exception:
            pass

        return orig

    # Mongo path
    orig = await mongo.db['ideas'].find_one({"_id": ObjectId(idea_id)})
    if not orig:
        return None

    old_p = orig.get('priority', 999)
    new_p = data.get('priority', old_p)

    if 'priority' in data and new_p != old_p:
        try:
            if new_p < old_p:
                # increment priorities in [new_p, old_p-1]
                await mongo.db['ideas'].update_many({"priority": {"$gte": new_p, "$lt": old_p}}, {"$inc": {"priority": 1}})
            else:
                # decrement priorities in [old_p+1, new_p]
                await mongo.db['ideas'].update_many({"priority": {"$gt": old_p, "$lte": new_p}}, {"$inc": {"priority": -1}})
        except Exception:
            pass

    await mongo.db['ideas'].update_one({"_id": ObjectId(idea_id)}, {"$set": data})
    new = await mongo.db['ideas'].find_one({"_id": ObjectId(idea_id)})
    try:
        if 'title' in data:
            vec = embed_text(new.get('title', ''))
            point = {"id": str(idea_id), "vector": vec}
            qdrant.qdrant.upsert(collection_name="ideas_vectors", points=[point])
    except Exception:
        pass

    try:
        if 'stage' in data and data.get('stage') != orig.get('stage'):
            await redis.log_event('stage_changed', {"id": idea_id, "from": orig.get('stage'), "to": data.get('stage')})
    except Exception:
        pass

    await redis.log_event('updated', {"id": idea_id, **data})

    new['id'] = str(new.get('_id'))
    new.pop('_id', None)
    return new


async def delete_idea(idea_id: str):
    if not _db_available():
        removed = IN_MEMORY_DB['ideas'].pop(idea_id, None)
        if removed:
            # collapse priorities greater than removed priority
            rem_p = removed.get('priority', None)
            if rem_p is not None:
                for k, v in IN_MEMORY_DB['ideas'].items():
                    if v.get('priority', 999) > rem_p:
                        v['priority'] = v.get('priority', 999) - 1
                        IN_MEMORY_DB['ideas'][k] = v
        try:
            qdrant.qdrant.delete(collection_name="ideas_vectors", ids=[str(idea_id)])
        except Exception:
            pass
        try:
            await redis.log_event('deleted', {"id": idea_id})
        except Exception:
            pass
        return

    # Mongo path: get the item's priority, remove it, then collapse priorities > removed
    doc = await mongo.db['ideas'].find_one({"_id": ObjectId(idea_id)})
    rem_p = None
    if doc:
        rem_p = doc.get('priority', None)

    await mongo.db['ideas'].delete_one({"_id": ObjectId(idea_id)})
    try:
        qdrant.qdrant.delete(collection_name="ideas_vectors", ids=[str(idea_id)])
    except Exception:
        pass

    # collapse priorities
    if rem_p is not None:
        try:
            await mongo.db['ideas'].update_many({"priority": {"$gt": rem_p}}, {"$inc": {"priority": -1}})
        except Exception:
            pass

    await redis.log_event('deleted', {"id": idea_id})


async def semantic_search(query: str, limit: int = 5):
    # Step 1: try semantic search via Qdrant; if it fails, continue to text fallback.
    hits = []
    try:
        vec = embed_text(query)
        hits = qdrant.qdrant.search(collection_name="ideas_vectors", query_vector=vec, limit=limit)
    except Exception:
        hits = []

    ids = [str(h.id) for h in hits]

    # If qdrant returned hits, fetch them
    if ids:
        # fetch documents in same order
        if not _db_available():
            out = []
            for pid in ids:
                d = IN_MEMORY_DB['ideas'].get(pid)
                if not d:
                    continue
                out.append(d)
            # sort by priority ascending
            out = sorted(out, key=lambda d: d.get('priority', 999))
            return out

        docs = await mongo.db['ideas'].find({"_id": {"$in": [ObjectId(i) for i in ids if ObjectId.is_valid(i)]}}).to_list(length=limit)
        byid = {str(d['_id']): d for d in docs}
        out = []
        for pid in ids:
            d = byid.get(pid)
            if not d:
                continue
            d['id'] = str(d.get('_id'))
            d.pop('_id', None)
            out.append(d)
        # sort results by priority ascending so priority=1 appears first
        out = sorted(out, key=lambda d: d.get('priority', 999))
        return out

    # If qdrant returned no hits (or qdrant failed), fall back to simple regex/text search
    q = query.strip()
    if not q:
        return []

    # Collect results from both Mongo (if available) and in-memory to be resilient
    results = []
    seen = set()

    # Mongo fallback using case-insensitive regex
    if _db_available():
        try:
            regex = {"$regex": q, "$options": "i"}
            cursor = mongo.db['ideas'].find({
                "$or": [
                    {"title": regex},
                    {"description": regex},
                    {"tags": q}
                ]
            }).sort([('priority', 1)]).limit(limit)
            docs = await cursor.to_list(length=limit)
            for d in docs:
                d['id'] = str(d.get('_id'))
                d.pop('_id', None)
                results.append(d)
                seen.add(d['id'])
        except Exception:
            # ignore mongo errors and fall back to in-memory
            pass

    # In-memory fallback: simple substring search across title/description/tags
    try:
        for d in IN_MEMORY_DB['ideas'].values():
            did = d.get('id') or None
            if did in seen:
                continue
            if q.lower() in (d.get('title','') or '').lower() or q.lower() in (d.get('description','') or '').lower() or q.lower() in ' '.join(d.get('tags',[])).lower():
                results.append(d)
                seen.add(did)
                if len(results) >= limit:
                    break
    except Exception:
        pass

    # sort combined results by ascending priority and limit
    results = sorted(results, key=lambda d: d.get('priority', 999))[:limit]
    return results


async def ideas_per_stage():
    if not _db_available():
        counts = {}
        for d in IN_MEMORY_DB['ideas'].values():
            counts[d.get('stage')] = counts.get(d.get('stage'), 0) + 1
        return [{"stage": k, "count": v} for k, v in sorted(counts.items(), key=lambda x: x[1], reverse=True)]

    pipeline = [
        {"$group": {"_id": "$stage", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}}
    ]
    res = await mongo.db['ideas'].aggregate(pipeline).to_list(length=100)
    return [{"stage": r.get('_id'), "count": r.get('count')} for r in res]


async def top_tags(limit: int = 10):
    if not _db_available():
        counts = {}
        for d in IN_MEMORY_DB['ideas'].values():
            for t in d.get('tags', []):
                counts[t] = counts.get(t, 0) + 1
        items = sorted(counts.items(), key=lambda x: x[1], reverse=True)[:limit]
        return [{"tag": k, "count": v} for k, v in items]

    pipeline = [
        {"$unwind": "$tags"},
        {"$group": {"_id": "$tags", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": limit}
    ]
    res = await mongo.db['ideas'].aggregate(pipeline).to_list(length=limit)
    return [{"tag": r.get('_id'), "count": r.get('count')} for r in res]
