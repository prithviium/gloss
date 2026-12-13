"""BM25 with Lucene's IDF."""

import math


def idf(num_docs: int, df: int) -> float:
    return math.log(1 + (num_docs - df + 0.5) / (df + 0.5))


def tf_weight(tf: int, doc_len: int, avg_len: float, k1: float, b: float) -> float:
    return tf * (k1 + 1) / (tf + k1 * (1 - b + b * doc_len / avg_len))
