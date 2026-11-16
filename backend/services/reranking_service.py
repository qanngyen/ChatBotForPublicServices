"""Reciprocal rank fusion of lexical and optional semantic rankings."""


def fuse(rankings, top_k):
    scores, items = {}, {}
    for ranking in rankings:
        for rank, (chunk, _) in enumerate(ranking, 1):
            scores[chunk.id] = scores.get(chunk.id, 0) + 1 / (60 + rank)
            items[chunk.id] = chunk
    ids = sorted(scores, key=lambda key: (-scores[key], key))[:top_k]
    return [(items[key], scores[key]) for key in ids]
