import re
from typing import List

from app.document_processing.extractors import Segment


def chunk_segments(segments: List[Segment], size: int = 1800, overlap: int = 200) -> List[Segment]:
    """Split segments into chunks, keeping page/section for each chunk."""
    out: List[Segment] = []
    for seg in segments:
        text = re.sub(r"[ \t]+", " ", seg.text).strip()
        if len(text) <= size:
            if text:
                out.append(Segment(text, seg.page, seg.section))
            continue
        paras = re.split(r"\n{2,}|(?<=[.!?])\s+(?=[A-Z0-9])", text)
        cur = ""
        for p in paras:
            if len(cur) + len(p) + 1 <= size:
                cur = f"{cur}\n{p}".strip()
                continue
            if cur:
                out.append(Segment(cur, seg.page, seg.section))
                cur = (cur[-overlap:] + "\n" + p).strip() if overlap else p
            else:
                cur = p
            while len(cur) > size * 1.5:  # very long unbroken text
                out.append(Segment(cur[:size], seg.page, seg.section))
                cur = cur[size - overlap:]
        if cur.strip():
            out.append(Segment(cur, seg.page, seg.section))
    return out
