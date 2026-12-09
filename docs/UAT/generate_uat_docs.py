"""
Générateur des livrables UAT & Documentation PharmaPlus v2.0.2 (.docx et .pdf)
à partir de UAT_Rapport_Documentation_PharmaPlus_v2.0.2.md et docs/UAT/screenshots/*.png.
"""
import os
import re
from xml.sax.saxutils import escape as xml_escape

from PIL import Image as PILImage

# --- python-docx ---
import docx
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Inches, Pt, RGBColor

# --- reportlab ---
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image as RLImage,
    KeepTogether,
    PageBreak,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

VERSION = "2.1.0"
UAT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(UAT_DIR, "..", ".."))
MD_PATH = os.path.join(UAT_DIR, f"UAT_Rapport_Documentation_PharmaPlus_v{VERSION}.md")
DOCX_PATH = os.path.join(UAT_DIR, f"UAT_Rapport_Documentation_PharmaPlus_v{VERSION}.docx")
PDF_PATH = os.path.join(UAT_DIR, f"UAT_Rapport_Documentation_PharmaPlus_v{VERSION}.pdf")
LOGO_PATH = os.path.join(REPO_ROOT, "baseP", "static", "img", "mobisoft1.png")

NAVY_HEX = "1B365D"
BLUE_HEX = "2B5B84"
LIGHT_BG_HEX = "F4F7FB"
BORDER_HEX = "CBD5E1"
PASS_BG_HEX = "DCFCE7"
PASS_TXT_HEX = "166534"


# =============================================================================
# 1. PARSER MARKDOWN STRUCTURÉ
# =============================================================================
def parse_markdown(md_text: str):
    """Parse le rapport Markdown en une liste de blocs typés."""
    lines = md_text.splitlines()
    blocks = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped or stripped == "---":
            i += 1
            continue

        # Bloc de code (```...```)
        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            code_lines = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1  # fermer ```
            blocks.append({"type": "code", "lang": lang, "text": "\n".join(code_lines)})
            continue

        # Titres (#, ##, ###)
        m_h = re.match(r"^(#{1,3})\s+(.*)$", stripped)
        if m_h:
            level = len(m_h.group(1))
            blocks.append({"type": "heading", "level": level, "text": m_h.group(2).strip()})
            i += 1
            continue

        # Image Markdown ![alt](path) + légende éventuelle ligne suivante (*...*)
        m_img = re.match(r"^!\[(.*?)\]\((.*?)\)$", stripped)
        if m_img:
            alt, rel_path = m_img.group(1), m_img.group(2)
            caption = alt
            if i + 1 < n and lines[i + 1].strip().startswith("*") and lines[i + 1].strip().endswith("*"):
                caption = lines[i + 1].strip().strip("*")
                i += 1
            blocks.append({"type": "image", "alt": alt, "path": os.path.join(UAT_DIR, rel_path), "caption": caption})
            i += 1
            continue

        # Tableau Markdown (| ... |)
        if stripped.startswith("|") and stripped.endswith("|"):
            tbl_lines = []
            while i < n and lines[i].strip().startswith("|") and lines[i].strip().endswith("|"):
                tbl_lines.append(lines[i].strip())
                i += 1
            rows = []
            for idx, tl in enumerate(tbl_lines):
                cells = [c.strip() for c in tl.strip("|").split("|")]
                # Ignorer ligne séparateur |---|---|
                if idx == 1 and all(re.match(r"^:?-{2,}:?$", c.replace(" ", "")) for c in cells):
                    continue
                rows.append(cells)
            if rows:
                blocks.append({"type": "table", "rows": rows})
            continue

        # Liste à puces / numérotée
        if re.match(r"^(\-|\*|\d+\.)\s+", stripped):
            items = []
            ordered = bool(re.match(r"^\d+\.\s+", stripped))
            while i < n and re.match(r"^(\-|\*|\d+\.)\s+", lines[i].strip()):
                item_text = re.sub(r"^(\-|\*|\d+\.)\s+", "", lines[i].strip())
                items.append(item_text)
                i += 1
            blocks.append({"type": "list", "ordered": ordered, "items": items})
            continue

        # Paragraphe standard
        para_lines = [stripped]
        i += 1
        while i < n:
            nxt = lines[i].strip()
            if (
                not nxt
                or nxt == "---"
                or nxt.startswith("#")
                or nxt.startswith("```")
                or nxt.startswith("|")
                or nxt.startswith("![")
                or re.match(r"^(\-|\*|\d+\.)\s+", nxt)
            ):
                break
            para_lines.append(nxt)
            i += 1
        blocks.append({"type": "paragraph", "text": " ".join(para_lines)})

    return blocks


# =============================================================================
# 2. GÉNÉRATION DOCX (python-docx)
# =============================================================================
def _set_cell_bg(cell, hex_color: str):
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def _set_cell_margins(cell, top=80, bottom=80, left=110, right=110):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def _set_table_borders(table, color=BORDER_HEX):
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="none"/><w:right w:val="none"/><w:insideV w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(borders)


def _add_formatted_runs(p, text: str, base_size=10, base_color=RGBColor(0x1E, 0x29, 0x3B), force_bold=False):
    """Rend **gras**, *italique* et `code` proprement dans un paragraphe Word."""
    tokens = re.split(r"(\*\*.*?\*\*|`[^`]+`|\*[^*]+\*)", text)
    for tok in tokens:
        if not tok:
            continue
        if tok.startswith("**") and tok.endswith("**"):
            r = p.add_run(tok[2:-2])
            r.bold = True
            r.font.name = "Segoe UI"
            r.font.size = Pt(base_size)
            r.font.color.rgb = base_color
        elif tok.startswith("`") and tok.endswith("`"):
            r = p.add_run(tok[1:-1])
            r.font.name = "Consolas"
            r.font.size = Pt(max(8.5, base_size - 0.5))
            r.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
            r.bold = force_bold
        elif tok.startswith("*") and tok.endswith("*") and len(tok) > 2:
            r = p.add_run(tok[1:-1])
            r.italic = True
            r.bold = force_bold
            r.font.name = "Segoe UI"
            r.font.size = Pt(base_size)
            r.font.color.rgb = base_color
        else:
            r = p.add_run(tok)
            r.bold = force_bold
            r.font.name = "Segoe UI"
            r.font.size = Pt(base_size)
            r.font.color.rgb = base_color


def _add_page_number_field(run):
    fldChar1 = parse_xml(r'<w:fldChar %s w:fldCharType="begin"/>' % nsdecls("w"))
    instrText = parse_xml(r'<w:instrText %s xml:space="preserve"> PAGE </w:instrText>' % nsdecls("w"))
    fldChar2 = parse_xml(r'<w:fldChar %s w:fldCharType="separate"/>' % nsdecls("w"))
    fldChar3 = parse_xml(r'<w:fldChar %s w:fldCharType="end"/>' % nsdecls("w"))
    run._r.append(fldChar1)
    run._r.append(instrText)
    run._r.append(fldChar2)
    run._r.append(fldChar3)


def build_docx(blocks):
    doc = docx.Document()

    # Marges A4 confortables
    for section in doc.sections:
        section.page_width = Cm(21.0)
        section.page_height = Cm(29.7)
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(2.0)
        section.left_margin = Cm(1.8)
        section.right_margin = Cm(1.8)
        section.different_first_page_header_footer = True

        # En-tête (pages 2+)
        hp = section.header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        hr = hp.add_run(f"PharmaPlus v{VERSION} Multi-Pharmacie — Rapport UAT & Documentation Complète")
        hr.font.name = "Segoe UI"
        hr.font.size = Pt(8.5)
        hr.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

        # Pied de page (pages 2+)
        fp = section.footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        fr1 = fp.add_run("PharmaPlus · Mobisoft Solutions · Page ")
        fr1.font.name = "Segoe UI"
        fr1.font.size = Pt(8.5)
        fr1.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)
        fr2 = fp.add_run()
        fr2.font.name = "Segoe UI"
        fr2.font.size = Pt(8.5)
        fr2.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)
        _add_page_number_field(fr2)

    # --- PAGE DE GARDE ---
    doc.add_paragraph()
    if os.path.exists(LOGO_PATH):
        p_logo = doc.add_paragraph()
        p_logo.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_logo.add_run().add_picture(LOGO_PATH, width=Inches(1.8))

    p_kicker = doc.add_paragraph()
    p_kicker.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_kicker.paragraph_format.space_before = Pt(18)
    rk = p_kicker.add_run("DOCUMENTATION TECHNIQUE, FONCTIONNELLE & RECETTE UTILISATEUR (UAT)")
    rk.font.name = "Segoe UI"
    rk.font.size = Pt(10)
    rk.font.bold = True
    rk.font.color.rgb = RGBColor(0x2B, 0x5B, 0x84)

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(8)
    rt = p_title.add_run("PharmaPlus — Plateforme Multi-Pharmacies")
    rt.font.name = "Segoe UI"
    rt.font.size = Pt(24)
    rt.font.bold = True
    rt.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_before = Pt(6)
    p_sub.paragraph_format.space_after = Pt(20)
    rs = p_sub.add_run(
        f"Version {VERSION} (Tag Git {VERSION} · Commit cb93d68 · Branche main)\n"
        "Architecture Multi-Tenant · Master DB & DatabaseRouter · RBAC 3 Rôles · Parcours illustré (22 captures)"
    )
    rs.font.name = "Segoe UI"
    rs.font.size = Pt(11.5)
    rs.font.color.rgb = RGBColor(0x47, 0x55, 0x69)

    # Bandeau statut sur page de garde
    status_tbl = doc.add_table(rows=1, cols=1)
    status_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    sc = status_tbl.cell(0, 0)
    _set_cell_bg(sc, PASS_BG_HEX)
    _set_cell_margins(sc, top=140, bottom=140, left=200, right=200)
    sp = sc.paragraphs[0]
    sp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sr = sp.add_run("STATUT DE RECETTE : VALIDÉ — 35 / 35 TESTS PASS · 22 / 22 CAPTURES · MULTI-PHARMACIE ACTIVE")
    sr.font.name = "Segoe UI"
    sr.font.size = Pt(10.5)
    sr.font.bold = True
    sr.font.color.rgb = RGBColor(0x16, 0x65, 0x34)

    doc.add_paragraph()
    p_meta = doc.add_paragraph()
    p_meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_meta.paragraph_format.space_before = Pt(24)
    rm = p_meta.add_run("Date de recette : 9 décembre 2026\nEnvironnement : Serveur unifié Flask (127.0.0.1:5000) + MySQL 8.0")
    rm.font.name = "Segoe UI"
    rm.font.size = Pt(10)
    rm.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

    doc.add_page_break()

    # --- CORPS DU DOCUMENT ---
    first_h1_skipped = False
    for blk in blocks:
        btype = blk["type"]

        if btype == "heading":
            lvl = blk["level"]
            if lvl == 1 and not first_h1_skipped:
                first_h1_skipped = True
                continue  # déjà affiché en page de garde
            p = doc.add_paragraph()
            p.paragraph_format.keep_with_next = True
            if lvl == 2:
                p.paragraph_format.space_before = Pt(16)
                p.paragraph_format.space_after = Pt(6)
                pPr = p._p.get_or_add_pPr()
                pBdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="8" w:space="4" w:color="{NAVY_HEX}"/></w:pBdr>')
                pPr.append(pBdr)
                _add_formatted_runs(p, blk["text"], base_size=14, base_color=RGBColor(0x1B, 0x36, 0x5D), force_bold=True)
            else:
                p.paragraph_format.space_before = Pt(11)
                p.paragraph_format.space_after = Pt(4)
                _add_formatted_runs(p, blk["text"], base_size=11.5, base_color=RGBColor(0x2B, 0x5B, 0x84), force_bold=True)

        elif btype == "paragraph":
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(6)
            p.paragraph_format.line_spacing = 1.15
            _add_formatted_runs(p, blk["text"], base_size=9.8)

        elif btype == "list":
            for idx, item in enumerate(blk["items"], 1):
                p = doc.add_paragraph()
                p.paragraph_format.left_indent = Cm(0.7)
                p.paragraph_format.first_line_indent = Cm(-0.35)
                p.paragraph_format.space_before = Pt(1)
                p.paragraph_format.space_after = Pt(3)
                prefix = f"{idx}. " if blk["ordered"] else "• "
                pr = p.add_run(prefix)
                pr.font.name = "Segoe UI"
                pr.font.size = Pt(9.8)
                pr.bold = True
                pr.font.color.rgb = RGBColor(0x2B, 0x5B, 0x84)
                _add_formatted_runs(p, item, base_size=9.8)

        elif btype == "code":
            tbl = doc.add_table(rows=1, cols=1)
            tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            cell = tbl.cell(0, 0)
            _set_cell_bg(cell, "F1F5F9")
            _set_cell_margins(cell, top=100, bottom=100, left=140, right=140)
            _set_table_borders(tbl, color="CBD5E1")
            cp = cell.paragraphs[0]
            cp.paragraph_format.space_before = Pt(0)
            cp.paragraph_format.space_after = Pt(0)
            label = "Schéma d'architecture (Mermaid)" if blk["lang"] == "mermaid" else (blk["lang"] or "Code")
            r_lbl = cp.add_run(f"[{label}]\n")
            r_lbl.font.name = "Segoe UI"
            r_lbl.font.size = Pt(8)
            r_lbl.bold = True
            r_lbl.font.color.rgb = RGBColor(0x47, 0x55, 0x69)
            r_code = cp.add_run(blk["text"])
            r_code.font.name = "Consolas"
            r_code.font.size = Pt(8)
            r_code.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)
            doc.add_paragraph().paragraph_format.space_after = Pt(2)

        elif btype == "table":
            rows = blk["rows"]
            ncols = len(rows[0])
            tbl = doc.add_table(rows=len(rows), cols=ncols)
            tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            tbl.autofit = True
            _set_table_borders(tbl)

            for r_idx, row_data in enumerate(rows):
                tr = tbl.rows[r_idx]
                # Répéter l'en-tête sur saut de page
                if r_idx == 0:
                    trPr = tr._tr.get_or_add_trPr()
                    trPr.append(OxmlElement("w:tblHeader"))
                # Empêcher la coupure d'une ligne entre 2 pages
                tr._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))

                for c_idx in range(ncols):
                    val = row_data[c_idx] if c_idx < len(row_data) else ""
                    cell = tr.cells[c_idx]
                    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                    _set_cell_margins(cell, top=65, bottom=65, left=85, right=85)
                    p = cell.paragraphs[0]
                    p.paragraph_format.space_before = Pt(0)
                    p.paragraph_format.space_after = Pt(0)

                    if r_idx == 0:
                        _set_cell_bg(cell, NAVY_HEX)
                        _add_formatted_runs(p, val, base_size=8.8, base_color=RGBColor(0xFF, 0xFF, 0xFF), force_bold=True)
                    else:
                        clean_val = val.replace("**", "").strip()
                        if clean_val == "PASS":
                            _set_cell_bg(cell, PASS_BG_HEX)
                            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                            _add_formatted_runs(p, "PASS", base_size=8.5, base_color=RGBColor(0x16, 0x65, 0x34), force_bold=True)
                        else:
                            if r_idx % 2 == 0:
                                _set_cell_bg(cell, LIGHT_BG_HEX)
                            _add_formatted_runs(p, val, base_size=8.5)
            sp = doc.add_paragraph()
            sp.paragraph_format.space_after = Pt(3)

        elif btype == "image":
            img_path = blk["path"]
            if os.path.exists(img_path):
                # Encadrer la capture proprement
                with PILImage.open(img_path) as im:
                    w_px, h_px = im.size
                target_w_in = 6.4
                aspect = h_px / float(w_px)
                if target_w_in * aspect > 7.4:
                    target_w_in = 7.4 / aspect

                p_img = doc.add_paragraph()
                p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p_img.paragraph_format.space_before = Pt(6)
                p_img.paragraph_format.space_after = Pt(3)
                p_img.paragraph_format.keep_with_next = True
                p_img.add_run().add_picture(img_path, width=Inches(target_w_in))

                p_cap = doc.add_paragraph()
                p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p_cap.paragraph_format.space_before = Pt(0)
                p_cap.paragraph_format.space_after = Pt(10)
                rc = p_cap.add_run(blk["caption"])
                rc.italic = True
                rc.font.name = "Segoe UI"
                rc.font.size = Pt(8.5)
                rc.font.color.rgb = RGBColor(0x47, 0x55, 0x69)

    doc.save(DOCX_PATH)
    print(f"[OK] DOCX généré : {DOCX_PATH} ({os.path.getsize(DOCX_PATH):,} octets)")


# =============================================================================
# 3. GÉNÉRATION PDF (ReportLab Platypus + polices TTF Unicode)
# =============================================================================
def _register_unicode_fonts():
    font_dir = r"C:\Windows\Fonts"
    candidates = [
        ("UI", "segoeui.ttf", "segoeuib.ttf", "segoeuii.ttf", "segoeuiz.ttf"),
        ("UI", "arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
    ]
    for family, reg, bold, ital, bi in candidates:
        paths = [os.path.join(font_dir, f) for f in (reg, bold, ital, bi)]
        if all(os.path.exists(p) for p in paths):
            pdfmetrics.registerFont(TTFont(family, paths[0]))
            pdfmetrics.registerFont(TTFont(f"{family}-Bold", paths[1]))
            pdfmetrics.registerFont(TTFont(f"{family}-Italic", paths[2]))
            pdfmetrics.registerFont(TTFont(f"{family}-BoldItalic", paths[3]))
            pdfmetrics.registerFontFamily(
                family,
                normal=family,
                bold=f"{family}-Bold",
                italic=f"{family}-Italic",
                boldItalic=f"{family}-BoldItalic",
            )
            mono_path = os.path.join(font_dir, "consola.ttf")
            if os.path.exists(mono_path):
                pdfmetrics.registerFont(TTFont("Mono", mono_path))
            else:
                return family, "Courier"
            return family, "Mono"
    return "Helvetica", "Courier"


def _md_to_rl_xml(text: str, mono_font: str) -> str:
    """Convertit **gras**, *italique*, `code` vers balisage Paragraph ReportLab échappé."""
    tokens = re.split(r"(\*\*.*?\*\*|`[^`]+`|\*[^*]+\*)", text)
    parts = []
    for tok in tokens:
        if not tok:
            continue
        if tok.startswith("**") and tok.endswith("**"):
            parts.append(f"<b>{xml_escape(tok[2:-2])}</b>")
        elif tok.startswith("`") and tok.endswith("`"):
            parts.append(f'<font name="{mono_font}" color="#1B365D">{xml_escape(tok[1:-1])}</font>')
        elif tok.startswith("*") and tok.endswith("*") and len(tok) > 2:
            parts.append(f"<i>{xml_escape(tok[1:-1])}</i>")
        else:
            parts.append(xml_escape(tok))
    return "".join(parts)


def build_pdf(blocks):
    ui_font, mono_font = _register_unicode_fonts()

    navy = colors.HexColor("#1B365D")
    blue = colors.HexColor("#2B5B84")
    slate = colors.HexColor("#1E293B")
    muted = colors.HexColor("#475569")
    light_bg = colors.HexColor("#F4F7FB")
    code_bg = colors.HexColor("#F1F5F9")
    border_c = colors.HexColor("#CBD5E1")
    pass_bg = colors.HexColor("#DCFCE7")
    pass_txt = colors.HexColor("#166534")

    styles = getSampleStyleSheet()
    st_h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontName=f"{ui_font}-Bold", fontSize=13, leading=17, textColor=navy, spaceBefore=14, spaceAfter=6)
    st_h3 = ParagraphStyle("H3", parent=styles["Heading3"], fontName=f"{ui_font}-Bold", fontSize=10.8, leading=14, textColor=blue, spaceBefore=10, spaceAfter=4)
    st_body = ParagraphStyle("Body", parent=styles["Normal"], fontName=ui_font, fontSize=9.2, leading=13, textColor=slate, spaceAfter=5)
    st_bullet = ParagraphStyle("Bullet", parent=st_body, leftIndent=14, firstLineIndent=-8, spaceAfter=3)
    st_cell = ParagraphStyle("Cell", parent=styles["Normal"], fontName=ui_font, fontSize=8, leading=10.5, textColor=slate)
    st_cell_hdr = ParagraphStyle("CellHdr", parent=st_cell, fontName=f"{ui_font}-Bold", textColor=colors.white)
    st_pass = ParagraphStyle("CellPass", parent=st_cell, fontName=f"{ui_font}-Bold", textColor=pass_txt, alignment=TA_CENTER)
    st_cap = ParagraphStyle("Caption", parent=styles["Normal"], fontName=f"{ui_font}-Italic", fontSize=8.2, leading=11, textColor=muted, alignment=TA_CENTER, spaceAfter=10)
    st_code = ParagraphStyle("Code", parent=styles["Code"], fontName=mono_font, fontSize=7.4, leading=9.8, textColor=colors.HexColor("#0F172A"))

    def on_page(canvas, doc_obj):
        page_num = canvas.getPageNumber()
        if page_num == 1:
            # Bandeau haut page de garde
            canvas.saveState()
            canvas.setFillColor(navy)
            canvas.rect(0, A4[1] - 2.2 * cm, A4[0], 2.2 * cm, fill=1, stroke=0)
            canvas.setFillColor(colors.white)
            canvas.setFont(f"{ui_font}-Bold", 11)
            canvas.drawString(1.8 * cm, A4[1] - 1.4 * cm, f"PHARMAPLUS  ·  DOCUMENTATION & RECETTE UAT v{VERSION} (MULTI-PHARMACIE)")
            canvas.restoreState()
            return

        canvas.saveState()
        canvas.setStrokeColor(border_c)
        canvas.setLineWidth(0.5)
        canvas.line(1.6 * cm, A4[1] - 1.45 * cm, A4[0] - 1.6 * cm, A4[1] - 1.45 * cm)
        canvas.line(1.6 * cm, 1.45 * cm, A4[0] - 1.6 * cm, 1.45 * cm)
        canvas.setFont(ui_font, 8)
        canvas.setFillColor(muted)
        canvas.drawRightString(A4[0] - 1.6 * cm, A4[1] - 1.25 * cm, f"PharmaPlus v{VERSION} Multi-Pharmacie — Rapport UAT & Documentation")
        canvas.drawString(1.6 * cm, 1.0 * cm, f"Mobisoft Solutions · PharmaPlus (Branche main · Tag {VERSION})")
        canvas.drawRightString(A4[0] - 1.6 * cm, 1.0 * cm, f"Page {page_num}")
        canvas.restoreState()

    pdf = SimpleDocTemplate(
        PDF_PATH,
        pagesize=A4,
        leftMargin=1.6 * cm,
        rightMargin=1.6 * cm,
        topMargin=2.0 * cm,
        bottomMargin=2.0 * cm,
        title=f"PharmaPlus v{VERSION} - Rapport UAT & Documentation Multi-Pharmacie",
        author="PharmaPlus / Antigravity",
    )
    usable_w = A4[0] - 3.2 * cm

    story = []

    # --- PAGE DE GARDE ---
    story.append(Spacer(1, 2.2 * cm))
    if os.path.exists(LOGO_PATH):
        with PILImage.open(LOGO_PATH) as im:
            lw, lh = im.size
        logo_w = 4.2 * cm
        logo_h = logo_w * (lh / float(lw))
        img_logo = RLImage(LOGO_PATH, width=logo_w, height=logo_h)
        img_logo.hAlign = "CENTER"
        story.append(img_logo)
        story.append(Spacer(1, 0.8 * cm))

    st_kicker = ParagraphStyle("Kicker", fontName=f"{ui_font}-Bold", fontSize=10, leading=14, textColor=blue, alignment=TA_CENTER)
    st_cover_t = ParagraphStyle("CoverT", fontName=f"{ui_font}-Bold", fontSize=22, leading=28, textColor=navy, alignment=TA_CENTER, spaceBefore=8, spaceAfter=10)
    st_cover_s = ParagraphStyle("CoverS", fontName=ui_font, fontSize=11, leading=16, textColor=muted, alignment=TA_CENTER, spaceAfter=20)
    st_badge = ParagraphStyle("Badge", fontName=f"{ui_font}-Bold", fontSize=10, leading=14, textColor=pass_txt, alignment=TA_CENTER)

    story.append(Paragraph("DOCUMENTATION TECHNIQUE, FONCTIONNELLE & RECETTE UTILISATEUR (UAT)", st_kicker))
    story.append(Paragraph("PharmaPlus<br/>Plateforme Web Multi-Pharmacies", st_cover_t))
    story.append(Paragraph(
        f"Version {VERSION} (Tag Git {VERSION} · Commit cb93d68 · Branche main)<br/>"
        "Architecture Multi-Tenant · Master DB & DatabaseRouter · RBAC 3 Rôles · Parcours illustré (22 captures)",
        st_cover_s,
    ))

    badge_tbl = Table(
        [[Paragraph("STATUT GLOBAL : VALIDÉ — 35 / 35 TESTS PASS · 22 / 22 CAPTURES · MULTI-PHARMACIE ACTIVE", st_badge)]],
        colWidths=[usable_w],
    )
    badge_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), pass_bg),
        ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#86EFAC")),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    story.append(badge_tbl)
    story.append(Spacer(1, 1.4 * cm))
    story.append(Paragraph(
        "<b>Date de recette :</b> 9 décembre 2026<br/>"
        "<b>Environnement :</b> Serveur unifié Flask (http://127.0.0.1:5000) + MySQL 8.0 (Master + LEGACY + PHARMA_GOMBE)<br/>"
        "<b>Couverture :</b> 11 modules applicatifs · 25 Blueprints REST · RBAC SuperAdmin / Admin / Vendeur",
        st_cover_s,
    ))
    story.append(PageBreak())

    # --- CORPS ---
    first_h1_skipped = False
    for blk in blocks:
        btype = blk["type"]

        if btype == "heading":
            lvl = blk["level"]
            if lvl == 1 and not first_h1_skipped:
                first_h1_skipped = True
                continue
            st = st_h2 if lvl == 2 else st_h3
            story.append(Paragraph(_md_to_rl_xml(blk["text"], mono_font), st))

        elif btype == "paragraph":
            story.append(Paragraph(_md_to_rl_xml(blk["text"], mono_font), st_body))

        elif btype == "list":
            for idx, item in enumerate(blk["items"], 1):
                prefix = f"<b>{idx}.</b> " if blk["ordered"] else "<b>•</b> "
                story.append(Paragraph(prefix + _md_to_rl_xml(item, mono_font), st_bullet))

        elif btype == "code":
            label = "Schéma d'architecture (Mermaid)" if blk["lang"] == "mermaid" else (blk["lang"] or "Code")
            code_tbl = Table(
                [[Preformatted(f"[{label}]\n{blk['text']}", st_code)]],
                colWidths=[usable_w],
            )
            code_tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), code_bg),
                ("BOX", (0, 0), (-1, -1), 0.5, border_c),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]))
            story.append(code_tbl)
            story.append(Spacer(1, 0.25 * cm))

        elif btype == "table":
            rows = blk["rows"]
            ncols = len(rows[0])
            # Largeurs adaptatives selon le nombre de colonnes
            if ncols == 2:
                col_widths = [usable_w * 0.27, usable_w * 0.73]
            elif ncols == 3:
                col_widths = [usable_w * 0.22, usable_w * 0.36, usable_w * 0.42]
            elif ncols == 4:
                col_widths = [usable_w * 0.22, usable_w * 0.24, usable_w * 0.28, usable_w * 0.26]
            elif ncols == 5:
                # Typiquement matrice UAT (ID, Module, Scénario, Résultat, Statut) ou comptes
                if rows[0][0].strip().upper() == "ID":
                    col_widths = [usable_w * 0.09, usable_w * 0.17, usable_w * 0.31, usable_w * 0.33, usable_w * 0.10]
                else:
                    col_widths = [usable_w * 0.18, usable_w * 0.12, usable_w * 0.16, usable_w * 0.18, usable_w * 0.36]
            elif ncols == 6:
                col_widths = [usable_w * 0.16, usable_w * 0.11, usable_w * 0.13, usable_w * 0.17, usable_w * 0.15, usable_w * 0.28]
            else:
                col_widths = [usable_w / ncols] * ncols

            data_rl = []
            ts = [
                ("BACKGROUND", (0, 0), (-1, 0), navy),
                ("GRID", (0, 0), (-1, -1), 0.4, border_c),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]

            for r_idx, row_data in enumerate(rows):
                rl_row = []
                if r_idx > 0 and r_idx % 2 == 0:
                    ts.append(("BACKGROUND", (0, r_idx), (-1, r_idx), light_bg))
                for c_idx in range(ncols):
                    val = row_data[c_idx] if c_idx < len(row_data) else ""
                    if r_idx == 0:
                        rl_row.append(Paragraph(_md_to_rl_xml(val, mono_font), st_cell_hdr))
                    else:
                        clean_val = val.replace("**", "").strip()
                        if clean_val == "PASS":
                            ts.append(("BACKGROUND", (c_idx, r_idx), (c_idx, r_idx), pass_bg))
                            rl_row.append(Paragraph("PASS", st_pass))
                        else:
                            rl_row.append(Paragraph(_md_to_rl_xml(val, mono_font), st_cell))
                data_rl.append(rl_row)

            t = Table(data_rl, colWidths=col_widths, repeatRows=1)
            t.setStyle(TableStyle(ts))
            story.append(t)
            story.append(Spacer(1, 0.3 * cm))

        elif btype == "image":
            img_path = blk["path"]
            if os.path.exists(img_path):
                with PILImage.open(img_path) as im:
                    w_px, h_px = im.size
                max_w = usable_w - 0.4 * cm
                max_h = 12.2 * cm
                scale = min(max_w / float(w_px), max_h / float(h_px))
                disp_w = w_px * scale
                disp_h = h_px * scale

                rl_img = RLImage(img_path, width=disp_w, height=disp_h)
                rl_img.hAlign = "CENTER"
                img_frame = Table([[rl_img]], colWidths=[disp_w + 6])
                img_frame.hAlign = "CENTER"
                img_frame.setStyle(TableStyle([
                    ("BOX", (0, 0), (-1, -1), 0.7, border_c),
                    ("LEFTPADDING", (0, 0), (-1, -1), 3),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]))
                cap_p = Paragraph(xml_escape(blk["caption"]), st_cap)
                story.append(KeepTogether([Spacer(1, 0.2 * cm), img_frame, Spacer(1, 0.12 * cm), cap_p]))

    pdf.build(story, onFirstPage=on_page, onLaterPages=on_page)
    print(f"[OK] PDF généré : {PDF_PATH} ({os.path.getsize(PDF_PATH):,} octets)")


if __name__ == "__main__":
    with open(MD_PATH, "r", encoding="utf-8") as f:
        md_content = f.read()
    parsed = parse_markdown(md_content)
    img_count = sum(1 for b in parsed if b["type"] == "image")
    tbl_count = sum(1 for b in parsed if b["type"] == "table")
    print(f"[INFO] Markdown parsé : {len(parsed)} blocs ({tbl_count} tableaux, {img_count} captures)")
    build_docx(parsed)
    build_pdf(parsed)
