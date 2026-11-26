import datetime as dt
import logging
from typing import Any

import aiohttp
from fastapi import APIRouter, Depends, Form, Query, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse

from app.application.services.cache_service import (
    CachedArticleService,
    CachedCommentService,
    CachedUserService,
)
from app.application.services.comment_service import CommentService
from app.domain.article_meta import DIFFICULTY_LABELS, parse_tags
from app.domain.exceptions import (
    AdminApiUnavailableError,
    AdminUnauthorizedError,
    BadGatewayError,
    NotFoundCommentError,
    NotFoundRecordsError,
    NotFoundUserError,
    NotValidCsrfTokenError,
)
from app.infrastructure.config import settings
from app.presentation.api.endpoints.auth import check_csrf_token
from app.presentation.api.helpers import ensure_csrf_token, error_page
from app.presentation.api.templating import create_templates
from app.presentation.dependencies.cache import (
    get_cached_article_service,
    get_cached_comment_service,
    get_cached_user_service,
)
from app.presentation.dependencies.comments import get_comment_service

router = APIRouter()

ADMIN_API_URL = settings.ADMIN_API_URL
ADMIN_API_TIMEOUT = aiohttp.ClientTimeout(total=10)
templates = create_templates()
logger = logging.getLogger(__name__)


def admin_api_error_response() -> JSONResponse:
    return JSONResponse(
        content={"detail": "Admin API недоступен"},
        status_code=502,
    )


def admin_login_redirect() -> RedirectResponse:
    return RedirectResponse("/admin/login", status_code=303)


def admin_headers(request: Request) -> dict[str, str]:
    token = request.cookies.get("admin_access_token")
    if not token:
        raise AdminUnauthorizedError
    return {"Authorization": f"Bearer {token}"}


async def delete_admin_api(path: str, headers: dict[str, str]) -> None:
    status, _ = await request_admin_api(
        method="DELETE", path=path, headers_data=headers
    )
    if status == 204:
        return
    if status == 404:
        raise NotFoundRecordsError
    if status in (401, 403):
        raise AdminUnauthorizedError
    logger.error(
        "Admin API вернул неожиданный статус при удалении: path=%s status=%s",
        path,
        status,
    )
    raise BadGatewayError(status)


async def request_admin_api(
    method: str,
    path: str,
    headers_data: dict,
    **kwargs: Any,
) -> tuple[int, Any]:
    try:
        async with aiohttp.ClientSession(timeout=ADMIN_API_TIMEOUT) as session:
            async with session.request(
                method, f"{ADMIN_API_URL}{path}", **kwargs, headers=headers_data
            ) as response:
                if response.status == 204:
                    return response.status, None
                if response.content_type == "application/json":
                    try:
                        return response.status, await response.json()
                    except ValueError as error:
                        logger.exception(
                            "Admin API вернул невалидный JSON: method=%s path=%s status=%s",
                            method,
                            path,
                            response.status,
                        )
                        raise BadGatewayError(response.status) from error
                return response.status, await response.text()
    except (aiohttp.ClientError, TimeoutError) as error:
        logger.exception(
            "Ошибка запроса к Admin API: method=%s path=%s",
            method,
            path,
        )
        raise AdminApiUnavailableError from error


async def get_admin_data(
    method: str, path: str, params: dict[str, Any], headers: dict
) -> Any:
    status, data = await request_admin_api(
        method, path, params=params, headers_data=headers
    )
    if status in (401, 403):
        logger.warning(
            "Admin API отклонил токен администратора: method=%s path=%s status=%s",
            method,
            path,
            status,
        )
        raise AdminUnauthorizedError
    if status != 200:
        logger.error(
            "Admin API вернул неожиданный статус: method=%s path=%s status=%s",
            method,
            path,
            status,
        )
        raise BadGatewayError(status)
    return data


@router.get("/admin/login")
async def register_form(request: Request):
    ensure_csrf_token(request)
    return templates.TemplateResponse(
        request=request,
        name="admin/admin_login.html",
    )


@router.post("/admin/login")
async def register_check(
    request: Request,
    csrf_token: str = Form(...),
    login: str = Form(...),
    password: str = Form(...),
):
    try:
        await check_csrf_token(request, csrf_token)
        status, data = await request_admin_api(
            "POST",
            "/admin/login",
            headers_data={},
            json={"login": login, "password": password},
        )
    except NotValidCsrfTokenError:
        return error_page(request, "Невалидный CSRF-токен", 403)
    except (AdminApiUnavailableError, BadGatewayError):
        return admin_api_error_response()

    if status in (401, 403):
        logger.warning(
            "Авторизация администратора отклонена: login=%s status=%s",
            login,
            status,
        )
        return Response(content="invalid credentials", status_code=401)

    if status != 200 or not isinstance(data, dict):
        logger.error(
            "Admin API вернул неожиданный ответ при авторизации: status=%s",
            status,
        )
        return admin_api_error_response()

    token = data.get("access_token")
    if not token:
        logger.error(
            "Admin API вернул успешный статус без access_token: login=%s",
            login,
        )
        return admin_api_error_response()

    response = RedirectResponse("/admin", status_code=303)
    response.set_cookie(
        key="admin_access_token",
        value=token,
        httponly=True,
        samesite="lax",
        secure=True,
    )
    logger.info("Успешная авторизация с логином = %s", login)
    return response


@router.get("/admin")
async def admin(
    request: Request,
    date_first: dt.date | None = Query(None),
    date_last: dt.date | None = Query(None),
):
    date_from = (date_first or dt.date.today()).isoformat()
    date_to = ((date_last or dt.date.today()) + dt.timedelta(days=1)).isoformat()
    try:
        statistics = await get_admin_data(
            "GET",
            "/admin/statistics",
            {"date_from": date_from, "date_to": date_to},
            admin_headers(request),
        )
        return templates.TemplateResponse(
            request=request,
            name="admin/admin_statistics.html",
            context={
                "popularity_authors": statistics["popularity_authors"]["Value"]
                if statistics["popularity_authors"]["Err"].strip() == ""
                else statistics["popularity_authors"]["Err"],
                "popularity_category": statistics["popularity_category"]["Value"]
                if statistics["popularity_category"]["Err"].strip() == ""
                else statistics["popularity_category"]["Err"],
                "quantity_users": statistics["quantity_users"]["Value"]
                if statistics["quantity_users"]["Err"].strip() == ""
                else statistics["quantity_users"]["Err"],
                "quantity_articles": statistics["quantity_articles"]["Value"]
                if statistics["quantity_articles"]["Err"].strip() == ""
                else statistics["quantity_articles"]["Err"],
            },
        )
    except AdminUnauthorizedError:
        return admin_login_redirect()
    except (AdminApiUnavailableError, BadGatewayError):
        logger.error(
            "Не удалось получить статистику: date_from=%s date_to=%s",
            date_from,
            date_to,
        )
        return admin_api_error_response()


@router.get("/admin/users")
async def users_menu(
    request: Request,
    user_id: int | None = Query(None, alias="id"),
    email: str | None = Query(None),
    username: str | None = Query(None),
):
    try:
        params = {
            key: value
            for key, value in {
                "user_id": user_id,
                "email": email,
                "username": username,
            }.items()
            if value not in (None, "")
        }
        users = await get_admin_data(
            "GET", "/admin/users", params, admin_headers(request)
        )
        return templates.TemplateResponse(
            request=request,
            name="admin/admin_users.html",
            context={"users": users},
        )
    except AdminUnauthorizedError:
        return admin_login_redirect()
    except (AdminApiUnavailableError, BadGatewayError):
        return admin_api_error_response()


@router.post("/admin/users/{user_id}")
async def user_delete(
    request: Request,
    user_id: int,
    csrf_token: str = Form(...),
    cached_user_service: CachedUserService = Depends(get_cached_user_service),
):
    try:
        await check_csrf_token(request, csrf_token)
        headers = admin_headers(request)
        user = await cached_user_service.get_user(user_id)
        await delete_admin_api(f"/admin/users/{user_id}", headers)
        await cached_user_service.invalidate_user(user)
        logger.info("Администратор удалил пользователя: user_id=%s", user_id)
        return RedirectResponse("/admin/users", status_code=303)
    except NotValidCsrfTokenError:
        return error_page(request, "Невалидный CSRF-токен", 403)
    except AdminUnauthorizedError:
        return admin_login_redirect()
    except (NotFoundRecordsError, NotFoundUserError):
        logger.info("Пользователь для удаления не найден: user_id=%s", user_id)
        return JSONResponse(
            content={"detail": "Пользователь не найден"},
            status_code=404,
        )
    except (AdminApiUnavailableError, BadGatewayError):
        return admin_api_error_response()


@router.get("/admin/articles")
async def articles_menu(
    request: Request,
    user_id: int | None = Query(None),
    title: str | None = Query(None),
    article_id: int | None = Query(None),
    public_date: dt.date | None = Query(None),
):
    try:
        ensure_csrf_token(request)
        params = {
            key: value
            for key, value in {
                "article_id": article_id,
                "title": title,
                "user_id": user_id,
                "public_date": public_date.isoformat() if public_date else None,
            }.items()
            if value not in (None, "")
        }
        articles = await get_admin_data(
            "GET", "/admin/articles", params, admin_headers(request)
        )
        return templates.TemplateResponse(
            request=request,
            name="admin/admin_articles.html",
            context={"articles": articles},
        )
    except AdminUnauthorizedError:
        return admin_login_redirect()
    except (AdminApiUnavailableError, BadGatewayError):
        return admin_api_error_response()


@router.post("/admin/articles/{article_id}")
async def article_delete(
    request: Request,
    article_id: int,
    csrf_token: str = Form(...),
    cached_article_service: CachedArticleService = Depends(get_cached_article_service),
):
    try:
        await check_csrf_token(request, csrf_token)
        await delete_admin_api(f"/admin/articles/{article_id}", admin_headers(request))
        await cached_article_service.invalidate_article(article_id)
        logger.info("Администратор удалил статью: article_id=%s", article_id)
        return RedirectResponse("/admin/articles", status_code=303)
    except NotValidCsrfTokenError:
        return error_page(request, "Невалидный CSRF-токен", 403)
    except AdminUnauthorizedError:
        return admin_login_redirect()
    except NotFoundRecordsError:
        logger.info("Статья для удаления не найдена: article_id=%s", article_id)
        return JSONResponse(
            content={"detail": "Статья не найдена"},
            status_code=404,
        )
    except (AdminApiUnavailableError, BadGatewayError):
        return admin_api_error_response()


@router.get("/admin/comments")
async def comments_menu(
    request: Request,
    user_id: int | None = Query(None),
    article_id: int | None = Query(None),
    public_date: dt.date | None = Query(None),
):
    try:
        ensure_csrf_token(request)
        params = {
            key: value
            for key, value in {
                "article_id": article_id,
                "public_date": public_date.isoformat() if public_date else None,
                "user_id": user_id,
            }.items()
            if value not in (None, "")
        }
        comments = await get_admin_data(
            "GET", "/admin/comments", params, admin_headers(request)
        )
        return templates.TemplateResponse(
            request=request,
            name="admin/admin_comments.html",
            context={"comments": comments},
        )
    except AdminUnauthorizedError:
        return admin_login_redirect()
    except (AdminApiUnavailableError, BadGatewayError):
        return admin_api_error_response()


@router.post("/admin/comments/{comment_id}")
async def comment_delete(
    request: Request,
    comment_id: int,
    csrf_token: str = Form(...),
    comment_service: CommentService = Depends(get_comment_service),
    cached_comment_service: CachedCommentService = Depends(get_cached_comment_service),
):
    try:
        await check_csrf_token(request, csrf_token)
        headers = admin_headers(request)
        article_id = await comment_service.get_article_id(comment_id)
        await delete_admin_api(f"/admin/comments/{comment_id}", headers)
        await cached_comment_service.invalidate_comments(article_id)
        logger.info("Администратор удалил комментарий: comment_id=%s", comment_id)
        return RedirectResponse("/admin/comments", status_code=303)
    except NotValidCsrfTokenError:
        return error_page(request, "Невалидный CSRF-токен", 403)
    except AdminUnauthorizedError:
        return admin_login_redirect()
    except (NotFoundCommentError, NotFoundRecordsError):
        logger.info("Комментарий для удаления не найден: comment_id=%s", comment_id)
        return JSONResponse(
            content={"detail": "Комментарий не найден"},
            status_code=404,
        )
    except (AdminApiUnavailableError, BadGatewayError):
        return admin_api_error_response()


MODERATION_STATUSES = {"pending": "На модерации", "rejected": "Отклонённые"}


def moderation_article_not_found() -> JSONResponse:
    return JSONResponse(content={"detail": "Статья не найдена"}, status_code=404)


@router.get("/admin/moderation")
async def moderation_queue(request: Request, status: str = Query("pending")):
    if status not in MODERATION_STATUSES:
        status = "pending"
    try:
        ensure_csrf_token(request)
        articles = await get_admin_data(
            "GET",
            "/admin/moderation/articles",
            {"status": status},
            admin_headers(request),
        )
        return templates.TemplateResponse(
            request=request,
            name="admin/admin_moderation.html",
            context={
                "articles": articles,
                "status": status,
                "statuses": MODERATION_STATUSES,
            },
        )
    except AdminUnauthorizedError:
        return admin_login_redirect()
    except (AdminApiUnavailableError, BadGatewayError):
        return admin_api_error_response()


def moderation_page(request: Request, article: dict, error: str | None = None):
    return templates.TemplateResponse(
        request=request,
        name="admin/admin_moderation_article.html",
        context={
            "article": article,
            "difficulties": DIFFICULTY_LABELS,
            "error": error,
        },
        status_code=422 if error else 200,
    )


@router.get("/admin/moderation/{article_id}")
async def moderation_article(request: Request, article_id: int):
    try:
        ensure_csrf_token(request)
        article = await get_admin_data(
            "GET",
            f"/admin/moderation/articles/{article_id}",
            {},
            admin_headers(request),
        )
        return moderation_page(request, article)
    except AdminUnauthorizedError:
        return admin_login_redirect()
    except BadGatewayError as error:
        if error.status_code == 404:
            return moderation_article_not_found()
        return admin_api_error_response()
    except AdminApiUnavailableError:
        return admin_api_error_response()


@router.post("/admin/moderation/{article_id}")
async def moderation_decide(
    request: Request,
    article_id: int,
    csrf_token: str = Form(...),
    action: str = Form(...),
    title: str = Form(""),
    preview: str = Form(""),
    content: str = Form(""),
    tags: str = Form(""),
    difficulty: str = Form(""),
    cached_article_service: CachedArticleService = Depends(get_cached_article_service),
):
    try:
        await check_csrf_token(request, csrf_token)
        headers = admin_headers(request)
        base_path = f"/admin/moderation/articles/{article_id}"

        if action == "reject":
            status, _ = await request_admin_api(
                "POST", f"{base_path}/reject", headers_data=headers
            )
            if status == 404:
                return moderation_article_not_found()
            if status != 204:
                raise BadGatewayError(status)
            await cached_article_service.invalidate_article(article_id)
            logger.info("Модератор отклонил статью: article_id=%s", article_id)
            return RedirectResponse("/admin/moderation", status_code=303)

        if action not in ("save", "publish"):
            return moderation_article_not_found()

        fields = {
            "title": title,
            "preview": preview,
            "content": content,
            "tags": parse_tags(tags),
            "difficulty": difficulty,
        }
        status, _ = await request_admin_api(
            "PUT", base_path, headers_data=headers, json=fields
        )
        if status == 404:
            return moderation_article_not_found()
        if status == 400:
            current = await get_admin_data("GET", base_path, {}, headers)
            return moderation_page(
                request,
                {**current, **fields},
                "Проверьте поля: заголовок от 3 символов, превью от 10 до 300, текст от 10.",
            )
        if status != 204:
            raise BadGatewayError(status)

        if action == "publish":
            status, _ = await request_admin_api(
                "POST", f"{base_path}/publish", headers_data=headers
            )
            if status == 422:
                current = await get_admin_data("GET", base_path, {}, headers)
                return moderation_page(
                    request,
                    current,
                    "Выберите уровень сложности: без него статью нельзя опубликовать.",
                )
            if status == 404:
                return moderation_article_not_found()
            if status != 204:
                raise BadGatewayError(status)
            logger.info("Модератор опубликовал статью: article_id=%s", article_id)

        await cached_article_service.invalidate_article(article_id)
        if action == "publish":
            return RedirectResponse("/admin/moderation", status_code=303)
        return RedirectResponse(f"/admin/moderation/{article_id}", status_code=303)
    except NotValidCsrfTokenError:
        return error_page(request, "Невалидный CSRF-токен", 403)
    except AdminUnauthorizedError:
        return admin_login_redirect()
    except (AdminApiUnavailableError, BadGatewayError):
        return admin_api_error_response()
