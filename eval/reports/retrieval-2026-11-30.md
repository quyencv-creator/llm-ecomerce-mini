# Retrieval baseline — 2026-11-30

24 labeled questions (eval/cases/rag_retrieval.yaml), 30 chunks, embeddings: paraphrase-multilingual-MiniLM-L12-v2.

| mode | recall@1 | MRR | misses |
|---|---|---|---|
| vector | 0.62 | 0.62 | rag_ret_03, rag_ret_04, rag_ret_05, rag_ret_09, rag_ret_10, rag_ret_14, rag_ret_16, rag_ret_20, rag_ret_22 |
| fts | 0.50 | 0.50 | rag_ret_01, rag_ret_03, rag_ret_05, rag_ret_09, rag_ret_10, rag_ret_12, rag_ret_13, rag_ret_16, rag_ret_17, rag_ret_19, rag_ret_21, rag_ret_24 |
| hybrid | 0.71 | 0.71 | rag_ret_05, rag_ret_09, rag_ret_10, rag_ret_12, rag_ret_13, rag_ret_20, rag_ret_24 |

| mode | recall@3 | MRR | misses |
|---|---|---|---|
| vector | 0.83 | 0.72 | rag_ret_04, rag_ret_09, rag_ret_14, rag_ret_20 |
| fts | 0.75 | 0.60 | rag_ret_03, rag_ret_09, rag_ret_10, rag_ret_12, rag_ret_17, rag_ret_24 |
| hybrid | 0.88 | 0.79 | rag_ret_09, rag_ret_10, rag_ret_12 |

| mode | recall@5 | MRR | misses |
|---|---|---|---|
| vector | 0.92 | 0.74 | rag_ret_09, rag_ret_20 |
| fts | 0.83 | 0.62 | rag_ret_09, rag_ret_10, rag_ret_12, rag_ret_24 |
| hybrid | 0.96 | 0.81 | rag_ret_09 |

