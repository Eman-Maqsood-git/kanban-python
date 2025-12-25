from fastapi import APIRouter, HTTPException
from typing import List
from . import models, services

router = APIRouter()

@router.post('/ideas', response_model=models.IdeaInDB)
async def create_idea(payload: models.IdeaCreate):
    return await services.create_idea(payload.model_dump())

@router.get('/ideas', response_model=List[models.IdeaInDB])
async def list_ideas():
    return await services.get_ideas()

@router.get('/ideas/{idea_id}', response_model=models.IdeaInDB)
async def get_one(idea_id: str):
    out = await services.get_idea(idea_id)
    if not out: raise HTTPException(status_code=404, detail='Not found')
    return out

@router.patch('/ideas/{idea_id}', response_model=models.IdeaInDB)
async def update(idea_id: str, payload: models.IdeaUpdate):
    out = await services.update_idea(idea_id, payload.model_dump(exclude_none=True))
    if not out: raise HTTPException(status_code=404, detail='Not found')
    return out

@router.delete('/ideas/{idea_id}')
async def delete(idea_id: str):
    await services.delete_idea(idea_id)
    return {"ok": True}

@router.get('/search/')
async def search(q: str, limit: int = 5):
    return await services.semantic_search(q, limit)

# stats endpoints
@router.get('/stats/stages')
async def stages():
    return await services.ideas_per_stage()

@router.get('/stats/top-tags')
async def tags(limit: int = 10):
    return await services.top_tags(limit)
