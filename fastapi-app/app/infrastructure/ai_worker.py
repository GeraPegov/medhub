import json
from pathlib import Path
import logging

import httpx
from openai import AsyncOpenAI
import openai
from app.infrastructure.config import settings
import xml.etree.ElementTree as ET
from app.domain.exceptions import (
    APIStatusError,
    APIConnectionError,
    APITimeoutError,
    InvalidAiResponseError,
    InvalidXMLResponseError,
)

logger = logging.getLogger(__name__)

def api_exceptions(func):
    async def wrapper(*args, **kwargs):
        try:
            return await func(*args, **kwargs)
        except openai.APITimeoutError as error:
            logger.warning(f"ai api timeout: {error}")
            raise APITimeoutError(str(error)) from error
        except openai.APIConnectionError as error:
            logger.warning(f"ai api connection: {error}")
            raise APIConnectionError(str(error)) from error
        except openai.APIStatusError as error:
            logger.warning(f"ai api status: {error}")
            raise APIStatusError(str(error)) from error
    return wrapper

def pubmed_exceptions(func):
    async def wrapper(*args, **kwargs):
        try:
            return await func(*args, **kwargs)
        except httpx.TimeoutException as error:
            logger.warning(f"PubMed timeout: {error}")
            raise APITimeoutError(str(error)) from error
        except httpx.RequestError as error:
            logger.error(f"PubMed request: {error}")
            raise APIConnectionError(str(error)) from error
        except httpx.HTTPStatusError as error:
            logger.error(f"PubMed status: {error}")
            raise APIStatusError(str(error)) from error
        except ET.ParseError as error:
            logger.error(f"PubMed XML parsing: {error}")
            raise InvalidXMLResponseError(str(error)) from error
        except (ValueError, KeyError) as error:
            logger.error(f"PubMed json: {error}")
            raise InvalidAiResponseError(str(error)) from error
    return wrapper

class AiWorker:
    def __init__(self):
        self.api_key_luna = settings.API_SECRET_CLOUD_LUNA
        self.api_key_qwen = settings.API_SECRET_CLOUD_QWEN
        self.url_ai = settings.URL_CLOUD_RU
        self.url_pubmed = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
        self.path_for_prompt = Path(__file__).parent

    @api_exceptions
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
        try:
            response = json.loads(response.choices[0].message.content)["search_queries"]
            if isinstance(str, response):
                return [response]
            return response
        except (TypeError, ValueError, KeyError) as error:
            logger.error(f"ai query json: {error}")
            raise InvalidAiResponseError(str(error)) from error

    @pubmed_exceptions
    async def get_idlist_from_pubmed(self, query: list):
        id_set = set()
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
                pmids = response.json()['esearchresult']['idlist']
                for pmid in pmids:
                    id_set.add(int(pmid))
        return id_set


    @pubmed_exceptions
    async def get_xml_from_pubmed(self, idlist: list):
        async with httpx.AsyncClient() as client:
            response = await client.get(url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi",
                params = {
                    "db": "pubmed",
                    "id": ",".join(map(str, idlist)),
                    "retmode": "xml"
                })
            response.raise_for_status()
            return ET.fromstring(response.content)

    @api_exceptions
    async def create_response_with_ai(self, articles: dict) -> str | None:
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
                            "content": json.dumps(articles)
                        }
                    ]
                )
        choice = response.choices[0]
        content = choice.message.content
        if not content or not content.strip():
            logger.warning(
                f"Empty AI response: {choice.finish_reason}"
            )
            return None
        return content


    @api_exceptions
    async def get_embedding_text(self, article: str) -> list[float]:
        client = AsyncOpenAI(
            api_key=self.api_key_qwen,
            base_url=self.url_ai
        )

        response = await client.embeddings.create(
            model="Qwen/Qwen3-Embedding-0.6B",
            input=article
        )

        return response.data[0].embedding

    @api_exceptions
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

