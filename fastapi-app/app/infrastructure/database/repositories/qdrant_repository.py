import logging

import httpx
from app.domain.exceptions import APIConnectionError, APIStatusError, APITimeoutError
from app.infrastructure.config import settings
from qdrant_client import AsyncQdrantClient
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

logger = logging.getLogger(__name__)


def qdrant_exceptions(func):
    async def wrapper(*args, **kwargs):
        try:
            return await func(*args, **kwargs)
        except ResponseHandlingException as error:
            if isinstance(error.source, httpx.TimeoutException):
                logger.warning(f"Qdrant timeout: {error}")
                raise APITimeoutError(str(error)) from error
            logger.error(f"Qdrant connection: {error}")
            raise APIConnectionError(str(error)) from error
        except UnexpectedResponse as error:
            logger.error(f"Qdrant status: {error}")
            raise APIStatusError(str(error)) from error
    return wrapper


class QdrantRepository():
    def __init__(self):
        self.client = AsyncQdrantClient(url=settings.QDRANT_URL, api_key=settings.QDRANT_API_KEY)

    @qdrant_exceptions
    async def add_records(self, points_list: list):
        await self.client.upsert(
            collection_name="pubmed_articles",
            points=points_list,
            wait=True
        )


    @qdrant_exceptions
    async def get_missing_article_ids(self, id_set: set) -> tuple[list[int], list[dict]]:
        id_list = list(id_set)

        records = await self.client.retrieve(
                collection_name="pubmed_articles",
                ids=id_list,
                with_payload=True,
                with_vectors=True
            )

        if records:
            articles_list = [{'pmid': record.id, 'vector': record.vector,  'title': record.payload['title'], 'abstract': record.payload['abstract']} for record in records]
            existings_ids = {int(record.id) for record in records}
            unique_ids = id_set-existings_ids
            return list(unique_ids), articles_list
        return id_list, []

