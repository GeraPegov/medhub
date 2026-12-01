import json

from app.infrastructure.ai_worker import AiWorker
from sklearn.metrics.pairwise import cosine_similarity
import numpy as np

class AiService:
    def __init__(self, ai_worker: AiWorker):
        self.ai_worker = ai_worker

    async def answer_pubmed(self, question: str):
        query = await self.ai_worker.create_query_with_ai(question)
        idlist = await self.ai_worker.get_idlist_from_pubmed(query)
        question_vector = await self.ai_worker.get_embedding_question(question)
        root = await self.ai_worker.get_xml_from_pubmed(idlist)
        articles_objects = root.findall('PubmedArticle')
        articles = {}
        for article in articles_objects:
            pmid = article.findtext("MedlineCitation/PMID")
            title = article.findtext('MedlineCitation/Article/ArticleTitle')
            contents = article.findall('MedlineCitation/Article/Abstract/AbstractText')
            article_list = []
            if len(contents) == 0:
                continue
            for content in contents:
                if content.attrib['Label']:
                    article_list.append({content.attrib['Label']: content.text})
                else:
                    article_list.append(content.text)
            article_vector = await self.ai_worker.get_embedding_text(f"{title}\n{json.dumps(article_list, ensure_ascii=False)}")
            value_cosine = self.check_embedding(question_vector, article_vector)
            articles[pmid] = {title: article_list}
            
            print(value_cosine)

        # return articles

    def check_embedding(self, question_vector: list[float], article_vector: list[float]):
        score = cosine_similarity(
            np.array([question_vector]),
            np.array([article_vector])
        )[0][0]
        return float(score)

