"""Locate regions and source spans without running a language model."""

import re
import unicodedata
from bisect import bisect_left, bisect_right

LAYOUT_KEY = "_rag_layout"
HEADING = re.compile(
    r"^(?P<label>phụ lục|mẫu(?: số)?|phần|chương|tiểu mục|mục|điều|khoản)\s+"
    r"(?P<number>[0-9]+[a-zđ]?|[IVXLCDM]+)"
    r"(?=$|[\s.:–-])(?P<tail>.*)$", re.I,
)
CLAUSE = re.compile(r"^([0-9]+[a-zđ]?)\s*[.)](?:\s|$)", re.I)
POINT = re.compile(r"^([a-zđ]\d*)\)(?:\s|$)", re.I)
GENERAL = re.compile(r"^(quy định chung|nguyên tắc chung|phạm vi điều chỉnh|giải thích từ ngữ)\b", re.I)
PROCEDURE = re.compile(r"^(?:(?:trình tự|thủ tục|quy trình)\b|cấp(?: lại| mới| đổi)?\b|đăng ký\b|"
                       r"gia hạn\b|điều chỉnh\b|chuyển mục đích\b|thu hồi\b)", re.I)
BODY_REFERENCE = re.compile(r"^(?:của|và|Điều|Luật|Nghị định|Quyết định|Thông tư|ban hành kèm theo)\b", re.I)
EXTERNAL_DOCUMENT = re.compile(r"^\s*(?:của\s+)?(?:luật|nghị định|nghị quyết|quyết định|thông tư)\b(?!\s+này\b)", re.I)
CODE = re.compile(r"\b\d{1,6}/(?:\d{4}/)?[A-ZĐ]{2,}(?:[-/][A-ZĐ0-9]+)+\b", re.I)
REFERENCE = re.compile(
    r"\b(?:(?:điểm\s+(?P<point>[a-zđ]\d*)\s+)?(?:khoản\s+(?P<clause>\d+[a-zđ]?)\s+)?"
    r"điều\s+(?P<article>\d+[a-zđ]?|này)|mẫu\s+số\s+(?P<form>\d+[a-zđ]?)|"
    r"phụ lục\s+(?P<annex>\d+|[IVXLCDM]+))\b", re.I,
)


def legal_title(line):
    title = unicodedata.normalize("NFC", " ".join(line.split()))
    title = re.sub(r"^#{1,6}\s+", "", title)
    return re.sub(r"^\*\*(.*)\*\*$", r"\1", title)


def region_type(title):
    if GENERAL.match(title):
        return "general"
    if PROCEDURE.match(title):
        return "procedure"
    return "unknown"


def references(text, article):
    result = []
    attached_annex = -1
    for match in REFERENCE.finditer(text):
        target = match["article"]
        if target and target.casefold() == "này":
            target = article
        if not target and not match["form"] and not match["annex"]:
            continue
        if match["annex"] and match.start() == attached_annex:
            continue
        # An explicitly named document belongs to this citation only.
        tail = re.split(r"[.;\n]|\b(?:điều|mẫu số)\b", text[match.end():match.end()+115],
                        maxsplit=1, flags=re.I)[0]
        code = CODE.search(tail)
        annex = re.search(r"\bphụ lục\s+(\d+|[IVXLCDM]+)\b", tail, re.I)
        if annex:
            attached_annex = match.end() + annex.start()
        ref = {"citation": (match.group() + (f" {code.group()}" if code else "")),
               "article": target.casefold() if target else None,
               "clause": match["clause"].casefold() if match["clause"] else None,
               "point": match["point"].casefold() if match["point"] else None,
               "form": match["form"].casefold() if match["form"] else None,
               "appendix": (match["annex"] or annex[1]).casefold() if match["annex"] or annex else None,
               "code": code.group().upper() if code else None,
               "external": bool(code or EXTERNAL_DOCUMENT.match(tail))}
        if ref not in result:
            result.append(ref)
    return result


def build_layout(text, page_starts, split, headings=()):
    regions, units = [], []
    article = clause = point = appendix = form = None
    current_parent = chapter_title = chapter_kind = None

    def region(title, kind, parent=None):
        regions.append({"title": title, "kind": kind, "parent": parent})
        return len(regions) - 1

    current = region("", "unknown")
    unit_start = 0
    for line in re.finditer(r"[^\n]+", text):
        title = legal_title(line.group())
        if not title:
            continue
        heading = HEADING.match(title)
        label = heading["label"].casefold() if heading else ""
        if heading and label in ("điều", "khoản", "mục", "chương", "phần", "tiểu mục", "phụ lục"):
            tail = heading["tail"].strip()
            if BODY_REFERENCE.match(tail) or (label == "điều" and tail and tail[0] not in ".:–-"):
                heading, label = None, ""
        if heading and label.startswith("mẫu") and re.match(r"^\s*(tại|theo|ban hành kèm theo)\b", heading["tail"], re.I):
            heading, label = None, ""
        marker = CLAUSE.match(title) if article and not heading else None
        item = POINT.match(title) if article and not heading and not marker else None
        marked_heading = line.start() in headings or bool(re.match(r"^\s*#{1,6}\s", line.group()))
        bare_appendix = title.casefold().rstrip(".:") in ("phụ lục", "biểu mẫu")
        standalone = not (heading or marker or item) and (
            marked_heading or bare_appendix or (title.isupper() and region_type(title) != "unknown"))
        named_subregion = bool((label == "khoản" and region_type(heading["tail"].lstrip(".: –-")) != "unknown")
                               or (marker and PROCEDURE.match(title[marker.end():])))
        boundary = heading or marker or item or standalone
        if not boundary:
            continue
        if line.start() > unit_start:
            units.append((unit_start, line.start(), current, article, clause, point, appendix, form))
        unit_start = line.start()
        if label in ("phần", "chương", "mục", "tiểu mục"):
            chapter_title = title
            chapter_kind = region_type(heading["tail"].lstrip(".: –-"))
            article = clause = point = form = None
            current = current_parent = region(title, chapter_kind)
        elif label == "phụ lục":
            appendix = heading["number"].casefold()
            article = clause = point = form = current_parent = chapter_kind = chapter_title = None
            current = current_parent = region(title, "appendix")
        elif label.startswith("mẫu"):
            form = heading["number"].casefold()
            article = clause = point = None
            current = region(title, "form", current_parent)
        elif label == "điều":
            article = heading["number"].casefold()
            clause = point = form = None
            kind = region_type(heading["tail"].lstrip(".: –-"))
            if kind == "unknown":
                kind = "general" if chapter_kind == "general" else "appendix" if appendix else "unknown"
            current = region(title, kind, current_parent)
        elif label == "khoản" or marker:
            clause = (heading["number"] if heading else marker[1]).casefold()
            point = None
            while regions[current]["parent"] is not None and regions[current].get("clause"):
                current = regions[current]["parent"]
            if named_subregion:
                kind = region_type(heading["tail"].lstrip(".: –-") if heading else title[marker.end():])
                current = region(title, kind, current)
                regions[current]["clause"] = clause
        elif item:
            point = item[1].casefold()
        elif standalone:
            # Titles on a separate line commonly follow a bare chapter label.
            chapter_kind = region_type(title)
            if bare_appendix:
                article = clause = point = form = appendix = chapter_title = None
                current = current_parent = region(title, "appendix")
            elif article is None and chapter_title and not marked_heading:
                regions[current]["title"] += f" · {title}"
                regions[current]["kind"] = chapter_kind
            else:
                article = clause = point = None
                current = current_parent = region(title, chapter_kind)
    units.append((unit_start, len(text), current, article, clause, point, appendix, form))

    spans, passages = [], []
    for unit, (start, end, region_id, article, clause, point, appendix, form) in enumerate(units):
        body = text[start:end].strip()
        if not body:
            continue
        locator = " · ".join(label for label in (
            f"Phụ lục {appendix.upper()}" if appendix else None,
            f"Điều {article}" if article else None, f"Khoản {clause}" if clause else None,
            f"Điểm {point}" if point else None, f"Mẫu số {form}" if form else None,
        ) if label)
        # The leading heading is a locator, not a reference back to itself.
        first, _, rest = body.partition("\n")
        match = HEADING.match(legal_title(first))
        if (match and not BODY_REFERENCE.match(match["tail"].strip())
                and not (match["label"].casefold() == "điều" and match["tail"].strip()
                         and match["tail"].strip()[0] not in ".:–-")):
            body_to_scan = match["tail"].lstrip(".: –-") + "\n" + rest
        else:
            body_to_scan = body
        links = references(body_to_scan, article)
        cuts = [start, *page_starts[bisect_right(page_starts, start):bisect_left(page_starts, end)], end]
        for left, right in zip(cuts, cuts[1:]):
            for offset, passage in split(text[left:right]):
                pos = left + offset
                page = bisect_right(page_starts, pos) if page_starts else None
                spans.append({"region": region_id, "unit": unit, "start": pos, "end": pos + len(passage),
                              "page": page, "section": locator, "article": article, "clause": clause,
                              "point": point, "appendix": appendix, "form": form, "references": links})
                passages.append(passage)
    return {"regions": regions, "spans": spans, "reference_version": 2}, passages


def chunk_location(document, position):
    layout = document.metadata_fields.get(LAYOUT_KEY, {})
    spans = layout.get("spans", [])
    if position >= len(spans):
        return {}, {}
    span = spans[position]
    return span, layout["regions"][span["region"]]
