from __future__ import annotations

from fastapi import APIRouter

from app.services.model_status import ChatReadinessResponse, get_chat_readiness

router = APIRouter()


@router.get("/readiness", response_model=ChatReadinessResponse, tags=["system"])
async def chat_readiness() -> ChatReadinessResponse:
    return get_chat_readiness()
