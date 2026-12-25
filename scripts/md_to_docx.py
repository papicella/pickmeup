#!/usr/bin/env python3
"""Turn a simple Markdown file into a Word document (headings, paragraphs, bullets,
numbered lists, tables, quotes, bold, italic, inline code).

Usage: PYTHONPATH=<folder with python-docx> python3 scripts/md_to_docx.py docs/business-plan.md
Writes the .docx next to the .md. The .md is the source of truth: edit it, then re-run this.
Install once: pip3 install --target <folder> python-docx
"""
import re, sys
from docx import Document
from docx.shared import Pt, RGBColor
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

INLINE = re.compile(r'(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)')

def runs(par, text):
    for part in INLINE.split(text):
        if not part: continue
        if part.startswith('**'): r = par.add_run(part[2:-2]); r.bold = True
        elif part.startswith('`'): r = par.add_run(part[1:-1]); r.font.name = 'Menlo'; r.font.size = Pt(9)
        elif part.startswith('*') and len(part) > 2: r = par.add_run(part[1:-1]); r.italic = True
        else: par.add_run(part)

def shade(cell, hexcolor):
    tcPr = cell._tc.get_or_add_tcPr(); sh = OxmlElement('w:shd')
    sh.set(qn('w:val'), 'clear'); sh.set(qn('w:color'), 'auto'); sh.set(qn('w:fill'), hexcolor); tcPr.append(sh)

def main(path):
    lines = open(path, encoding='utf-8').read().split('\n')
    d = Document()
    st = d.styles['Normal']; st.font.name = 'Calibri'; st.font.size = Pt(11)
    for s in d.sections: s.left_margin = s.right_margin = Pt(60); s.top_margin = s.bottom_margin = Pt(60)
    i = 0
    while i < len(lines):
        ln = lines[i]
        if not ln.strip() or ln.strip() == '---': i += 1; continue
        m = re.match(r'^(#{1,3}) (.*)', ln)
        if m:
            h = d.add_heading(level=len(m.group(1)) - 1 if len(m.group(1)) > 1 else 0, text=''); runs(h, m.group(2)); i += 1; continue
        if ln.startswith('|'):
            rows = []
            while i < len(lines) and lines[i].startswith('|'):
                cells = [c.strip() for c in lines[i].strip().strip('|').split('|')]
                if not all(re.fullmatch(r':?-{3,}:?', c) for c in cells): rows.append(cells)
                i += 1
            t = d.add_table(rows=len(rows), cols=max(len(r) for r in rows)); t.style = 'Table Grid'; t.alignment = WD_TABLE_ALIGNMENT.CENTER
            for ri, r in enumerate(rows):
                for ci, c in enumerate(r):
                    cell = t.cell(ri, ci); p = cell.paragraphs[0]; runs(p, c)
                    for run in p.runs: run.font.size = Pt(9.5); run.bold = run.bold or ri == 0
                    if ri == 0: shade(cell, 'F6E8D4')
            d.add_paragraph(); continue
        if ln.startswith('>'):
            p = d.add_paragraph(); runs(p, ln.lstrip('> ').strip()); p.paragraph_format.left_indent = Pt(18)
            for r in p.runs: r.italic = True; r.font.color.rgb = RGBColor(0x7d, 0x67, 0x55)
            i += 1; continue
        m = re.match(r'^(\s*)[-*] (.*)', ln)
        if m:
            p = d.add_paragraph(style='List Bullet'); runs(p, m.group(2)); i += 1; continue
        m = re.match(r'^\d+\. (.*)', ln)
        if m:
            p = d.add_paragraph(style='List Number'); runs(p, m.group(1)); i += 1; continue
        p = d.add_paragraph(); runs(p, ln.strip()); i += 1
    out = re.sub(r'\.md$', '.docx', path); d.save(out); print('wrote', out)

main(sys.argv[1])
