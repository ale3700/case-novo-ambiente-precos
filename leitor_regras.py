"""Leitor B: sem IA. Usa a camada de texto do PDF (posição das palavras) e OCR
nas páginas escaneadas. Serve de segunda opinião sobre o que a IA leu.
Atenção: as regras de layout foram escritas para ESTE fornecedor."""
import re
import pdfplumber
import pytesseract
from pdf2image import convert_from_path

PRECO = r"(?:\d{1,3}(?:\.\d{3})*(?:,\d{2})?|—|-|sob consulta)"
GRADES = ["Grade 1", "Grade 2", "Grade 3", "Grade 4", "Couro"]
COD = re.compile(r"\b([A-Z]{3}-\d{2,3})\b")


def linhas_grade(texto):
    """Linhas do tipo: CÓDIGO ... medidas  p1 p2 p3 p4 couro"""
    rx = re.compile(rf"^([A-Z]{{3}}-\d{{2}})\b.*?\d+ [×x] \d+ [×x] \d+\s+"
                    rf"[.]?({PRECO})\s+[.]?({PRECO})\s+[.]?({PRECO})\s+[.]?({PRECO})\s+[.]?({PRECO})")
    for linha in texto.splitlines():
        m = rx.match(linha.strip())
        if m:
            for grade, valor in zip(GRADES, m.groups()[1:]):
                yield m.group(1), grade, "—" if valor == "-" else valor


def blocos(coluna):
    """Listas 'acabamento ....... R$ preço' agrupadas sob um código."""
    codigo = None
    for linha in (coluna.extract_text() or "").splitlines():
        m = COD.match(linha)
        if m:
            codigo = m.group(1)
            continue
        m = re.match(r"^(.+?)\*?\s*\.{3,}\s*(.*)$", linha)
        if m and codigo:
            valores = re.findall(r"R\$ ([\d.]+(?:,\d{2})?)", m.group(2))
            if "sob consulta" in m.group(2):
                valores = ["sob consulta"]
            if valores:  # com preço riscado, o vigente é o último
                yield codigo, m.group(1).strip(" *."), valores[-1]


def ler(pdf_path):
    precos, paginas_ocr = {}, []
    with pdfplumber.open(pdf_path) as pdf:
        for n, pag in enumerate(pdf.pages, 1):
            texto = pag.extract_text() or ""
            if not texto.strip():  # página é uma imagem
                paginas_ocr.append(n)
                img = convert_from_path(pdf_path, dpi=300, first_page=n, last_page=n)[0]
                texto = pytesseract.image_to_string(img, lang="por", config="--psm 6")
                for c, a, v in linhas_grade(texto):
                    precos[(c, a)] = v
                codigo = None  # tabela de acabamentos (lançamentos)
                for linha in texto.splitlines():
                    m = COD.search(linha)
                    if m:
                        codigo = m.group(1)
                    m = re.search(r"(Freij\S+|Travertino|Nogueira)\D*?(\d{1,3}\.\d{3},\d{2})", linha)
                    if m and codigo:
                        acab = "Freijó" if m.group(1).startswith("Freij") else m.group(1)
                        precos[(codigo, acab)] = m.group(2)
                continue
            for c, a, v in linhas_grade(texto):
                precos[(c, a)] = v
            if "......" in texto and COD.search(texto):
                corte = pag.search("Correções desta edição \\(valem")
                fim = corte[0]["top"] - 5 if corte else pag.height
                meio = pag.width / 2
                for caixa in [(0, 0, meio, fim), (meio, 0, pag.width, fim)]:
                    for c, a, v in blocos(pag.crop(caixa)):
                        precos[(c, a)] = v
    return precos, paginas_ocr
