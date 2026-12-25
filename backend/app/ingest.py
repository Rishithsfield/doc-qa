from itertools import groupby, zip_longest
from pathlib import Path

from docling.chunking import HybridChunker
import re
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer
from transformers import AutoTokenizer
from docling_core.transforms.chunker.hierarchical_chunker import (
    ChunkingDocSerializer,
    ChunkingSerializerProvider,
)
from docling_core.transforms.serializer.markdown import MarkdownTableSerializer

from app import config

options = PdfPipelineOptions()
options.do_ocr = False
options.generate_picture_images = True
options.images_scale = 2.0

converter = DocumentConverter(
    format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
)

tokenizer = HuggingFaceTokenizer(
    tokenizer=AutoTokenizer.from_pretrained("nomic-ai/nomic-embed-text-v1.5"),
    max_tokens=512,
)

# Column detection rules (fractions of page size); adjust if needed
MIN_BLOCK_WIDTH = 0.25   # ignores short items such as dates and links
MIN_SIDE_HEIGHT = 0.15   # each column needs this much text


def locate(doc, prov):
    size = doc.pages[prov.page_no].size
    box = prov.bbox.to_top_left_origin(size.height)
    if box.r <= size.width * 0.55:
        side = "left"
    elif box.l >= size.width * 0.45:
        side = "right"
    else:
        side = "full"
    return box, size, side


def find_column_pages(doc):
    heights = {}
    for item, _ in doc.iterate_items():
        for prov in getattr(item, "prov", []):
            box, size, side = locate(doc, prov)
            if side != "full" and (box.r - box.l) / size.width >= MIN_BLOCK_WIDTH:
                page = heights.setdefault(prov.page_no, {"left": 0, "right": 0})
                page[side] += (box.b - box.t) / size.height
    return {n for n, h in heights.items() if min(h.values()) >= MIN_SIDE_HEIGHT}


def first_prov(chunk):
    for item in chunk.meta.doc_items:
        if item.prov:
            return item.prov[0]
    return None


def page_of(chunk):
    prov = first_prov(chunk)
    return prov.page_no if prov else 0


def alternate_columns(doc, chunks):
    ordered, left, right = [], [], []

    def flush():
        for pair in zip_longest(left, right):
            ordered.extend(c for c in pair if c is not None)
        left.clear()
        right.clear()

    for chunk in sorted(chunks, key=lambda c: locate(doc, first_prov(c))[0].t):
        side = locate(doc, first_prov(chunk))[2]
        if side == "left":
            left.append(chunk)
        elif side == "right":
            right.append(chunk)
        else:
            flush()
            ordered.append(chunk)
    flush()
    return ordered

ROW_TOLERANCE = 6  # items this close vertically (in points) share a row


def position(doc, node):
    prov = getattr(node, "prov", None)
    if prov:
        box = locate(doc, prov[0])[0]
        return prov[0].page_no, box.t, box.l
    # groups such as lists take the position of their first child
    found = [position(doc, child.resolve(doc)) for child in node.children]
    found = [p for p in found if p]
    return min(found) if found else None


def sort_by_position(doc):
    placed = [(position(doc, ref.resolve(doc)) or (0, 0, 0), ref)
              for ref in doc.body.children]
    placed.sort(key=lambda x: x[0])

    rows = []
    for pos, ref in placed:
        start = rows[-1][0][0] if rows else None
        if start and start[0] == pos[0] and pos[1] - start[1] <= ROW_TOLERANCE:
            rows[-1].append((pos, ref))
        else:
            rows.append([(pos, ref)])

    doc.body.children = [
        ref for row in rows for _, ref in sorted(row, key=lambda x: x[0][2])
    ]

def set_heading_levels(doc):
    for item in doc.texts:
        if item.label != "section_header":
            continue
        text = item.text.lstrip()
        number = re.match(r"(\d+(?:\.\d+)*)[.)]?\s", text)
        if text.startswith(("•", "·")):
            item.level = 2  # bulleted title sits under its section
        elif number:
            item.level = len(number.group(1).split("."))  # 3.1 -> level 2

class MarkdownTables(ChunkingSerializerProvider):
    def get_serializer(self, doc):
        return ChunkingDocSerializer(
            doc=doc, table_serializer=MarkdownTableSerializer()
        )


def fix_minus(text):
    # unreadable or control character directly before a number
    return re.sub(r"[\ufffd\x00-\x08\x0e-\x1f]\s*(?=\d)", "-", text)


def get_chunks(doc, filename):
    auto = config.COLUMN_MODE == "auto"
    column_pages = find_column_pages(doc) if auto else set()
    if auto and not column_pages:
        sort_by_position(doc)
    set_heading_levels(doc)

    chunker = HybridChunker(
        tokenizer=tokenizer,
        merge_peers=not column_pages,
        serializer_provider=MarkdownTables(),
    )

    ordered = []
    for page, group in groupby(chunker.chunk(dl_doc=doc), key=page_of):
        group = list(group)
        ordered += alternate_columns(doc, group) if page in column_pages else group

    print(f"Two-column pages: {sorted(column_pages) or 'none'}")

    return [{
        "text": fix_minus(chunker.contextualize(chunk=chunk)),
        "filename": filename,
        "page": page_of(chunk),
        "type": "table" if any(i.label == "table" for i in chunk.meta.doc_items) else "text",
    } for chunk in ordered]

def get_figures(doc, pdf_path):
    figures = []
    for number, picture in enumerate(doc.pictures, start=1):
        image = picture.get_image(doc)
        if image is None or min(image.size) < 100:
            continue
        image.thumbnail((1024, 1024))
        page = picture.prov[0].page_no if picture.prov else 0
        path = config.FIGURE_DIR / f"{pdf_path.stem}_p{page}_{number}.png"
        image.save(path)
        figures.append({"filename": pdf_path.name, "page": page,
                "image_path": str(path),
                "caption": picture.caption_text(doc)})
    return figures


def parse_pdf(path):
    pdf_path = Path(path)
    doc = converter.convert(pdf_path).document
    return get_chunks(doc, pdf_path.name), get_figures(doc, pdf_path)