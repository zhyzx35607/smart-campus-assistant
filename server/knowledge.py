"""Clause-level policy retrieval and grounded, extractive answers."""

import json
from collections import defaultdict
from pathlib import Path
from threading import Lock

from .provider import Provider, ProviderError

REFUSAL = "星云大学知识库没有找到足以回答这个问题的条款。"
DOCUMENTS = json.loads(Path(__file__).with_name("policies.json").read_text(encoding="utf-8"))
TERMS = {term for doc in DOCUMENTS for term in doc[2].split()}
ENGLISH = {
    "scholarship": "奖学金",
    "financial aid": "助学金",
    "library": "图书馆",
    "renew": "续借",
    "enrollment": "选课",
    "dorm": "宿舍",
    "exam": "考试",
    "lost and found": "失物",
    "拾到": "失物",
    "study room": "研讨间",
    "teacher": "教师",
    "event": "活动",
}
BROAD = {"申请", "专业", "课程", "确认", "取消", "补办", "临时"}

POLICY_SCHEMA = """
CREATE VIRTUAL TABLE IF NOT EXISTS policies USING fts5(
    doc_id UNINDEXED, title UNINDEXED, article UNINDEXED, text UNINDEXED,
    keywords, passage, tokenize='trigram'
);
"""


def seed_policies(db):
    db.execute("DELETE FROM policies")
    for doc_id, title, terms, section, *clauses in DOCUMENTS:
        for index, clause in enumerate(clauses, 1):
            db.execute(
                "INSERT INTO policies VALUES (?, ?, ?, ?, ?, ?)",
                (doc_id, title, f"{section} · 第{index}条", clause, f" {terms} ", f"{title} {clause}"),
            )


def query_terms(query):
    translated = [term for key, term in ENGLISH.items() if key in query.lower()]
    terms = sorted((term for term in TERMS - BROAD if term in query), key=lambda term: (-len(term), term))
    return list(dict.fromkeys((*terms, *translated)))[:10]


class Knowledge:
    def __init__(self, provider: Provider):
        self.provider = provider
        self.vectors = None
        self.lock = Lock()

    def semantic_rank(self, query, rows):
        if not self.provider.embedding_model or not rows:
            return []
        with self.lock:
            if self.vectors is None:
                self.vectors = self.provider.embed([f"{row['title']} {row['text']}" for row in rows])
            vectors = self.vectors
        probe = self.provider.embed([query])[0]
        if len(probe) != len(vectors[0]):
            raise ProviderError("embedding dimensions changed")
        similarities = [
            (sum(a * b for a, b in zip(probe, vector)), row["rowid"])
            for row, vector in zip(rows, vectors, strict=True)
        ]
        return [rowid for similarity, rowid in sorted(similarities, reverse=True) if similarity >= 0.42][:12]

    def search(self, db, query):
        terms = query_terms(query)
        if not terms or any(word in query for word in ("谁", "today", "who", "老师", "教师")):
            return {"answer": REFUSAL, "citations": []}
        # Spaces make the trigram tokenizer index two-character topic tags.
        expression = " OR ".join(f'keywords:" {term} "' for term in terms)
        candidates = db.execute(
            "SELECT rowid, *, bm25(policies, 0, 0, 0, 0, 4, 1) AS rank "
            "FROM policies WHERE policies MATCH ? ORDER BY rank, rowid LIMIT 18",
            (expression,),
        ).fetchall()
        contextual = [row for row in candidates if any(term in (row["text"] + row["keywords"]) for term in terms)]
        if "考试" in query:
            contextual = [row for row in contextual if "考试" in row["text"] or "考试" in row["title"]]
        candidates = contextual
        scores = defaultdict(float)
        for index, row in enumerate(candidates, 1):
            scores[row["rowid"]] += 1 / (40 + index)
        if self.provider.embedding_model and candidates:
            rows = db.execute("SELECT rowid, title, text FROM policies ORDER BY rowid").fetchall()
            try:
                semantic = self.semantic_rank(query, rows)
            except ProviderError:
                semantic = []
            for index, rowid in enumerate(semantic, 1):
                if rowid in scores:
                    scores[rowid] += 1 / (40 + index)
        selected = sorted(candidates, key=lambda row: -scores[row["rowid"]])[:3]
        citations = [{key: row[key] for key in ("doc_id", "title", "article", "text")} for row in selected]
        answer = "\n".join(f"{row['text']}（《{row['title']}》{row['article']}）" for row in citations)
        return {"answer": answer or REFUSAL, "citations": citations}
