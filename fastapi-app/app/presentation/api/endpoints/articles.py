import logging
import secrets
from dataclasses import replace
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Header, Query, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from app.application.dto.article_create_dto import ArticleCreateDTO
from app.application.services.article_service import ArticleService
from app.application.services.cache_service import (
    CachedArticleService,
    CachedCommentService,
)
from app.domain.article_meta import STATUS_PUBLISHED
from app.domain.entities.user import UserEntity
from app.domain.exceptions import (
    InvalidCoverError,
    NotFoundArticleError,
    NotFoundUserError,
    NotValidCsrfTokenError,
    PublicationLimitError,
    ReactionAlreadyExistsError,
)
from app.infrastructure.cover_storage import delete_cover, save_cover
from app.presentation.api.endpoints.auth import check_csrf_token
from app.presentation.api.helpers import ensure_csrf_token, error_page
from app.presentation.api.templating import create_templates
from app.presentation.dependencies.articles import get_article_service
from app.presentation.dependencies.cache import (
    get_cached_article_service,
    get_cached_comment_service,
)
from app.presentation.dependencies.current_user import get_current_user
from app.presentation.dependencies.parse_article import parse_article_form

templates = create_templates()

router = APIRouter()
logger = logging.getLogger(__name__)


def viewer_key(request: Request, current_user: UserEntity | None) -> str:
    """Ключ уникального зрителя: id пользователя или случайный токен из сессии."""
    if current_user is not None:
        return f"u:{current_user.user_id}"
    token = request.session.get("viewer_id")
    if not token:
        token = secrets.token_hex(12)
        request.session["viewer_id"] = token
    return f"a:{token}"


def current_user_is_none(request: Request):
    logger.warning(
        "Неавторизованный пользователь перенаправлен на страницу входа: path=%s",
        request.url.path,
    )
    return RedirectResponse("/auth", status_code=303)


@router.get("/article/{article_id:int}")
async def show_article(
    request: Request,
    article_id: int,
    cached_article_service: CachedArticleService = Depends(get_cached_article_service),
    cached_comment_service: CachedCommentService = Depends(get_cached_comment_service),
    current_user: UserEntity | None = Depends(get_current_user),
):
    ensure_csrf_token(request)

    try:
        article = await cached_article_service.get_article(article_id)
    except NotFoundArticleError:
        return error_page(request, "Статья не найдена", 404)

    is_author = current_user is not None and current_user.user_id == article.user_id
    if article.status != STATUS_PUBLISHED and not is_author:
        return error_page(request, "Статья не найдена", 404)

    # Счётчик не берём из кеша статьи: он устаревает на время жизни ключа.
    if article.status == STATUS_PUBLISHED and not is_author:
        views = await cached_article_service.record_view(
            article_id, viewer_key(request, current_user)
        )
    else:
        views = await cached_article_service.get_views(article_id)
    article = replace(article, views=views)

    comments = await cached_comment_service.get_comments_for_article(article_id)

    return templates.TemplateResponse(
        request=request,
        name="only_article.html",
        context={
            "article": article,
            "comments": comments,
            "auth": current_user,
        },
    )


@router.post("/article/delete/{article_id}")
async def delete_article(
    request: Request,
    article_id: int,
    csrf_token: str = Form(...),
    current_user: UserEntity | None = Depends(get_current_user),
    cached_article_service: CachedArticleService = Depends(get_cached_article_service),
):
    if current_user is None:
        return current_user_is_none(request)
    try:
        await check_csrf_token(request, csrf_token)
        await cached_article_service.delete_article(article_id, current_user.user_id)
        logger.info(
            "Удалена статья: article_id=%s user_id=%s",
            article_id,
            current_user.user_id,
        )
        return RedirectResponse(
            status_code=303, url=f"/user/profile/{current_user.unique_username}"
        )
    except NotFoundArticleError:
        return error_page(request, "Статья не найдена", 404)
    except NotValidCsrfTokenError:
        return error_page(request, "Невалидный CSRF-токен", 403)


@router.get("/article/change/{article_id}")
async def preliminary_change(
    request: Request,
    article_id: int,
    article_service: ArticleService = Depends(get_article_service),
    current_user: UserEntity | None = Depends(get_current_user),
):
    if current_user is None:
        return current_user_is_none(request)
    ensure_csrf_token(request)

    try:
        article = await article_service.get_by_id(article_id)
        if article.user_id != current_user.user_id:
            logger.warning(
                "Статья article_id = %d не принадлежит пользователю user_id = %d",
                article_id,
                current_user.user_id,
            )
            return error_page(request, "Недостаточно прав для изменения статьи", 403)

        return templates.TemplateResponse(
            request=request,
            name="change_article.html",
            context={"article": article, "auth": current_user},
        )
    except NotFoundArticleError:
        return error_page(request, "Статья не найдена", 404)


@router.post("/article/change/{article_id}/access")
async def final_change(
    request: Request,
    article_id: int,
    csrf_token: str = Form(...),
    dto: ArticleCreateDTO = Depends(parse_article_form),
    cover: UploadFile | None = File(None),
    article_service: ArticleService = Depends(get_article_service),
    current_user: UserEntity | None = Depends(get_current_user),
    cached_article_service: CachedArticleService = Depends(get_cached_article_service),
):
    if current_user is None:
        return current_user_is_none(request)

    cover_name = None
    try:
        await check_csrf_token(request, csrf_token)
        cover_name = await save_cover(cover)
        article = await article_service.change_article(
            dto,
            article_id,
            current_user.user_id,
            cover=cover_name,
        )
        await cached_article_service.update_article(article)
        logger.info(
            "Изменена статья: article_id=%s user_id=%s",
            article.article_id,
            current_user.user_id,
        )

        return RedirectResponse(
            url=f"/article/{article.article_id}",
            status_code=303,
        )

    except InvalidCoverError as error:
        return error_page(request, str(error), 422)
    except NotValidCsrfTokenError:
        return error_page(request, "Невалидный CSRF-токен", 403)
    except NotFoundArticleError:
        delete_cover(cover_name)
        return error_page(request, "Статья не найдена", 404)


@router.post("/article/{reaction}/{article_id:int}")
async def add_reaction(
    request: Request,
    article_id: int,
    reaction: Literal["like", "dislike"],
    csrf_token: str = Header(..., alias="X-CSRF-Token"),
    current_user: UserEntity | None = Depends(get_current_user),
    cached_article_service: CachedArticleService = Depends(get_cached_article_service),
):
    if current_user is None:
        logger.warning(
            "Неавторизованная попытка поставить реакцию: article_id=%s",
            article_id,
        )
        return JSONResponse(
            {"error": "Для реакции необходимо войти"},
            status_code=401,
        )

    try:
        await check_csrf_token(request, csrf_token)
        return await cached_article_service.add_reaction(
            article_id=article_id,
            user_id=current_user.user_id,
            reaction=reaction,
        )
    except NotValidCsrfTokenError:
        logger.warning(
            "Реакция отклонена из-за невалидного CSRF-токена: article_id=%s user_id=%s",
            article_id,
            current_user.user_id,
        )
        return JSONResponse(
            {"error": "Невалидный CSRF-токен"},
            status_code=403,
        )
    except NotFoundArticleError:
        logger.info("Статья с article_id = %d не найдена", article_id)
        return JSONResponse(
            {"error": "Статья не найдена"},
            status_code=404,
        )
    except ReactionAlreadyExistsError:
        logger.info(
            "Пользователь user_id = %d уже поставил реакицю на статью article_id = %d",
            current_user.user_id,
            article_id,
        )
        return JSONResponse(
            {"error": "Вы уже поставили реакцию на эту статью"},
            status_code=409,
        )


@router.get("/articles/search")
async def search(
    request: Request,
    current_user: UserEntity | None = Depends(get_current_user),
):
    return templates.TemplateResponse(
        request=request,
        name="search.html",
        context={"auth": current_user},
    )


@router.get("/articles/search/title", response_class=HTMLResponse)
async def get_title(
    request: Request,
    title: str = Query(..., min_length=2),
    article_service: ArticleService = Depends(get_article_service),
    current_user: UserEntity | None = Depends(get_current_user),
):
    articles = await article_service.search_by_title(title)

    return templates.TemplateResponse(
        request=request,
        name="search.html",
        context={"articles": articles, "title": title, "auth": current_user},
    )


@router.get("/articles/search/category/{category}", response_class=HTMLResponse)
async def get_category(
    request: Request,
    category: str,
    article_service: ArticleService = Depends(get_article_service),
    current_user: UserEntity | None = Depends(get_current_user),
):
    articles = await article_service.search_by_category(category)

    return templates.TemplateResponse(
        request=request,
        name="search.html",
        context={"articles": articles, "auth": current_user},
    )


@router.get("/article/submit", response_class=HTMLResponse)
async def add(
    request: Request,
    current_user: UserEntity | None = Depends(get_current_user),
):

    if current_user is None:
        return current_user_is_none(request)

    ensure_csrf_token(request)
    return templates.TemplateResponse(
        request=request,
        name="submit_article.html",
        context={"auth": current_user},
    )


@router.post("/article/submit/add")
async def create_article(
    request: Request,
    csrf_token: str = Form(...),
    dto: ArticleCreateDTO = Depends(parse_article_form),
    cover: UploadFile | None = File(None),
    article_service: ArticleService = Depends(get_article_service),
    current_user: UserEntity | None = Depends(get_current_user),
):
    if current_user is None:
        return current_user_is_none(request)

    cover_name = None
    try:
        await check_csrf_token(request, csrf_token)
        cover_name = await save_cover(cover)
        if cover_name is None:
            raise InvalidCoverError("Добавьте обложку: без неё статью нельзя отправить")
        article_id = await article_service.submit_article(
            dto, current_user.user_id, cover=cover_name
        )
        if article_id is None:
            logger.warning(
                "Достигнут дневной лимит публикаций: user_id=%s",
                current_user.user_id,
            )
            return error_page(
                request,
                "Достигнут дневной лимит публикаций",
                429,
            )
        logger.info(
            "Создана статья: article_id=%s user_id=%s",
            article_id,
            current_user.user_id,
        )
        return RedirectResponse(
            url=f"/user/profile/{current_user.unique_username}", status_code=303
        )
    except InvalidCoverError as error:
        return error_page(request, str(error), 422)
    except NotValidCsrfTokenError:
        return error_page(request, "Невалидный CSRF-токен", 403)
    except NotFoundUserError:
        delete_cover(cover_name)
        logger.info("Пользователь с user_id=%s не найден", current_user.user_id)
        return error_page(request, "Пользователь не найден", 401)
    except PublicationLimitError:
        delete_cover(cover_name)
        logger.info("Достигнут лимит публкаций для user_id=%s", current_user.user_id)
        return error_page(request, "Достигнут лимит публикаций", 422)
