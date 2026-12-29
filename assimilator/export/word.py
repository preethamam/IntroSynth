"""A draft as a Word file. The file is written directly, because it needs only a few of the many things that Word files can have.

The references are a numbered list, and the citations point to it as Word's own cross-references do. So when the user adds a
reference, Word can count all numbers again (Ctrl+A, then F9).
"""
import io
import re
import zipfile
from xml.sax.saxutils import escape, quoteattr

from .formula import for_word
from .references import ieee
from .text import ranges

SPACES = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"'
OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
MAIN = "application/vnd.openxmlformats-officedocument.wordprocessingml"
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


def _clean(text):
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", "", text)


def run(text, style=""):
    return f'<w:r>{f"<w:rPr>{style}</w:rPr>" if style else ""}<w:t xml:space="preserve">{escape(_clean(text))}</w:t></w:r>' if text else ""


def _cross_reference(number):
    sign = '<w:r><w:fldChar w:fldCharType="{}"/></w:r>'
    return f'{sign.format("begin")}<w:r><w:instrText xml:space="preserve"> REF ref{number} \\r \\h </w:instrText></w:r>{sign.format("separate")}{run(f"[{number}]")}{sign.format("end")}'


def _citation(numbers):
    parts = []
    for first, last in ranges(numbers):
        parts.append(_cross_reference(first) if first == last else f"{_cross_reference(first)}{run('–')}{_cross_reference(last)}")
    return run(", ").join(parts)


def _paragraph(content, style=""):
    return f'<w:p>{f"<w:pPr><w:pStyle w:val={quoteattr(style)}/></w:pPr>" if style else ""}{content}</w:p>'


def document(blocks, numbers, works):
    """The file, and notes for the user."""
    body, links, unknown = [], [], 0
    for block in blocks:
        content = []
        for kind, value in block.parts:
            if kind == "text":
                content.append(value)
            elif kind == "cite":
                if content and isinstance(content[-1], str):
                    content[-1] = re.sub(r"[ \u00a0]+$", "\u00a0", content[-1])  # so that no line begins with the number
                content.append((_citation([numbers[work] for work in value]),))
            elif raised := re.fullmatch(r"\s*\^\s*(?:\{([\w*,.–-]+)\}|(\w))\s*", value):
                content.append((run(raised[1] or raised[2], '<w:vertAlign w:val="superscript"/>'),))
            else:
                formula = for_word(_clean(value))
                unknown += formula is None
                content.append((formula or run(f"${value}$"),))
        body.append(_paragraph("".join(run(part) if isinstance(part, str) else part[0] for part in content), f"Heading{block.level}" if block.level else ""))
    if works:
        body.append(_paragraph(run("References"), "Heading1"))
    for number, work in enumerate(works, 1):
        parts, link = ieee(work)
        content = "".join(run(text, "<w:i/>" if italic else "") for text, italic in parts[:-1])
        text, italic = parts[-1]
        code = link.removeprefix("https://doi.org/").removeprefix("https://arxiv.org/abs/")
        if link and text.endswith(f"{code}."):
            links.append(link)
            content += f'{run(text[:-len(code) - 1])}<w:hyperlink r:id="link{len(links)}">{run(code, "<w:rStyle w:val=" + quoteattr("Hyperlink") + "/>")}</w:hyperlink>{run(".")}'
        else:
            content += run(text, "<w:i/>" if italic else "")
        body.append(_paragraph(f'<w:bookmarkStart w:id="{number}" w:name="ref{number}"/>{content}<w:bookmarkEnd w:id="{number}"/>', "Bibliography"))
    text = f'{HEAD}<w:document {SPACES}><w:body>{"".join(body)}<w:sectPr><w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="720" w:footer="720" w:gutter="0"/></w:sectPr></w:body></w:document>'
    relations = "".join(f'<Relationship Id="link{number}" Type="{OFFICE}/hyperlink" Target={quoteattr(link)} TargetMode="External"/>' for number, link in enumerate(links, 1))
    files = {
        "[Content_Types].xml": CONTENT_TYPES,
        "_rels/.rels": f'{HEAD}<Relationships xmlns="{RELATIONS}"><Relationship Id="main" Type="{OFFICE}/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/document.xml": text,
        "word/_rels/document.xml.rels": f'{HEAD}<Relationships xmlns="{RELATIONS}"><Relationship Id="styles" Type="{OFFICE}/styles" Target="styles.xml"/><Relationship Id="numbers" Type="{OFFICE}/numbering" Target="numbering.xml"/>{relations}</Relationships>',
        "word/styles.xml": STYLES,
        "word/numbering.xml": NUMBERING,
    }
    made = io.BytesIO()
    with zipfile.ZipFile(made, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return made.getvalue(), [f"Formulas that Word can't take over, left as LaTeX between dollar signs: {unknown}. Write them again with Word's equation editor."] if unknown else []


RELATIONS = "http://schemas.openxmlformats.org/package/2006/relationships"
CONTENT_TYPES = f"""{HEAD}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="{MAIN}.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="{MAIN}.styles+xml"/><Override PartName="/word/numbering.xml" ContentType="{MAIN}.numbering+xml"/>
</Types>"""


def _heading(level, size, extra=""):
    return f"""<w:style w:type="paragraph" w:styleId="Heading{level}"><w:name w:val="heading {level}"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/>
<w:pPr><w:keepNext/><w:spacing w:before="240" w:after="120"/><w:outlineLvl w:val="{level - 1}"/></w:pPr><w:rPr><w:b/>{extra}<w:sz w:val="{size}"/></w:rPr></w:style>"""


STYLES = f"""{HEAD}<w:styles {SPACES}>
<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="Times New Roman" w:cs="Times New Roman"/><w:sz w:val="24"/><w:lang w:val="en-US"/></w:rPr></w:rPrDefault>
<w:pPrDefault><w:pPr><w:spacing w:after="160" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>
{_heading(1, 32)}{_heading(2, 26)}{_heading(3, 24, "<w:i/>")}
<w:style w:type="paragraph" w:styleId="Bibliography"><w:name w:val="Bibliography"/><w:basedOn w:val="Normal"/><w:pPr><w:numPr><w:numId w:val="1"/></w:numPr><w:spacing w:after="80" w:line="240" w:lineRule="auto"/></w:pPr><w:rPr><w:sz w:val="20"/></w:rPr></w:style>
<w:style w:type="character" w:styleId="Hyperlink"><w:name w:val="Hyperlink"/><w:rPr><w:color w:val="0563C1"/><w:u w:val="single"/></w:rPr></w:style>
</w:styles>"""
NUMBERING = f"""{HEAD}<w:numbering {SPACES}><w:abstractNum w:abstractNumId="0"><w:multiLevelType w:val="singleLevel"/>
<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:pStyle w:val="Bibliography"/><w:lvlText w:val="[%1]"/><w:lvlJc w:val="left"/><w:pPr><w:ind w:left="567" w:hanging="567"/></w:pPr></w:lvl>
</w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>"""
