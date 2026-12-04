import asyncio
import json

from app.domain.exceptions import InvalidAiResponseError
from app.infrastructure.ai_worker import AiWorker
from sklearn.metrics.pairwise import cosine_similarity
import numpy as np
from app.infrastructure.database.repositories.qdrant_repository import QdrantRepository
from qdrant_client import models

class AiService:
    def __init__(self, ai_worker: AiWorker):
        self.ai_worker = ai_worker
        self.qdrant = QdrantRepository()

    # async def check_exists_article_id(self, )

    async def get_vectors_and_articles_from_pubmed(self, missing_ids):
        root = await self.ai_worker.get_xml_from_pubmed(missing_ids)

        articles_objects = root.findall('PubmedArticle')
        articles = {}
        task_group = []
        for num in range(len(articles_objects)):
            pmid = articles_objects[num].findtext("MedlineCitation/PMID")
            title = articles_objects[num].findtext('MedlineCitation/Article/ArticleTitle')
            contents = articles_objects[num].findall('MedlineCitation/Article/Abstract/AbstractText')
            if len(contents) == 0:
                continue
            abstract = []
            for content in contents:
                if "Label" in content.attrib and content.text:
                    abstract.extend([content.attrib['Label'], content.text])
                else:
                    abstract.append(content.text)
            articles[len(articles)] = {'pmid': pmid, 'title': title, 'abstract': abstract}
            task_group.append(self.ai_worker.get_embedding_text(f"{json.dumps([title, abstract], ensure_ascii=False)}"))
        vectors = await asyncio.gather(*task_group)
        if not vectors:
            return {}, []
        return articles, vectors


    async def answer_pubmed(self, question: str):
        query = await self.ai_worker.create_query_with_ai(question)
        id_set = await self.ai_worker.get_idlist_from_pubmed(query)
        #missing_ids - pmid статей, которых нет в qdrant, idlist - полный список всех статей которые пришли от PubMed
        missing_ids, list_articles_from_qdrant = await self.qdrant.get_missing_article_ids(id_set)
        vectors = []
        articles = {}
        if missing_ids:
            articles, vectors = await self.get_vectors_and_articles_from_pubmed(missing_ids)

        if list_articles_from_qdrant:
            for article in list_articles_from_qdrant:
                vectors.append(article['vector'])
                articles[len(articles)] = article


        question_vector = await self.ai_worker.get_embedding_question(question)
        cosine = self.check_cosine(question_vector, vectors)
        for num in range(len(cosine)):
            articles[num]['vector'] = vectors[num]
            if cosine[num]<0.4:
                del articles[num]
        await self.save_to_qdrant(articles)
        articles['main_question'] = question
        response = await self.ai_worker.create_response_with_ai(articles)
        if not response:
            raise InvalidAiResponseError("empty response from ai")
        return response



    def check_cosine(self, question_vector: list[float], article_vector: list[list[float]]):
        score = cosine_similarity(
            np.array([question_vector]),
            np.array(article_vector)
        )[0]
        return score

    async def save_to_qdrant(self, articles: dict):
        points_list = []
        for values in articles.values():
            points_list.append(models.PointStruct(
                id=int(values["pmid"]),
                vector=values['vector'],
                payload={
                    "title": values["title"],
                    "abstract": values["abstract"]
                }
            ))

        await self.qdrant.add_records(points_list)
