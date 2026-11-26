STATUS_PENDING = "pending"
STATUS_PUBLISHED = "published"
STATUS_REJECTED = "rejected"

DIFFICULTY_LABELS = {
    "easy": "Простой",
    "medium": "Средний",
    "hard": "Сложный",
}

MAX_TAGS = 5
MAX_TAG_LENGTH = 24


def parse_tags(raw: str | None) -> list[str]:
    """Превращает строку «тег, другой тег» в список: без пустых и повторов, не больше MAX_TAGS."""
    tags: list[str] = []
    seen: set[str] = set()
    for part in (raw or "").split(","):
        tag = " ".join(part.split())[:MAX_TAG_LENGTH]
        key = tag.lower()
        if tag and key not in seen:
            seen.add(key)
            tags.append(tag)
        if len(tags) == MAX_TAGS:
            break
    return tags
