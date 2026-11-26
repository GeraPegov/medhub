from fastapi import Form
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from app.application.dto.article_create_dto import ArticleCreateDTO


async def parse_article_form(
    title: str = Form(),
    preview: str = Form(),
    content: str = Form(),
    category: str = Form(),
    tags: str = Form(""),
) -> ArticleCreateDTO:
    try:
        return ArticleCreateDTO(
            title=title,
            preview=preview,
            content=content,
            category=category,
            tags=tags,
        )
    except ValidationError as error:
        raise RequestValidationError(error.errors()) from error
