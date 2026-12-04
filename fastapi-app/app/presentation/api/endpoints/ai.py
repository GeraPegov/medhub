import logging

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.application.services.ai_service import AiService
from app.domain.exceptions import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    InvalidAiResponseError,
    InvalidXMLResponseError,
    NotValidCsrfTokenError,
)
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

    try:
        answer = await ai_service.answer_pubmed(body.question.strip())
    except APITimeoutError:
        return JSONResponse(
            {"error": "Нейросеть отвечает слишком долго. Попробуйте позже."},
            status_code=504,
        )
    except (APIConnectionError, APIStatusError, InvalidXMLResponseError):
        logger.exception("Не удалось получить данные от нейросети или PubMed")
        return JSONResponse(
            {"error": "Внешний сервис недоступен. Попробуйте позже."},
            status_code=502,
        )
    except InvalidAiResponseError:
        logger.exception("Нейросеть вернула некорректный ответ")
        return JSONResponse(
            {"error": "Не удалось получить ответ нейросети. Попробуйте переформулировать вопрос."},
            status_code=502,
        )

    return {"answer": answer}
