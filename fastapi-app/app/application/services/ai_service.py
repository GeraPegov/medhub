import asyncio
import json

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

    async def answer_pubmed(self, question: str):
        query = await self.ai_worker.create_query_with_ai(question)
        id_set = await self.ai_worker.get_idlist_from_pubmed(query)
        unique_ids, idlist = await self.qdrant.get_missing_article_ids(id_set)
        question_vector = await self.ai_worker.get_embedding_question(question)
        root = await self.ai_worker.get_xml_from_pubmed(unique_ids)

        articles_objects = root.findall('PubmedArticle')
        articles = {}
        task_group = []
        for num in range(len(articles_objects)):

            pmid = articles_objects[num].findtext("MedlineCitation/PMID")
            title = articles_objects[num].findtext('MedlineCitation/Article/ArticleTitle')
            contents = articles_objects[num].findall('MedlineCitation/Article/Abstract/AbstractText')
            article_value = {}
            if len(contents) == 0:
                continue
            attrib_list = []
            for content in contents:
                if "Label" in content.attrib and content.text:
                    attrib_list.extend([content.attrib['Label'], content.text])
                else:
                    attrib_list.append(content.text)
            article_value['article'] = [title, attrib_list]
            task_group.append(self.ai_worker.get_embedding_text(f"{json.dumps(article_value['article'], ensure_ascii=False)}"))
            articles[len(articles)] = {'pmid': pmid, **article_value}

        vectors = await asyncio.gather(*task_group)
        if not vectors:
            return None
        cosine = self.check_cosine(question_vector, vectors)
        for num in range(len(cosine)):
            articles[num]['vector'] = vectors[num]
            if cosine[num]<0.4:
                del articles[num]
        await self.save_to_qdrant(articles)
        articles['main_question'] = question
        response = await self.ai_worker.create_response_with_ai(articles)
        if response:
            return response
        return None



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
                    "title": values["article"][0],
                    "abstract": values["article"][1]
                }
            ))
            print(values["pmid"])

        await self.qdrant.add_records(points_list)
