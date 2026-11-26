import pytest
from pydantic import ValidationError

from app.application.dto.article_create_dto import ArticleCreateDTO


def test_article_create_dto_accepts_boundary_lengths():
    dto = ArticleCreateDTO(
        title="abc",
        preview="p" * 10,
        content="x" * 10,
        category="Research",
    )

    assert dto.title == "abc"
    assert dto.content == "x" * 10
    assert dto.category == "Research"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("title", "ab"),
        ("title", "x" * 201),
        ("content", "x" * 9),
        ("content", "x" * 10_001),
        ("preview", "x" * 9),
        ("preview", "x" * 301),
    ],
)
def test_article_create_dto_rejects_out_of_range_text(field: str, value: str):
    data = {
        "title": "Valid title",
        "preview": "Valid preview text.",
        "content": "Valid article content.",
        "category": "Research",
    }
    data[field] = value

    with pytest.raises(ValidationError) as error:
        ArticleCreateDTO(**data)

    assert error.value.errors()[0]["loc"] == (field,)


def test_article_create_dto_parses_tags_from_comma_separated_string():
    dto = ArticleCreateDTO(
        title="Valid title",
        preview="Valid preview text.",
        content="Valid article content.",
        category="Research",
        tags=" sleep , Sleep, routine,,a,b,c,d",
    )

    assert dto.tags == ["sleep", "routine", "a", "b", "c"]
