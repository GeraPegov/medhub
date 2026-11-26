import logging

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse

from app.application.services.article_service import ArticleService
from app.application.services.cache_service import CachedUserService
from app.application.services.comment_service import CommentService
from app.application.services.user_service import UserService
from app.domain.entities.user import UserEntity
from app.domain.exceptions import NotFoundUserError, NotValidCsrfTokenError
from app.presentation.api.endpoints.auth import check_csrf_token
from app.presentation.api.helpers import ensure_csrf_token, error_page
from app.presentation.api.templating import create_templates
from app.presentation.dependencies.articles import get_article_service
from app.presentation.dependencies.auth import get_user_service
from app.presentation.dependencies.cache import get_cached_user_service
from app.presentation.dependencies.comments import get_comment_service
from app.presentation.dependencies.current_user import (
    get_current_user,
)

templates = create_templates()

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/user/profile/{unique_username}")
async def profile(
    request: Request,
    unique_username: str,
    cache_service: CachedUserService = Depends(get_cached_user_service),
    auth: UserEntity = Depends(get_current_user),
):
    try:
        ensure_csrf_token(request)
        user = await cache_service.get_user(unique_username)
        return templates.TemplateResponse(
            request=request,
            name="profile.html",
            context={"user": user, "auth": auth},
        )
    except NotFoundUserError:
        return error_page(request, "Не нашли пользователя", 404)


@router.get("/user/profile/{unique_username}/articles")
async def articles(
    request: Request,
    unique_username: str,
    cache_service: CachedUserService = Depends(get_cached_user_service),
    article_service: ArticleService = Depends(get_article_service),
    auth: UserEntity = Depends(get_current_user),
):
    try:
        ensure_csrf_token(request)
        user = await cache_service.get_user(unique_username)
        is_owner = auth is not None and auth.user_id == user.user_id
        articles = await article_service.list_user_articles(
            user.user_id, include_unpublished=is_owner
        )
        return templates.TemplateResponse(
            request=request,
            name="profile.html",
            context={"auth": auth, "user": user, "articles": articles},
        )
    except NotFoundUserError:
        return error_page(request, "Не нашли пользователя", 404)


@router.get("/user/profile/{unique_username}/comments")
async def comments(
    request: Request,
    unique_username: str,
    cache_service: CachedUserService = Depends(get_cached_user_service),
    comment_service: CommentService = Depends(get_comment_service),
    auth: UserEntity = Depends(get_current_user),
):
    try:
        ensure_csrf_token(request)
        user = await cache_service.get_user(unique_username)
        comments = await comment_service.show_by_author(user.user_id)

        return templates.TemplateResponse(
            request=request,
            name="profile.html",
            context={"auth": auth, "user": user, "comments": comments, "article": None},
        )
    except NotFoundUserError:
        return error_page(request, "Не нашли пользователя", 404)


@router.post("/user/profile/{unique_username}/subscribe")
async def subscribe(
    request: Request,
    unique_username: str,
    csrf_token: str = Form(...),
    user_service: UserService = Depends(get_user_service),
    auth: UserEntity | None = Depends(get_current_user),
    cache_service: CachedUserService = Depends(get_cached_user_service),
):
    if auth is None:
        return RedirectResponse("/auth", status_code=303)
    try:
        await check_csrf_token(request, csrf_token)
        user = await user_service.subscribe(
            subscriber_id=auth.user_id, username_to_follow=unique_username
        )
        if user is not None:
            await cache_service.update_user(user)
            logger.info(
                "Пользователь подписался на автора: user_id=%s author=%s",
                auth.user_id,
                unique_username,
            )
        return RedirectResponse(url=f"/user/profile/{unique_username}", status_code=303)
    except NotValidCsrfTokenError:
        return error_page(request, "Невалидный CSRF-токен", 403)
    except NotFoundUserError:
        return RedirectResponse("/auth", status_code=303)


@router.post("/user/profile/{unique_username}/unsubscribe")
async def unsubscribe(
    request: Request,
    unique_username: str,
    csrf_token: str = Form(...),
    user_service: UserService = Depends(get_user_service),
    auth: UserEntity | None = Depends(get_current_user),
    cache_service: CachedUserService = Depends(get_cached_user_service),
):
    if auth is None:
        return RedirectResponse("/auth", status_code=303)
    try:
        await check_csrf_token(request, csrf_token)
        user = await user_service.unsubscribe(
            subscriber_id=auth.user_id, author_unique_username=unique_username
        )
        if user is not None:
            await cache_service.update_user(user)
            logger.info(
                "Пользователь отписался от автора: user_id=%s author=%s",
                auth.user_id,
                unique_username,
            )
        return RedirectResponse(url=f"/user/profile/{unique_username}", status_code=303)
    except NotValidCsrfTokenError:
        return error_page(request, "Невалидный CSRF-токен", 403)
    except NotFoundUserError:
        return RedirectResponse("/auth", status_code=303)


@router.get("/user/profile/{unique_username}/subscriptions")
async def subscriptions(
    request: Request,
    unique_username: str,
    auth: UserEntity = Depends(get_current_user),
    cache_service: CachedUserService = Depends(get_cached_user_service),
):
    try:
        user = await cache_service.get_user(unique_username)

        return templates.TemplateResponse(
            request=request,
            name="profile.html",
            context={
                "auth": auth,
                "user": user,
                "article": None,
                "subscriptions": user.subscriptions,
            },
        )
    except NotFoundUserError:
        return error_page(request, "Пользователь не найден", 404)


@router.get("/user/profile/{unique_username}/liked")
async def liked(
    request: Request,
    unique_username: str,
    auth: UserEntity = Depends(get_current_user),
    article_service: ArticleService = Depends(get_article_service),
    user_service: UserService = Depends(get_user_service),
):
    user = await user_service.get_by_username(unique_username)
    if user is None:
        return error_page(request, "Пользователь не найден", 404)
    articles = await article_service.liked_articles_by_user(user.user_id)
    return templates.TemplateResponse(
        request=request,
        name="profile.html",
        context={"auth": auth, "user": user, "articles": articles},
    )


@router.post("/user/profile/delete")
async def delete_profile(
    request: Request,
    csrf_token: str = Form(...),
    auth: UserEntity | None = Depends(get_current_user),
    cached_user_service: CachedUserService = Depends(get_cached_user_service),
):
    if auth is None:
        return RedirectResponse(url="/auth", status_code=303)

    try:
        await check_csrf_token(request, csrf_token)
        await cached_user_service.delete_user(auth)
        logger.info("Пользователь удалил профиль: user_id=%s", auth.user_id)
        response = RedirectResponse(url="/", status_code=303)
        response.delete_cookie(key="access_token", secure=True, httponly=True)
        return response
    except NotValidCsrfTokenError:
        return error_page(request, "Невалидный CSRF-токен", 403)
    except NotFoundUserError:
        return error_page(request, "Пользователь не найден", 404)
