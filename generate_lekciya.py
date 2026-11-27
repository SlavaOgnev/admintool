# -*- coding: utf-8 -*-
"""Generate a formatted lecture DOCX from lekciya.txt in the launch directory."""
try:
    from docx import Document
except ImportError:
    raise SystemExit('Установите python-docx: pip install python-docx')
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
import os
import sys
import re


def set_fonts(run):
    run.font.name = 'Times New Roman'
    run.font.size = Pt(14)
    fonts = run._element.get_or_add_rPr().rFonts
    if fonts is not None:
        for name in ('ascii', 'hAnsi', 'cs', 'eastAsia'):
            fonts.set(qn('w:' + name), 'Times New Roman')


def add_title_line(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(text)
    set_fonts(run)
    run.bold = True
    return p


def add_heading_custom(doc, text, level=1):
    p = doc.add_paragraph(style='Heading 1' if level == 1 else 'Heading 2')
    run = p.add_run(text)
    set_fonts(run)
    run.bold = True
    run.font.color.rgb = RGBColor(0x1a, 0x3a, 0x5c) if level == 1 else RGBColor(0x2c, 0x3e, 0x50)
    return p


def add_paragraph_custom(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.first_line_indent = Cm(1.25)
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_after = Pt(8)
    run = p.add_run(text.replace('\u00a0', ' '))
    set_fonts(run)
    return p


def add_definition(doc, term_and_definition):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.first_line_indent = Cm(1.25)
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_after = Pt(8)
    first = p.add_run('Определение.')
    set_fonts(first)
    first.bold = True
    first.underline = True
    second = p.add_run(' ' + term_and_definition.replace('\u00a0', ' '))
    set_fonts(second)
    return p


def add_list_item(doc, text, numbered=False):
    p = doc.add_paragraph(style='List Number' if numbered else 'List Bullet')
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_after = Pt(8)
    run = p.add_run(text.replace('\u00a0', ' '))
    set_fonts(run)
    return p


def main():
    run_dir = os.getcwd()
    input_file = os.path.join(run_dir, 'lekciya.txt')
    if not os.path.isfile(input_file):
        print('Не найден lekciya.txt. Добавьте полный текст лекции в каталог запуска.', file=sys.stderr)
        return 2
    with open(input_file, encoding='utf-8') as src:
        lines = [line.strip() for line in src]
    words = sum(len(line.split()) for line in lines)
    if words < 4500:
        print(f'Предупреждение: в лекции {words} слов, требуется не менее 4500.', file=sys.stderr)
    doc = Document()
    section = doc.sections[0]
    section.top_margin = section.bottom_margin = section.left_margin = section.right_margin = Cm(2)
    for line in lines:
        if not line:
            continue
        if line.startswith('# '):
            add_heading_custom(doc, line[2:], 1)
        elif line.startswith('## '):
            add_heading_custom(doc, line[3:], 2)
        elif line.startswith('Определение.'):
            add_definition(doc, line[len('Определение.'):].strip())
        elif line.startswith('- '):
            add_list_item(doc, line[2:])
        elif re.match(r'^\d+\. ', line):
            add_list_item(doc, re.sub(r'^\d+\. ', '', line), numbered=True)
        elif not doc.paragraphs:
            add_title_line(doc, line)
        else:
            add_paragraph_custom(doc, line)
    doc.save(os.path.join(run_dir, 'lekciya.docx'))
    print('Создано:', os.path.join(run_dir, 'lekciya.docx'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
