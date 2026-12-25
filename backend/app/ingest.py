import re
from itertools import groupby, zip_longest
from pathlib import Path

from docling.chunking import HybridChunker
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling_core.transforms.chunker.hierarchical_chunker import (
    ChunkingDocSerializer,
    ChunkingSerializerProvider,
)
from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer
from docling_core.transforms.serializer.markdown import MarkdownTableSerializer
from PIL import Image, ImageOps
from transformers import AutoTokenizer

from app import config

IMAGE_TYPES = {".png", ".jpg", ".jpeg"}
SUPPORTED_TYPES = {".pdf", ".docx", ".pptx"} | IMAGE_TYPES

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

MIN_BLOCK_WIDTH = 0.25
MIN_SIDE_HEIGHT = 0.15
ROW_TOLERANCE = 6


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
    return prov.page_no if prov else 0  # 0 means no page number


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


def position(doc, node):
    prov = getattr(node, "prov", None)
    if prov:
        box = locate(doc, prov[0])[0]
        return prov[0].page_no, box.t, box.l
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
            item.level = 2
        elif number:
            item.level = len(number.group(1).split("."))


class MarkdownTables(ChunkingSerializerProvider):
    def get_serializer(self, doc):
        return ChunkingDocSerializer(
            doc=doc, table_serializer=MarkdownTableSerializer()
        )


def fix_minus(text):
    return re.sub(r"[\ufffd\x00-\x08\x0e-\x1f]\s*(?=\d)", "-", text)


def get_chunks(doc, filename, is_pdf):
    column_pages = set()
    if is_pdf:  # layout rules are only for PDFs
        if config.COLUMN_MODE == "auto":
            column_pages = find_column_pages(doc)
            if not column_pages:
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

    return [{
        "text": fix_minus(chunker.contextualize(chunk=chunk)),
        "filename": filename,
        "page": page_of(chunk),
        "type": "table" if any(i.label == "table" for i in chunk.meta.doc_items) else "text",
    } for chunk in ordered]


def save_image(image, name):
    rgba = image.convert("RGBA")
    flat = Image.new("RGB", rgba.size, "white")  # no black transparency
    flat.paste(rgba, mask=rgba.getchannel("A"))
    flat.thumbnail((1024, 1024))
    path = config.FIGURE_DIR / f"{name}.png"
    flat.save(path)
    return str(path)


def get_figures(doc, file_path):
    figures = []
    prefix = f"{file_path.stem}_{file_path.suffix[1:]}"
    for number, picture in enumerate(doc.pictures, start=1):
        image = picture.get_image(doc)
        if image is None or min(image.size) < 100:
            continue
        page = picture.prov[0].page_no if picture.prov else 0
        figures.append({
            "filename": file_path.name,
            "page": page,
            "image_path": save_image(image, f"{prefix}_p{page}_{number}"),
            "caption": picture.caption_text(doc),
        })
    return figures


def parse_document(path):
    file_path = Path(path)
    suffix = file_path.suffix.lower()

    if suffix in IMAGE_TYPES:  # the whole file is one figure
        with Image.open(file_path) as image:
            upright = ImageOps.exif_transpose(image)
            saved = save_image(upright, f"{file_path.stem}_{suffix[1:]}")
        return [], [{"filename": file_path.name, "page": 0,
                     "image_path": saved, "caption": ""}]

    doc = converter.convert(file_path).document
    chunks = get_chunks(doc, file_path.name, suffix == ".pdf")
    return chunks, get_figures(doc, file_path)


parse_pdf = parse_document  # keeps the older test scripts working