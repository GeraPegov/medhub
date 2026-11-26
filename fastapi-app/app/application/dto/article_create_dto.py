from pydantic import BaseModel, Field, field_validator

from app.domain.article_meta import parse_tags


class ArticleCreateDTO(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    preview: str = Field(min_length=10, max_length=300)
    content: str = Field(min_length=10, max_length=10000)
    category: str = Field()
    tags: list[str] = Field(default_factory=list)

    @field_validator("tags", mode="before")
    @classmethod
    def normalize_tags(cls, value):
        if isinstance(value, str):
            return parse_tags(value)
        return value
