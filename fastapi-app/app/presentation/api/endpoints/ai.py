import logging

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.application.services.ai_service import AiService
from app.domain.exceptions import NotValidCsrfTokenError
from app.presentation.api.endpoints.auth import check_csrf_token
from app.presentation.dependencies.ai import get_ai_service

router = APIRouter()
logger = logging.getLogger(__name__)


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=500)


@router.post("/ai/ask")
async def ask(
    request: Request,
    body: AskRequest,
    csrf_token: str = Header(..., alias="X-CSRF-Token"),
    ai_service: AiService = Depends(get_ai_service),
):
    try:
        await check_csrf_token(request, csrf_token)
    except NotValidCsrfTokenError:
        logger.warning("Вопрос нейросети отклонён из-за невалидного CSRF-токена")
        return JSONResponse({"error": "Невалидный CSRF-токен"}, status_code=403)

    answer = await ai_service.answer_pubmed(body.question.strip())
    return {"answer": answer}
