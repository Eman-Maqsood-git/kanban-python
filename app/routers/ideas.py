from fastapi import APIRouter, Depends, HTTPException, status
from jose import jwt, JWTError
from fastapi.security import OAuth2PasswordBearer
from bson import ObjectId
import json
from typing import List

# --- FIX: Use Relative Imports (.. means go up one folder) ---
from ..database import db, redis_client
from ..models import IdeaModel, UserModel
from ..auth_utils import SECRET_KEY, ALGORITHM
from ..qdrant_utils import upsert_idea_vector, search_similar_ideas

router = APIRouter()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


async def get_current_user(token: str = Depends(oauth2_scheme)):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Invalid token")
        return user_id
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid credentials")


@router.post("/", response_model=IdeaModel)
async def create_idea(idea: IdeaModel, user_id: str = Depends(get_current_user)):
    # 1. Attach Owner
    idea.owner_id = user_id

    # 2. Save to MongoDB
    idea_dict = idea.dict(by_alias=True, exclude={"id"})
    new_idea = await db["ideas"].insert_one(idea_dict)
    created_idea = await db["ideas"].find_one({"_id": new_idea.inserted_id})

    # 3. Save Vector to Qdrant (Semantic Search)
    upsert_idea_vector(str(created_idea["_id"]), idea.title, idea.description)

    # 4. Notify Real-time Users (Redis)
    msg = {"type": "create", "data": json.loads(json.dumps(created_idea, default=str)), "owner_id": user_id}
    if redis_client:
        await redis_client.publish("kanban_channel", json.dumps(msg))

    return created_idea


@router.get("/", response_model=List[IdeaModel])
async def get_ideas(user_id: str = Depends(get_current_user)):
    # Multi-tenancy: Only fetch *this* user's ideas
    ideas = await db["ideas"].find({"owner_id": user_id}).to_list(100)
    return ideas


@router.put("/{id}")
async def update_idea(id: str, update: dict, user_id: str = Depends(get_current_user)):
    # Ensure user owns the idea before updating
    result = await db["ideas"].update_one(
        {"_id": ObjectId(id), "owner_id": user_id},
        {"$set": update}
    )

    if result.modified_count:
        # Real-time Update
        msg = {"type": "update", "id": id, "data": update, "owner_id": user_id}
        if redis_client:
            await redis_client.publish("kanban_channel", json.dumps(msg))
            # Log activity
            await redis_client.xadd("activity_stream", {"user": user_id, "action": "updated", "idea_id": id})
        return {"status": "updated"}

    return {"status": "no change"}