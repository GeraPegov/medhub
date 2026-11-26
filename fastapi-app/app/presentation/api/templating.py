from datetime import datetime

from fastapi.templating import Jinja2Templates

from app.domain.article_meta import DIFFICULTY_LABELS

TEMPLATES_DIR = "app/presentation/api/endpoints/templates/html"


def _plural(number: int, forms: tuple[str, str, str]) -> str:
    number = abs(number) % 100
    last = number % 10
    if 10 < number < 20:
        return forms[2]
    if last == 1:
        return forms[0]
    if 2 <= last <= 4:
        return forms[1]
    return forms[2]


def time_ago(value: datetime | None, now: datetime | None = None) -> str:
    """«2 минуты назад», «3 часа назад», «вчера» или дата."""
    if value is None:
        return ""
    now = now or datetime.now()
    seconds = int((now - value).total_seconds())
    if seconds < 60:
        return "только что"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} {_plural(minutes, ('минуту', 'минуты', 'минут'))} назад"
    hours = minutes // 60
    if hours < 24:
        return f"{hours} {_plural(hours, ('час', 'часа', 'часов'))} назад"
    days = hours // 24
    if days == 1:
        return "вчера"
    if days < 7:
        return f"{days} {_plural(days, ('день', 'дня', 'дней'))} назад"
    return value.strftime("%d.%m.%Y")


def create_templates() -> Jinja2Templates:
    templates = Jinja2Templates(TEMPLATES_DIR)
    templates.env.filters["time_ago"] = time_ago
    templates.env.globals["DIFFICULTY_LABELS"] = DIFFICULTY_LABELS
    return templates
