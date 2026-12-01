from fastapi import Depends

from app.application.services.ai_service import AiService
from app.infrastructure.ai_worker import AiWorker

def get_ai_worker():
    return AiWorker()

def get_ai_service(ai_worker = Depends(get_ai_worker)) -> AiService:
    return AiService(ai_worker)
