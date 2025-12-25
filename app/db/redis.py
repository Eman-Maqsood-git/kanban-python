import os
from types import SimpleNamespace

r = None

async def connect_redis():
    global r
    try:
        import redis.asyncio as redis_lib
    except Exception:
        # redis not installed; use a dummy client that no-ops
        r = None
        return

    host = os.environ.get("REDIS_HOST", "redis")
    port = int(os.environ.get("REDIS_PORT", 6379))
    r = redis_lib.Redis(host=host, port=port, decode_responses=True)
    # simple ping to ensure connectionz
    try:
        await r.ping()
    except Exception:
        # leave r as-is; errors will surface on use
        pass


async def log_event(ev, payload):
    """Append an event to Redis Stream `activity` with a small payload.
    payload will be stringified to keep the stream compact.
    If redis isn't available this is a noop.
    """
    if r is None:
        return
    try:
        await r.xadd("activity", {"event": ev, "data": str(payload)})
    except Exception:
        # don't raise from logging failures
        return


async def close_redis():
    global r
    if r is None:
        return
    try:
        await r.close()
    except Exception:
        pass
