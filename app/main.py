from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import asyncio
import json

# --- FIX: Use Relative Imports (The dots are important!) ---
from .database import connect_db, close_db, db, redis_client
from .routers import ideas
from .auth_utils import verify_password, get_password_hash, create_access_token
from .models import UserModel

app = FastAPI()

# Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_event_handler("startup", connect_db)
app.add_event_handler("shutdown", close_db)
app.include_router(ideas.router, prefix="/api/ideas", tags=["Ideas"])

# --- AUTH ROUTER (Inline for simplicity) ---
class LoginReq(BaseModel):
    email: str
    password: str

@app.post("/api/auth/register")
async def register(req: LoginReq):
    if await db["users"].find_one({"email": req.email}):
        raise HTTPException(400, "Email already exists")
    hashed = get_password_hash(req.password)
    user = {"email": req.email, "hashed_password": hashed}
    await db["users"].insert_one(user)
    return {"msg": "User created"}

@app.post("/api/auth/login")
async def login(req: LoginReq):
    user = await db["users"].find_one({"email": req.email})
    if not user or not verify_password(req.password, user["hashed_password"]):
        raise HTTPException(400, "Invalid credentials")
    token = create_access_token({"sub": str(user["_id"])})
    return {"access_token": token, "token_type": "bearer"}

# --- WEBSOCKETS (Real-Time) ---
class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)

    async def broadcast(self, message: str):
        for connection in self.active_connections:
            await connection.send_text(message)

manager = ConnectionManager()

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            # Keep connection alive, listen for client pings if needed
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)

# Background Task to listen to Redis and broadcast to WebSockets
async def redis_listener():
    pubsub = redis_client.pubsub()
    await pubsub.subscribe("kanban_channel")
    async for message in pubsub.listen():
        if message["type"] == "message":
            await manager.broadcast(message["data"])

@app.on_event("startup")
async def start_listener():
    asyncio.create_task(redis_listener())