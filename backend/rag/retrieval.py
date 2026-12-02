"""Rank passages, resolve cross-references and assemble scoped context."""

import math
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from itertools import islice
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import or_, select
from werkzeug.exceptions import HTTPException

from extensions import db
from ingestion.layout import HEADING, LAYOUT_KEY, chunk_location, legal_title, references
from models.knowledge import Chunk, Document
from rag.remote import embed

SHARED_KINDS = {"general", "appendix", "form"}
STOPWORDS = {"cua", "va", "la", "co", "cho", "voi", "theo", "tai", "trong", "duoc", "mot", "cac", "thi"}


def normalized(text):
    folded = unicodedata.normalize("NFKD", text.casefold().replace("đ", "d"))
    return " ".join("".join(c for c in folded if not unicodedata.combining(c)).split())


def terms(text):
    return [word for word in re.findall(r"[a-z]+|\d+[a-z]?", normalized(text)) if word not in STOPWORDS]


def contains_phrase(text, phrase):
    return bool(phrase and re.search(r"(?<!\w)" + re.escape(normalized(phrase)) + r"(?!\w)", normalized(text)))


def cosine(query, vector):
    if not query or len(query) != len(vector):
        return 0
    norm = math.hypot(*query) * math.hypot(*vector)
    return sum(a*b for a, b in zip(query, vector)) / norm if norm else 0


def optional_embed(texts):
    if not texts:
        return []
    try:
        return embed([text[:12_000] for text in texts])
    except HTTPException as error:
        if error.code not in (502, 503):
            raise
        return [None] * len(texts)


def retrieve_field(search, roles, title, field, focus):
    if not search.items:
        return []
    query = f"{title}. {focus}"
    vector, = optional_embed([query])
    return search.context(query, vector, roles, focus=focus, field=field)


def visible_rows(*filters, as_of=None, jurisdiction=None):
    as_of = as_of or datetime.now(timezone(timedelta(hours=7))).date().isoformat()
    metadata = Document.metadata_fields
    query = select(Chunk, Document).join(Document).where(
        metadata["status"].as_string() == "active",
        or_(metadata["pending_upload"].as_string().is_(None), metadata[LAYOUT_KEY].as_string().is_not(None)),
        *filters,
    ).order_by(Chunk.document_id, Chunk.position)
    for chunk, doc in db.session.execute(query):
        fields = doc.metadata_fields
        start, end = fields.get("effective_from"), fields.get("effective_until")
        if (start and start > as_of) or (end and end < as_of):
            continue
        place = fields.get("jurisdiction")
        if jurisdiction and place and normalized(place) != normalized(jurisdiction):
            continue
        yield chunk, doc


@dataclass
class Passage:
    chunk: Chunk
    document: Document
    span: dict
    region: dict

    @property
    def key(self):
        return self.document.id, self.span.get("region", self.chunk.procedure_key or self.chunk.scope)

    @property
    def kind(self):
        return self.region.get("kind", self.chunk.scope)


def source_link(doc, page):
    source = doc.metadata_fields.get("source_url") or f"/api/documents/{doc.id}/file"
    if page is not None:
        return f"/api/documents/{doc.id}/file#page={page}"
    return source


def evidence(chunks, roles=None):
    result = []
    for i, value in enumerate(chunks, 1):
        if isinstance(value, Passage):
            chunk, doc, span, region = value.chunk, value.document, value.span, value.region
        else:
            chunk = value
            doc = db.session.get(Document, chunk.document_id)
            span, region = chunk_location(doc, chunk.position)
        result.append({"chunk_id": chunk.id, "document_id": doc.id, "title": doc.title,
                       "content": chunk.content, "citation": i, "source_url": source_link(doc, span.get("page")),
                       "page_number": span.get("page"), "section": span.get("section") or region.get("title"),
                       "region_title": region.get("title"), "region_type": region.get("kind", chunk.scope),
                       "evidence_type": roles.get(chunk.id, "related") if roles else "related",
                       "jurisdiction": doc.metadata_fields.get("jurisdiction"),
                       "effective_from": doc.metadata_fields.get("effective_from"),
                       "effective_until": doc.metadata_fields.get("effective_until")})
    return result


def reference_id(document_id, ref):
    path = "/".join(str(ref.get(key)) for key in
                    ("article", "clause", "point", "appendix", "form", "code", "external"))
    return str(uuid5(NAMESPACE_URL, f"{document_id}/{path}"))


class Search:
    def __init__(self, rows):
        self.items = [Passage(chunk, doc, *chunk_location(doc, chunk.position)) for chunk, doc in rows]
        self.regions, self.units = defaultdict(list), defaultdict(list)
        self.documents, self.code_docs = defaultdict(list), defaultdict(set)
        self.ids = {item.chunk.id: item for item in self.items}
        self.counts, self.lengths = {}, {}
        frequencies = Counter()
        for item in self.items:
            doc, chunk = item.document, item.chunk
            if item.span and "reference_version" not in doc.metadata_fields.get(LAYOUT_KEY, {}):
                old = item.span.get("references", [])
                first, _, rest = chunk.content.partition("\n")
                heading = HEADING.match(legal_title(first))
                content = rest if heading and heading["label"].casefold() == "phụ lục" else chunk.content
                annexes = [ref for ref in references(content, item.span.get("article"))
                           if ref["appendix"] and not (ref["form"] or ref["article"])
                           and not any(other.get("appendix") == ref["appendix"] for other in old)]
                if annexes:
                    item.span = {**item.span, "references": [*old, *annexes]}
            self.regions[item.key].append(item)
            self.documents[doc.id].append(item)
            if item.span:
                self.units[(doc.id, item.span["unit"])].append(item)
            if code := doc.metadata_fields.get("reference_code"):
                self.code_docs[code.strip().upper()].add(doc.id)
            heading = item.region.get("title") or chunk.procedure_name or chunk.contextual_description
            counts = Counter(terms(" ".join((doc.title, heading, item.span.get("section", ""),
                                             doc.metadata_fields.get("reference_code") or "", chunk.content))))
            frequencies.update(counts.keys())
            self.counts[chunk.id] = counts
            self.lengths[chunk.id] = sum(counts.values())
        total = len(self.items)
        self.average = (sum(self.lengths.values()) / total or 1) if total else 1
        self.idf = {term: math.log1p((total - count + 0.5) / (count + 0.5))
                    for term, count in frequencies.items()}

    def lexical(self, item, query_terms):
        key = item.chunk.id
        counts = self.counts[key]
        length = 0.25 + 0.75 * self.lengths[key] / self.average
        return sum(self.idf[term] * count * 2.2 / (count + 1.2 * length)
                   for term in query_terms if (count := counts.get(term)))

    def rank(self, items, text, vector, *, name="", preferred=(), focus=""):
        query_terms = set(terms(text))
        focus_terms = set(terms(focus))
        preferred = set(preferred)
        scores = []
        for item in items:
            chunk, doc = item.chunk, item.document
            lexical = self.lexical(item, query_terms)
            semantic = max(0, cosine(vector, chunk.vector))
            title = item.region.get("title") or chunk.procedure_name or doc.title
            title_match = bool(name and contains_phrase(title, name))
            if lexical or semantic or title_match:
                score = math.log1p(lexical) + semantic + 2 * title_match + math.log1p(self.lexical(item, focus_terms))
                score += 0.5 * (doc.id in preferred)
                scores.append((score, item))
        return sorted(scores, key=lambda pair: (-pair[0], pair[1].document.id, pair[1].chunk.position))

    def seeds(self, name, text, vector, preferred=()):
        pool = [item for item in self.items if item.kind not in SHARED_KINDS and (not preferred or item.document.id in preferred)]
        ranked = self.rank(pool, text, vector, name=name, preferred=preferred)
        exact_regions = {item.key for _, item in ranked
                         if contains_phrase(item.region.get("title") or item.chunk.procedure_name or item.document.title, name)}
        # An explicit matching heading anchors the main procedure. Supporting documents
        # still enter through references, general provisions and per-field evidence.
        if exact_regions:
            ranked = [(score, item) for score, item in ranked if item.key in exact_regions]
        chosen, seen = [], set()
        for score, item in ranked:
            if chosen and score < ranked[0][0] * 0.55:
                break
            if item.key not in seen:
                chosen.append(item)
                seen.add(item.key)
            if len(chosen) == 3:
                break
        return chosen

    def target(self, origin, ref):
        override = origin.document.metadata_fields.get("_reference_overrides", {}).get(reference_id(origin.document.id, ref))
        if ref.get("external") and not ref.get("code") and not override:
            return []
        doc_ids = ({override} if override else self.code_docs.get(ref["code"], set())
                   if ref["code"] else {origin.document.id})
        if len(doc_ids) != 1:
            return []
        candidates = [item for item in self.documents[next(iter(doc_ids))]
                      if (not ref.get("appendix") or item.span.get("appendix") == ref["appendix"]) and (
            item.span.get("form") == ref["form"] if ref["form"] else
            (not ref["article"] or item.span.get("article") == ref["article"]) and
            (not ref["clause"] or item.span.get("clause") == ref["clause"]) and
            (not ref.get("point") or item.span.get("point") == ref["point"])
        )]
        if len({item.span.get("appendix") for item in candidates}) > 1:
            if origin.document.id in doc_ids:
                candidates = [item for item in candidates if item.span.get("appendix") == origin.span.get("appendix")]
            else:
                return []
        return candidates

    def ancestors(self, item):
        regions = item.document.metadata_fields.get(LAYOUT_KEY, {}).get("regions", [])
        parent = item.region.get("parent")
        while parent is not None:
            yield item.document.id, parent
            parent = regions[parent].get("parent")

    def knowledge(self, seeds, name):
        anchors = {item.key for item in seeds}
        owners = anchors | {key for seed in seeds for key in self.ancestors(seed)}
        documents = {seed.document.id for seed in seeds}
        selected = {}
        for item in self.items:
            if item.kind not in SHARED_KINDS and (
                item.key in anchors or anchors.intersection(self.ancestors(item))
            ):
                selected[item.chunk.id] = "procedure"
            elif item.kind == "general" and (
                contains_phrase(item.chunk.content, name) or
                (item.document.id in documents and (
                    item.region.get("parent") is None or
                    (item.document.id, item.region["parent"]) in owners or
                    item.document.metadata_fields[LAYOUT_KEY]["regions"][item.region["parent"]]["kind"] == "general"
                ))
            ):
                selected[item.chunk.id] = "shared"

        # Follow resolved citations, including external documents and exact forms.
        pending = list(selected)
        seen = set()
        for chunk_id in pending:
            origin = self.ids[chunk_id]
            for ref in origin.span.get("references", []):
                marker = reference_id(origin.document.id, ref)
                if marker in seen:
                    continue
                seen.add(marker)
                for target in self.target(origin, ref):
                    if target.chunk.id not in selected:
                        selected[target.chunk.id] = "shared"
                        pending.append(target.chunk.id)
        return selected

    def context(self, query, vector, roles, *, focus, field=None, priority_order=False):
        ranked = self.rank(self.items, query, vector, focus=focus)
        if not ranked:
            return []
        picked = {}

        def add(items):
            for item in items:
                if len(picked) >= 12:
                    break
                picked.setdefault(item.chunk.id, item)

        top = [item for _, item in ranked[:3]]
        add(top)
        # Reserve space for the applicable provision or form cited by a top hit.
        linked = dict.fromkeys(target.chunk.id for item in top for ref in item.span.get("references", [])
                               for target in self.target(item, ref))
        add(self.ids[chunk_id] for chunk_id in islice(linked, 3))
        add([item for _, item in ranked if roles[item.chunk.id] == "shared" and item.kind == "general"][:1])
        for item in top:
            if field == "required_documents":
                same_list = [other for other in self.regions[item.key] if
                             other.span.get("article") == item.span.get("article") and
                             other.span.get("clause") == item.span.get("clause")]
                add(sorted(same_list, key=lambda other: (abs(other.chunk.position - item.chunk.position),
                                                         other.chunk.position))[:8])
            if item.span:
                add(self.units[(item.document.id, item.span["unit"])])
        add(item for _, item in ranked)
        ordered = list(picked.values()) if priority_order else sorted(
            picked.values(), key=lambda item: (item.document.id, item.chunk.position))
        return evidence(ordered, roles)
