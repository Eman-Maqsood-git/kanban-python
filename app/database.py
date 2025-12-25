import os
import certifi
import redis.asyncio as redis
from motor.motor_asyncio import AsyncIOMotorClient

# MongoDB Setup
MONGO_URI = os.getenv("MONGO_URI", "mongodb://mongo:27017/kanban")
client = None
db = None

# Redis Setup (Async for WebSockets)
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379")
redis_client = None


async def connect_db():
    global client, db, redis_client
    # Mongo
    client = AsyncIOMotorClient(MONGO_URI, tlsCAFile=certifi.where())
    db = client.get_default_database()

    # Redis
    redis_client = redis.from_url(REDIS_URL, encoding="utf-8", decode_responses=True)


async def close_db():
    global client, redis_client
    if client: client.close()
    if redis_client: await redis_client.close()