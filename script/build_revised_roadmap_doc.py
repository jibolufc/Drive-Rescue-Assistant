#!/usr/bin/env python3
"""Build the reviewable DOCX version of the revised product roadmap."""

from pathlib import Path

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs" / "REVISED_PRODUCT_ROADMAP_DRAFT.md"
OUTPUT = ROOT / "docs" / "Drive_Rescue_Assistant_Revised_Roadmap_Draft.docx"

BLUE = RGBColor(46, 116, 181)
DARK_BLUE = RGBColor(31, 77, 120)
MUTED = RGBColor(90, 98, 108)
LIGHT_BLUE = "E8EEF5"
LIGHT_GRAY = "F2F4F7"


def set_font(run, size=11, bold=False, italic=False, color=None):
    run.font.name = "Calibri"
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), "Calibri")
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), "Calibri")
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    if color is not None:
        run.font.color.rgb = color


def configure_styles(doc):
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.25

    styles = {
        "Title": (26, DARK_BLUE, 0, 8),
        "Subtitle": (12, MUTED, 0, 16),
        "Heading 1": (16, BLUE, 18, 10),
        "Heading 2": (13, BLUE, 14, 7),
        "Heading 3": (12, DARK_BLUE, 10, 5),
    }
    for name, (size, color, before, after) in styles.items():
        style = doc.styles[name]
        style.font.name = "Calibri"
        style.font.size = Pt(size)
        style.font.color.rgb = color
        style.font.bold = name != "Subtitle"
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True

    callout = doc.styles.add_style("Decision Callout", WD_STYLE_TYPE.PARAGRAPH)
    callout.font.name = "Calibri"
    callout.font.size = Pt(11)
    callout.font.bold = True
    callout.font.color.rgb = DARK_BLUE
    callout.paragraph_format.left_indent = Inches(0.18)
    callout.paragraph_format.right_indent = Inches(0.18)
    callout.paragraph_format.space_before = Pt(8)
    callout.paragraph_format.space_after = Pt(10)
    callout.paragraph_format.line_spacing = 1.25


def shade_paragraph(paragraph, fill):
    p_pr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    p_pr.append(shd)


def create_numbering(doc, number_format, level_text, start=1):
    numbering = doc.part.numbering_part.element
    abstract_ids = [
        int(node.get(qn("w:abstractNumId")))
        for node in numbering.findall(qn("w:abstractNum"))
    ]
    num_ids = [
        int(node.get(qn("w:numId")))
        for node in numbering.findall(qn("w:num"))
    ]
    abstract_id = max(abstract_ids, default=-1) + 1
    num_id = max(num_ids, default=0) + 1

    abstract = OxmlElement("w:abstractNum")
    abstract.set(qn("w:abstractNumId"), str(abstract_id))
    multi = OxmlElement("w:multiLevelType")
    multi.set(qn("w:val"), "singleLevel")
    abstract.append(multi)

    level = OxmlElement("w:lvl")
    level.set(qn("w:ilvl"), "0")
    start_node = OxmlElement("w:start")
    start_node.set(qn("w:val"), str(start))
    level.append(start_node)
    fmt = OxmlElement("w:numFmt")
    fmt.set(qn("w:val"), number_format)
    level.append(fmt)
    text = OxmlElement("w:lvlText")
    text.set(qn("w:val"), level_text)
    level.append(text)
    suffix = OxmlElement("w:suff")
    suffix.set(qn("w:val"), "tab")
    level.append(suffix)
    justification = OxmlElement("w:lvlJc")
    justification.set(qn("w:val"), "left")
    level.append(justification)

    p_pr = OxmlElement("w:pPr")
    tabs = OxmlElement("w:tabs")
    tab = OxmlElement("w:tab")
    tab.set(qn("w:val"), "num")
    tab.set(qn("w:pos"), "540")
    tabs.append(tab)
    p_pr.append(tabs)
    ind = OxmlElement("w:ind")
    ind.set(qn("w:left"), "540")
    ind.set(qn("w:hanging"), "270")
    p_pr.append(ind)
    level.append(p_pr)
    abstract.append(level)
    numbering.append(abstract)

    num = OxmlElement("w:num")
    num.set(qn("w:numId"), str(num_id))
    abstract_ref = OxmlElement("w:abstractNumId")
    abstract_ref.set(qn("w:val"), str(abstract_id))
    num.append(abstract_ref)
    numbering.append(num)
    return num_id


def apply_numbering(paragraph, num_id):
    p_pr = paragraph._p.get_or_add_pPr()
    num_pr = OxmlElement("w:numPr")
    level = OxmlElement("w:ilvl")
    level.set(qn("w:val"), "0")
    number = OxmlElement("w:numId")
    number.set(qn("w:val"), str(num_id))
    num_pr.append(level)
    num_pr.append(number)
    p_pr.append(num_pr)
    paragraph.paragraph_format.space_after = Pt(4)
    # Named override: roadmap lists stay compact enough to keep each decision readable.
    paragraph.paragraph_format.line_spacing = 1.15
    paragraph.paragraph_format.keep_together = True


def add_inline_runs(paragraph, text):
    parts = text.split("**")
    for index, part in enumerate(parts):
        if not part:
            continue
        run = paragraph.add_run(part)
        set_font(run, bold=index % 2 == 1)


def add_footer(section):
    paragraph = section.footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = paragraph.add_run("Drive Rescue Assistant | Revised roadmap draft")
    set_font(run, size=9, color=MUTED)
    run = paragraph.add_run("  |  Page ")
    set_font(run, size=9, color=MUTED)
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    paragraph._p.append(field)


def logical_markdown_lines(raw_lines):
    """Join source wrapping while preserving Markdown block boundaries."""
    output = []
    active = None

    def flush():
        nonlocal active
        if active is not None:
            output.append(active)
            active = None

    for raw in raw_lines:
        hard_break = raw.endswith("  ")
        text = raw.strip()
        if not text:
            flush()
            output.append("")
            continue

        numbered = len(text) > 2 and text[0].isdigit() and ". " in text[:4]
        block_start = text.startswith(("#", "- ", "**")) or numbered

        if text.startswith("> "):
            if active and active.startswith("> "):
                active += " " + text[2:]
            else:
                flush()
                active = text
        elif block_start:
            flush()
            active = text
        elif active and active.startswith("#"):
            flush()
            active = text
        elif active is None:
            active = text
        else:
            active += " " + text

        if hard_break:
            flush()

    flush()
    return output


def build():
    lines = logical_markdown_lines(SOURCE.read_text(encoding="utf-8").splitlines())
    doc = Document()
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(0.8)
    section.right_margin = Inches(1.0)
    section.bottom_margin = Inches(1.05)
    section.left_margin = Inches(1.0)
    section.header_distance = Inches(0.492)
    section.footer_distance = Inches(0.492)
    configure_styles(doc)
    add_footer(section)
    bullet_num_id = create_numbering(doc, "bullet", "•")

    index = 0
    in_quote = False
    active_number_id = None
    previous_was_number = False
    while index < len(lines):
        raw = lines[index].rstrip()
        text = raw.strip()
        if not text:
            in_quote = False
            previous_was_number = False
            index += 1
            continue

        if text.startswith("# "):
            p = doc.add_paragraph(style="Title")
            run = p.add_run(text[2:])
            set_font(run, size=26, bold=True, color=DARK_BLUE)
        elif text.startswith("## "):
            p = doc.add_paragraph(text[3:], style="Heading 1")
            if text == "## 9. Approval Decisions":
                p.paragraph_format.page_break_before = True
        elif text.startswith("### "):
            doc.add_paragraph(text[4:], style="Heading 2")
        elif text.startswith("> "):
            p = doc.add_paragraph(style="Decision Callout")
            shade_paragraph(p, LIGHT_BLUE)
            add_inline_runs(p, text[2:])
            in_quote = True
        elif text.startswith("- "):
            p = doc.add_paragraph()
            apply_numbering(p, bullet_num_id)
            add_inline_runs(p, text[2:])
        elif len(text) > 2 and text[0].isdigit() and ". " in text[:4]:
            if not previous_was_number:
                active_number_id = create_numbering(doc, "decimal", "%1.")
            p = doc.add_paragraph()
            apply_numbering(p, active_number_id)
            add_inline_runs(p, text.split(". ", 1)[1])
            previous_was_number = True
        elif text.startswith("**") and text.endswith("**  "):
            p = doc.add_paragraph(style="Subtitle")
            add_inline_runs(p, text[:-2])
        else:
            if in_quote:
                p = doc.paragraphs[-1]
                p.add_run(" ")
                add_inline_runs(p, text.lstrip("> "))
            else:
                p = doc.add_paragraph()
                add_inline_runs(p, text)
        if not (len(text) > 2 and text[0].isdigit() and ". " in text[:4]):
            previous_was_number = False
        index += 1

    core_promise = next(
        (p for p in doc.paragraphs if p.text.startswith("Understand what is readable")),
        None,
    )
    if core_promise is not None:
        shade_paragraph(core_promise, LIGHT_BLUE)

    status = next(
        (p for p in doc.paragraphs if "Not approved for implementation" in p.text),
        None,
    )
    if status is not None:
        shade_paragraph(status, LIGHT_GRAY)

    doc.core_properties.title = "Drive Rescue Assistant Revised Product Roadmap"
    doc.core_properties.subject = "Draft direct-transfer and My Drives roadmap for owner review"
    doc.core_properties.author = "Drive Rescue Assistant"
    doc.save(OUTPUT)
    print(OUTPUT)


if __name__ == "__main__":
    build()
