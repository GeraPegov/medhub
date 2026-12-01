from fastapi import APIRouter, Depends, Form, Request, Response
from fastapi.responses import RedirectResponse

from app.application.services.article_service import ArticleService
from app.domain.entities.user import UserEntity
from app.domain.exceptions import NotValidCsrfTokenError
from app.presentation.api.endpoints.auth import check_csrf_token
from app.presentation.api.helpers import ensure_csrf_token, error_page
from app.presentation.api.templating import create_templates
from app.presentation.dependencies.articles import get_article_service
from app.presentation.dependencies.current_user import get_current_user

templates = create_templates()
router = APIRouter()


@router.get("/")
async def home(
    request: Request,
    current_user: UserEntity | None = Depends(get_current_user),
    article_service: ArticleService = Depends(get_article_service),
) -> Response:
    ensure_csrf_token(request)
    articles = await article_service.show_all_articles()

    return templates.TemplateResponse(
        request=request,
        name="home.html",
        context={"auth": current_user, "articles": articles},
    )


@router.post("/exit")
async def exit(request: Request, csrf_token: str = Form(...)):
    try:
        await check_csrf_token(request, csrf_token)
    except NotValidCsrfTokenError:
        return error_page(request, "Невалидный CSRF-токен", 403)
    response = RedirectResponse(url="/", status_code=303)

    response.delete_cookie(key="access_token", secure=True, httponly=True)

    return response
