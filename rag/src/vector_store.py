# vector_store.py
# This module manages the vector database for embedded documents using FAISS.
# Indexes hybrid embeddings (896-dim) from embeddings.py for efficient similarity search.
# Supports adding documents, querying (vector + BM25 hybrid, multi-query with RRF), reranking, and persistence.

import faiss
import numpy as np
import pickle
import os
from typing import List, Tuple
from langchain_core.documents import Document
from rank_bm25 import BM25Okapi
from collections import defaultdict
from transformers import AutoTokenizer, AutoModelForSequenceClassification
import torch


class VectorStore:
    """
    Vector store using FAISS for semantic search and BM25 for keyword search.
    Supports hybrid retrieval, multi-query RRF fusion, and local reranking.
    """

    def __init__(self, dimension: int = 896, index_path: str = "faiss_index.bin", docs_path: str = "docs.pkl"):
        self.dimension = dimension
        self.index = faiss.IndexFlatL2(dimension)
        self.docs = []
        self.index_path = index_path
        self.docs_path = docs_path
        self.indexed_count = 0
        self.bm25 = None
        self.corpus_texts = []

        # Local reranker (CrossEncoder)
        self.reranker_tokenizer = AutoTokenizer.from_pretrained('cross-encoder/ms-marco-MiniLM-L-6-v2')
        self.reranker_model = AutoModelForSequenceClassification.from_pretrained('cross-encoder/ms-marco-MiniLM-L-6-v2')

    def add_documents(self, embedded_docs: List[Tuple[np.ndarray, Document]]) -> None:
        """
        Add embedded documents (vector + Document objects) to the FAISS index and BM25 corpus.
        """
        if not embedded_docs:
            print("No embedded documents to add.")
            return

        # ✅ Assign stable unique IDs to avoid unhashable issues later
        for i, (_, doc) in enumerate(embedded_docs):
            doc.metadata["id"] = len(self.docs) + i

        embeddings = np.stack([emb for emb, _ in embedded_docs])
        docs_to_add = [doc for _, doc in embedded_docs]

        self.index.add(embeddings.astype('float32'))
        self.docs.extend(docs_to_add)
        self.indexed_count += len(embedded_docs)

        new_texts = [doc.page_content for doc in docs_to_add]
        self.corpus_texts.extend(new_texts)
        self.bm25 = BM25Okapi([text.split() for text in self.corpus_texts])

        print(f"✅ Added {len(embedded_docs)} documents. Total indexed: {self.indexed_count}")

    def vector_search(self, query_embedding: np.ndarray, top_k: int = 5) -> List[Tuple[Document, float]]:
        if self.indexed_count == 0:
            return []

        query_emb = query_embedding.astype('float32').reshape(1, -1)
        distances, indices = self.index.search(query_emb, top_k)

        results = []
        for idx, dist in zip(indices[0], distances[0]):
            if idx < len(self.docs):
                results.append((self.docs[idx], -dist))  # invert since lower distance = higher similarity

        return results

    def bm25_search(self, query: str, top_k: int = 5) -> List[Tuple[Document, float]]:
        if self.bm25 is None:
            return []

        tokenized_query = query.split()
        scores = self.bm25.get_scores(tokenized_query)
        top_indices = np.argsort(scores)[::-1][:top_k]

        results = [(self.docs[idx], scores[idx]) for idx in top_indices]
        return results

    def hybrid_search(self, query: str, query_embedding: np.ndarray, top_k: int = 5, vector_weight: float = 0.7) -> List[Document]:
        """
        Hybrid search using both vector similarity and BM25 keyword relevance.
        Fix: avoid unhashable Document by using a stable document ID.
        """
        vector_results = self.vector_search(query_embedding, top_k * 2)
        bm25_results = self.bm25_search(query, top_k * 2)

        # Combine and weight results
        all_results = [
            (doc, score * vector_weight) for doc, score in vector_results
        ] + [
            (doc, score * (1 - vector_weight)) for doc, score in bm25_results
        ]

        doc_scores = {}

        for rank, (doc, score) in enumerate(all_results, 1):
            doc_id = doc.metadata.get("id", hash(doc.page_content))
            if doc_id not in doc_scores:
                doc_scores[doc_id] = {"doc": doc, "score": 0}
            doc_scores[doc_id]["score"] += score / rank

        fused = sorted(doc_scores.values(), key=lambda x: x["score"], reverse=True)[:top_k]
        return [item["doc"] for item in fused]

    def rerank_documents(self, query: str, docs: List[Document], top_k: int = 5) -> List[Document]:
        """
        Local reranking using CrossEncoder similarity model.
        """
        pairs = [[query, doc.page_content] for doc in docs]
        if not pairs:
            return []

        inputs = self.reranker_tokenizer(pairs, padding=True, truncation=True, return_tensors='pt', max_length=512)
        with torch.no_grad():
            outputs = self.reranker_model(**inputs)
            scores = torch.softmax(outputs.logits, dim=1)[:, 0].cpu().numpy()

        ranked_indices = np.argsort(scores)[::-1][:top_k]
        return [docs[i] for i in ranked_indices]

    def search(self, query: str, query_embedding: np.ndarray, top_k: int = 5, use_hybrid: bool = True, use_rerank: bool = True) -> List[Document]:
        """
        Unified search pipeline: hybrid + reranking
        """
        if use_hybrid:
            results = self.hybrid_search(query, query_embedding, top_k)
        else:
            results = [doc for doc, _ in self.vector_search(query_embedding, top_k)]

        if use_rerank:
            results = self.rerank_documents(query, results, top_k)

        return results

    def save(self) -> None:
        faiss.write_index(self.index, self.index_path)
        with open(self.docs_path, 'wb') as f:
            pickle.dump(self.docs, f)
        with open(self.docs_path.replace('.pkl', '_corpus.pkl'), 'wb') as f:
            pickle.dump(self.corpus_texts, f)
        print(f"✅ Saved index ({self.indexed_count} vectors)")

    def load(self) -> None:
        if os.path.exists(self.index_path) and os.path.exists(self.docs_path):
            self.index = faiss.read_index(self.index_path)
            self.indexed_count = self.index.ntotal
            with open(self.docs_path, 'rb') as f:
                self.docs = pickle.load(f)
            corpus_path = self.docs_path.replace('.pkl', '_corpus.pkl')
            if os.path.exists(corpus_path):
                with open(corpus_path, 'rb') as f:
                    self.corpus_texts = pickle.load(f)
                self.bm25 = BM25Okapi([text.split() for text in self.corpus_texts])
            print(f"✅ Loaded index ({self.indexed_count} vectors)")

    def clear(self) -> None:
        self.index = faiss.IndexFlatL2(self.dimension)
        self.docs = []
        self.corpus_texts = []
        self.bm25 = None
        self.indexed_count = 0
        print("🗑️ Cleared vector store.")