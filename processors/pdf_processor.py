import re
from collections import Counter

from pypdf import PdfReader


def analyze_pdf(path):
    reader = PdfReader(str(path))
    pages = []
    full_text_parts = []

    for i, page in enumerate(reader.pages):
        text = page.extract_text() or ""
        pages.append(
            {
                "page": i + 1,
                "chars": len(text),
                "preview": text[:400].strip(),
            }
        )
        full_text_parts.append(text)

    full_text = "\n".join(full_text_parts)
    words = re.findall(r"[a-zA-Z]{3,}", full_text.lower())
    word_freq = Counter(words).most_common(15)

    charts = []
    if word_freq:
        charts.append(
            {
                "id": "word-freq",
                "type": "bar",
                "title": "Top words in document",
                "labels": [w for w, _ in word_freq],
                "datasets": [{"label": "Occurrences", "data": [c for _, c in word_freq]}],
            }
        )

    if pages:
        charts.append(
            {
                "id": "page-chars",
                "type": "line",
                "title": "Characters per page",
                "labels": [f"Page {p['page']}" for p in pages[:20]],
                "datasets": [
                    {
                        "label": "Characters",
                        "data": [p["chars"] for p in pages[:20]],
                    }
                ],
            }
        )

    metadata = {}
    if reader.metadata:
        for key in ("/Title", "/Author", "/Subject", "/Creator"):
            val = reader.metadata.get(key)
            if val:
                metadata[key.strip("/")] = str(val)

    return {
        "page_count": len(reader.pages),
        "total_chars": len(full_text),
        "word_count": len(words),
        "unique_words": len(set(words)),
        "pages": pages[:10],
        "text_preview": full_text[:2000].strip(),
        "metadata": metadata,
        "charts": charts,
    }
