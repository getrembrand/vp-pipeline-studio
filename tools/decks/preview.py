"""Approximate renderer for QA when LibreOffice Impress is unavailable.

Draws every slide with Pillow (shapes, wrapped text, pictures, tables) using Liberation
Sans, which has Arial's widths and is wider than Calibri, so fit estimates are conservative.
Prints a warning for any text that needs more height or width than its box.
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.util import Emu

DPI = 96
FONT_DIR = Path("/usr/share/fonts/truetype/liberation")
THEME = {
    "TEXT_1": "1A0E2E", "BACKGROUND_1": "FAF7FD", "TEXT_2": "4A3D5E", "BACKGROUND_2": "FFFFFF",
    "ACCENT_1": "B51686", "ACCENT_2": "7F19C2", "ACCENT_3": "0F766E", "ACCENT_4": "B45309",
    "ACCENT_5": "15803D", "ACCENT_6": "BE123C",
}
BG = "FAF7FD"
BORDER = "D9CFE8"
TITLE_BG = Path(__file__).with_name("title-bg.png")
# Montserrat is not installed here. It is wider than Arial, so Liberation Sans widths are
# scaled up by this factor for the fit estimate.
WIDTH_FACTOR = float(__import__("os").environ.get("WIDTH_FACTOR", "1.18"))
# Placeholder text has no size on the slide; these mirror the layouts in build.js.
PLACEHOLDER_STYLE = {
    ("TITLE", "title"): (44, True, "BACKGROUND_2"), ("TITLE", "eyebrow"): (12, True, "ACCENT_1"),
    ("TITLE", "subtitle"): (18, False, "BACKGROUND_1"),
    ("CONTENT", "title"): (28, True, "TEXT_1"), ("CONTENT", "eyebrow"): (12, True, "ACCENT_1"),
    ("STEP", "title"): (28, True, "TEXT_1"), ("STEP", "eyebrow"): (12, True, "ACCENT_1"),
    ("STEP", "body"): (13, False, "TEXT_2"),
}
_fonts = {}


def px(emu):
    return int(round(Emu(emu).inches * DPI))


def font(size_pt, bold):
    key = (round(size_pt, 1), bold)
    if key not in _fonts:
        name = "LiberationSans-Bold.ttf" if bold else "LiberationSans-Regular.ttf"
        _fonts[key] = ImageFont.truetype(str(FONT_DIR / name), int(round(size_pt * DPI / 72)))
    return _fonts[key]


def tw(fnt, value):
    """Estimated width of `value` in Montserrat."""
    return fnt.getlength(value) * WIDTH_FACTOR


def rgb(hex_color):
    return tuple(int(hex_color[i : i + 2], 16) for i in (0, 2, 4))


def resolve(color_format, default):
    try:
        if color_format is None or color_format.type is None:
            return default
        if color_format.theme_color is not None and "NOT" not in str(color_format.theme_color):
            name = str(color_format.theme_color).split(".")[-1].split(" ")[0]
            return THEME.get(name, default)
        return str(color_format.rgb)
    except Exception:
        return default


def blend(fg_hex, alpha):
    fg, bg = rgb(fg_hex), rgb(BG)
    return tuple(int(round(f * alpha + b * (1 - alpha))) for f, b in zip(fg, bg))


def fill_of(shape):
    fill = shape.fill
    if fill.type is None or fill.type != 1:
        return None
    color = resolve(fill.fore_color, None)
    if color is None:
        return None
    alpha_nodes = shape._element.xpath(".//p:spPr/a:solidFill//a:alpha")
    alpha = int(alpha_nodes[0].get("val")) / 100000 if alpha_nodes else 1.0
    return blend(color, alpha)


def layout_lines(paragraphs, width):
    """Wrap paragraphs into lines of (text, font, colour) segments. Returns lines and height."""
    lines, height = [], 0
    for para in paragraphs:
        indent = para["indent"]
        current, current_w = [], 0
        line_h = max((seg[1].size for seg in para["segments"]), default=14) * 1.2
        for text, fnt, color in para["segments"]:
            for i, word in enumerate(text.split(" ")):
                token = word if i == 0 and not current else " " + word if current or i > 0 else word
                token_w = tw(fnt, token)
                if current and current_w + token_w > width - indent:
                    lines.append((current, line_h, indent, para))
                    height += line_h
                    current, current_w = [], 0
                    token, token_w = word, tw(fnt, word)
                if token_w > width - indent:
                    para["too_wide"] = word
                current.append((token, fnt, color))
                current_w += token_w
        lines.append((current, line_h, indent, para))
        height += line_h + para["space_after"]
    return lines, height


def draw_text(draw, shape, layout_name, slide_no, warnings, box=None, default=(14, False, "TEXT_2")):
    frame = shape.text_frame
    if not frame.text.strip():
        return
    if shape.is_placeholder:
        default = PLACEHOLDER_STYLE.get((layout_name, shape.name), default)
    x, y, w, h = box or (px(shape.left), px(shape.top), px(shape.width), px(shape.height))
    paragraphs = []
    for para in frame.paragraphs:
        segments = []
        for run in para.runs:
            size = run.font.size.pt if run.font.size else default[0]
            bold = run.font.bold if run.font.bold is not None else default[1]
            color = resolve(run.font.color, THEME[default[2]])
            segments.append((run.text, font(size, bold), rgb(color)))
        bullet = bool(para._p.xpath("./a:pPr/a:buChar | ./a:pPr/a:buAutoNum"))
        after = para.space_after.pt * DPI / 72 if para.space_after else 0
        paragraphs.append({"segments": segments, "indent": 22 if bullet else 0, "bullet": bullet,
                           "space_after": after, "align": para.alignment})
    lines, total_h = layout_lines(paragraphs, w)
    label = frame.text.strip().replace("\n", " ")[:46]
    if total_h > h + 3:
        warnings.append(f"slide {slide_no}: text needs {total_h:.0f}px, box is {h}px: '{label}'")
    for para in paragraphs:
        if para.get("too_wide"):
            warnings.append(f"slide {slide_no}: word wider than box: '{para['too_wide']}'")

    anchor = frame.vertical_anchor
    anchor_name = str(anchor) if anchor is not None else ""
    body_anchor = shape._element.xpath(".//a:bodyPr/@anchor")
    anchor_name = body_anchor[0] if body_anchor else anchor_name
    cy = y + (h - total_h) / 2 if anchor_name in ("ctr",) or "MIDDLE" in anchor_name else y
    first_of = set()
    for segments, line_h, indent, para in lines:
        line_w = sum(tw(seg[1], seg[0]) for seg in segments)
        align = str(para["align"]) if para["align"] is not None else ""
        cx = x + indent
        if "CENTER" in align:
            cx = x + (w - line_w) / 2
        elif "RIGHT" in align:
            cx = x + w - line_w
        if para["bullet"] and id(para) not in first_of:
            draw.ellipse([x + 6, cy + line_h / 2 - 2, x + 10, cy + line_h / 2 + 2], fill=segments[0][2] if segments else (150, 150, 150))
        first_of.add(id(para))
        for token, fnt, color in segments:
            draw.text((cx, cy + (line_h - fnt.size) / 2 - 1), token, font=fnt, fill=color)
            cx += tw(fnt, token)
        cy += line_h
        if segments is lines[-1][0]:
            continue


def render(path, out_dir):
    pres = Presentation(path)
    width, height = px(pres.slide_width), px(pres.slide_height)
    warnings = []
    for number, slide in enumerate(pres.slides, start=1):
        layout_name = slide.slide_layout.name
        image = Image.new("RGB", (width, height), rgb(BG))
        if layout_name == "TITLE":
            image = Image.open(TITLE_BG).convert("RGB").resize((width, height))
        draw = ImageDraw.Draw(image)
        for shape in list(slide.slide_layout.shapes) + list(slide.shapes):
            if shape in slide.slide_layout.shapes and shape.is_placeholder:
                continue  # layout prompt text is not shown on slides
            x, y, w, h = px(shape.left), px(shape.top), px(shape.width), px(shape.height)
            if x < 0 or y < 0 or x + w > width + 1 or y + h > height + 1:
                warnings.append(f"slide {number}: '{shape.name}' is off the slide")
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                picture = Image.open(__import__("io").BytesIO(shape.image.blob)).convert("RGB")
                image.paste(picture.resize((w, h), Image.LANCZOS), (x, y))
                continue
            if shape.has_table if hasattr(shape, "has_table") else False:
                table = shape.table
                cy = y
                for row in table.rows:
                    cx, row_h = x, px(row.height)
                    for col, cell in zip(table.columns, row.cells):
                        col_w = px(col.width)
                        fake = type("Cell", (), {"text_frame": cell.text_frame, "is_placeholder": False, "_element": cell._tc})()
                        draw_text(draw, fake, layout_name, number, warnings, box=(cx + 8, cy, col_w - 16, row_h))
                        cx += col_w
                    cy += row_h
                    draw.line([x, cy, x + w, cy], fill=rgb(BORDER))
                continue
            if shape.shape_type == MSO_SHAPE_TYPE.LINE or (hasattr(shape, "begin_x")):
                draw.line([x, y, x + w, y + h], fill=rgb("8A7CA3"), width=2)
                continue
            colour = fill_of(shape) if hasattr(shape, "fill") and not shape.is_placeholder else None
            if colour:
                kind = str(getattr(shape, "auto_shape_type", ""))
                if "OVAL" in kind:
                    draw.ellipse([x, y, x + w, y + h], fill=colour)
                else:
                    outline = rgb(BORDER) if colour == (255, 255, 255) else None
                    draw.rounded_rectangle([x, y, x + w, y + h], radius=9, fill=colour, outline=outline)
            if shape.has_text_frame:
                draw_text(draw, shape, layout_name, number, warnings)
        image.save(Path(out_dir) / f"slide-{number:02d}.png")
    return warnings


if __name__ == "__main__":
    found = render(sys.argv[1], sys.argv[2])
    print("\n".join(found) if found else "no fit warnings")
