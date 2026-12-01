import json
from pathlib import Path
from turtle import end_fill

import httpx
from openai import AsyncOpenAI
from app.infrastructure.config import settings
import xml.etree.ElementTree as ET


class AiWorker:
    def __init__(self):
        self.api_key_luna = settings.API_SECRET_CLOUD_LUNA
        self.api_key_qwen = settings.API_SECRET_CLOUD_QWEN
        self.url_ai = settings.URL_CLOUD_RU
        self.url_pubmed = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
        self.path_for_prompt = Path(__file__).parent


    async def create_query_with_ai(self, question: str) -> list:
        client = AsyncOpenAI(
                api_key=self.api_key_luna,
                base_url=self.url_ai
            )

        response = await client.chat.completions.create(
            model="openai/gpt-6-luna",
            max_tokens=1500,
            temperature=0.1,
            extra_body={"provider": {"sort": "price"}},
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": (self.path_for_prompt / 'prompt_for_query.md').read_text(encoding="utf-8")
                },
                {
                    "role": "user",
                    "content":question
                }
            ]
        )
        if isinstance(response.choices[0].message.content, str):
            query = json.loads(response.choices[0].message.content)
        return query["search_queries"]


    async def get_idlist_from_pubmed(self, query: list):
        id_to_set = set()
        for prompt in query:
            async with httpx.AsyncClient() as client:
                response = await client.get(self.url_pubmed + "esearch.fcgi", params={
                    "db": "pubmed",
                    "term": prompt,
                    "retmode": "json",
                    "retmax": 10,
                    "sort": "relevance"
                })
                response.raise_for_status()
                articles = response.json()['esearchresult']['idlist']
                for article in articles:
                    id_to_set.add(article)
        idlist = list(id_to_set)
        return idlist


    async def get_xml_from_pubmed(self, idlist: list):
        async with httpx.AsyncClient() as client:
            response = await client.get(url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi",
                params = {
                    "db": "pubmed",
                    "id": ",".join(idlist),
                    "retmode": "xml"
                })
            response.raise_for_status()
            root = ET.fromstring(response.content)

        return root


    async def create_response_with_ai(self, content: dict) -> str | None:
        client = AsyncOpenAI(
                api_key=self.api_key_luna,
                base_url=self.url_ai
            )
        response = await client.chat.completions.create(
                    model="openai/gpt-6-luna",
                    max_tokens=4500,
                    temperature=0.1,
                    extra_body={"provider": {"sort": "price"}},
                    response_format={"type": "text"},
                    messages=[
                        {
                            "role": "system",
                            "content": (self.path_for_prompt / 'prompt_for_response.md').read_text(encoding="utf-8")
                        },
                        {
                            "role": "user",
                            "content": json.dumps(content)
                        }
                    ]
                )
        if response.choices[0].message.content:
            return response.choices[0].message.content
        return None

    async def get_embedding_text(self, article: str):
        client = AsyncOpenAI(
            api_key=self.api_key_qwen,
            base_url=self.url_ai
        )

        response = await client.embeddings.create(
            model="Qwen/Qwen3-Embedding-0.6B",
            input=article
        )

        return response.data[0].embedding

    async def get_embedding_question(self, question: str) -> list[float]:
        client = AsyncOpenAI(
                api_key=self.api_key_qwen,
                base_url=self.url_ai
            )

        response = await client.embeddings.create(
            model='Qwen/Qwen3-Embedding-0.6B',
            input=question
        )

        return response.data[0].embedding
