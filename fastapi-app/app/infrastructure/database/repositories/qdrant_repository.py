from app.infrastructure.config import settings
from qdrant_client import AsyncQdrantClient, models

class QdrantRepository():
    def __init__(self):
        self.client = AsyncQdrantClient(url=settings.QDRANT_URL, api_key=settings.QDRANT_API_KEY)

    async def create_collections(self):
        try:
            if not await self.client.collection_exists("pubmed_articles"):
                result = await self.client.create_collection(
                    collection_name="pubmed_articles",
                    vectors_config=models.VectorParams(
                        size=1024,
                        distance=models.Distance.COSINE
                    )
                )
                print(result)
        finally:
            await self.client.close()

    async def add_records(self, points_list: list):
        result = await self.client.upsert(
            collection_name="pubmed_articles",
            points=points_list,
            wait=True
        )
        print(f"add record {result}")

    async def check_records(self, pmid: list):
        result = await self.client.retrieve(
            collection_name="pubmed_articles",
            ids=pmid,
            with_payload=True,
            with_vectors=True
        )
        print(result)

    
    async def get_missing_article_ids(self, id_set: set):
        id_list = list(id_set)
        records = await self.client.retrieve(
                collection_name="pubmed_articles",
                ids=id_list,
                with_payload=True,
                with_vectors=True
            )
        existings_ids = {int(record.id) for record in records}
        unique_ids = id_set-existings_ids
        return list(unique_ids), id_list

