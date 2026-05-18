from collections import Counter
from pathlib import Path

from PIL import Image, UnidentifiedImageError


def _rgb_to_hex(rgb):
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def analyze_image(path):
    try:
        with Image.open(path) as img:
            img.load()
            original_format = img.format or Path(path).suffix.upper().lstrip(".")
            mode = img.mode
            width, height = img.size

            exif = {}
            raw_exif = img.getexif()
            if raw_exif:
                tag_names = {
                    271: "Make",
                    272: "Model",
                    306: "DateTime",
                    274: "Orientation",
                }
                for tag_id, name in tag_names.items():
                    if tag_id in raw_exif:
                        exif[name] = str(raw_exif[tag_id])

            thumb = img.copy()
            thumb.thumbnail((320, 320))
            thumb_path = Path(path).parent / f"{Path(path).stem}_thumb.jpg"
            thumb.convert("RGB").save(thumb_path, "JPEG", quality=85)

            sample = img.convert("RGB")
            sample.thumbnail((80, 80))
            pixels = list(sample.getdata())
            quantized = [(r // 32 * 32, g // 32 * 32, b // 32 * 32) for r, g, b in pixels]
            top_colors = Counter(quantized).most_common(8)

            labels = []
            values = []
            colors = []
            for (r, g, b), count in top_colors:
                labels.append(_rgb_to_hex((r, g, b)))
                values.append(count)
                colors.append(f"rgba({r},{g},{b},0.85)")

            charts = [
                {
                    "id": "color-palette",
                    "type": "doughnut",
                    "title": "Dominant colors",
                    "labels": labels,
                    "datasets": [
                        {
                            "label": "Pixel share",
                            "data": values,
                            "backgroundColor": colors,
                        }
                    ],
                }
            ]

            aspect = round(width / height, 2) if height else 0
            megapixels = round((width * height) / 1_000_000, 2)

            return {
                "width": width,
                "height": height,
                "format": original_format,
                "mode": mode,
                "aspect_ratio": aspect,
                "megapixels": megapixels,
                "exif": exif,
                "thumb_name": thumb_path.name,
                "charts": charts,
            }
    except UnidentifiedImageError as exc:
        raise ValueError("Could not read image file") from exc
