"""PDF de fornecedor -> planilha com produto, variação e preço + fila de revisão.

Uso: python extrator.py tabela.pdf -o saida/precos.xlsx --resposta leitura_ia_exemplo.json
     (sem --resposta, chama a API e exige ANTHROPIC_API_KEY)
"""
import argparse
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

import leitor_ia
import leitor_regras

GRADES = ["Grade 1", "Grade 2", "Grade 3", "Grade 4", "Couro"]


def numero(txt):
    try:
        return float(txt.replace(".", "").replace(",", "."))
    except (ValueError, AttributeError):
        return None


def data(txt):
    return datetime.strptime(txt, "%d/%m/%Y").date() if txt else None


def validar(ia, regras, paginas_ocr):
    linhas, indice = [], {}
    for item in ia["itens"]:
        chave = (item["codigo"], item["acabamento"])
        ln = dict(item, valor=numero(item["preco"]), impresso=item["preco"],
                  depois=None, validade=None, alertas=[], nivel=0)
        if chave in indice:
            alerta(ln, 2, "Linha duplicada na leitura")
        indice[chave] = ln
        linhas.append(ln)

        outro = regras.get(chave)
        if outro is None:
            alerta(ln, 2, "Segunda leitura não encontrou este item")
        elif outro != item["preco"]:
            alerta(ln, 2, f"Leituras divergem: IA={item['preco']} / regras={outro}")
        if ln["valor"] is None:
            alerta(ln, 1, "Sem preço: " + ("não disponível" if item["preco"] == "—" else item["preco"]))
        elif not item["preco"].endswith(",00") and "," not in item["preco"]:
            alerta(ln, 1, "Formato fora do padrão (sem centavos)")
        if item.get("preco_riscado"):
            alerta(ln, 1, f"Preço riscado no PDF: {item['preco_riscado']}")
        if item["pagina"] in paginas_ocr:
            alerta(ln, 1, "Página escaneada: conferir com o original")

    for chave in regras.keys() - indice.keys():  # IA omitiu um item
        ln = dict(codigo=chave[0], acabamento=chave[1], produto="?", configuracao="", medidas="",
                  pagina="", valor=None, impresso=regras[chave], depois=None, validade=None,
                  alertas=[], nivel=0)
        alerta(ln, 2, "Presente no PDF mas ausente na leitura da IA")
        linhas.append(ln)

    for c in ia["correcoes"]:
        ln = indice.get((c["codigo"], c["acabamento"]))
        if ln is None:
            raise ValueError(f"Errata aponta para item inexistente: {c}")
        if c["tipo"] == "preco":
            alerta(ln, 2, f"Errata aplicada: {ln['impresso']} -> {c['preco']}")
            ln["valor"] = numero(c["preco"])
        elif c["tipo"] == "preco_apos":
            ln["depois"], ln["validade"] = numero(c["preco"]), data(c["data"])
            alerta(ln, 1, f"Promoção até {c['data']}; depois {c['preco']}")
        elif c["tipo"] == "sai_de_linha":
            ln["validade"] = data(c["data"])
            alerta(ln, 1, f"Sai de linha em {c['data']}")

    # Regra de negócio: dentro do mesmo código, o preço sobe de Grade 1 até Couro
    for codigo in {l["codigo"] for l in linhas}:
        seq = sorted((l for l in linhas if l["codigo"] == codigo and l["acabamento"] in GRADES
                      and l["valor"] is not None), key=lambda l: GRADES.index(l["acabamento"]))
        # aponta o preço que quebra a sequência em relação ao anterior
        for antes, l in zip(seq, seq[1:]):
            if l["valor"] <= antes["valor"]:
                alerta(l, 2, f"Preço não sobe em relação à {antes['acabamento']}: provável erro do fornecedor")
    return linhas


def alerta(linha, nivel, texto):
    linha["alertas"].append(texto)
    linha["nivel"] = max(linha["nivel"], nivel)


def status(l):
    if l["nivel"] == 2:
        return "BLOQUEADO"
    if l["valor"] is None:
        return "SEM PREÇO"
    return "CONFERIR" if l["nivel"] else "OK"


def aba(wb, nome, cabecalho, larguras):
    ws = wb.create_sheet(nome)
    ws.append(cabecalho)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E4A")
        c.alignment = Alignment(vertical="center", wrap_text=True)
    for i, w in enumerate(larguras):
        ws.column_dimensions[chr(65 + i)].width = w
    ws.freeze_panes = "A2"
    return ws


def planilha(ia, linhas, origem, destino):
    wb = Workbook()
    wb.remove(wb.active)
    cores = {"BLOQUEADO": "F8CBAD", "CONFERIR": "FFF2CC", "SEM PREÇO": "E7E6E6"}

    ws = aba(wb, "Preços", ["Status", "Código", "Produto", "Variação", "Configuração", "Acabamento",
                            "Medidas (cm)", "Preço (R$)", "Preço após validade (R$)", "Válido até",
                            "Impresso no PDF", "Página", "Observações", "Liberado p/ sistema (R$)"],
             [13, 10, 25, 42, 23, 24, 16, 13, 17, 12, 15, 8, 70, 22])
    for l in linhas:
        variacao = " · ".join(x for x in (l["configuracao"], l["acabamento"], l["medidas"] if l["codigo"].startswith("BAS") else "") if x)
        ws.append([status(l), l["codigo"], l["produto"], variacao, l["configuracao"], l["acabamento"],
                   l["medidas"], l["valor"], l["depois"], l["validade"], l["impresso"], l["pagina"],
                   "; ".join(l["alertas"]), l["valor"] if status(l) == "OK" else None])
        r = ws.max_row
        ws.cell(r, 8).number_format = ws.cell(r, 9).number_format = ws.cell(r, 14).number_format = "#,##0.00"
        ws.cell(r, 10).number_format = "dd/mm/yyyy"
        if status(l) in cores:
            ws.cell(r, 1).fill = PatternFill("solid", fgColor=cores[status(l)])
    ws.auto_filter.ref = ws.dimensions

    rv = aba(wb, "Revisão", ["Status", "Código", "Produto", "Acabamento", "Preço proposto (R$)", "Página",
                             "Motivo", "Decisão", "Preço final (R$)", "Revisor"],
             [13, 10, 25, 24, 18, 8, 70, 24, 16, 16])
    dv = DataValidation(type="list", formula1='"Aprovar,Corrigir,Perguntar ao fornecedor,Não importar"', allow_blank=True)
    rv.add_data_validation(dv)
    for l in sorted((x for x in linhas if x["nivel"]), key=lambda x: -x["nivel"]):
        rv.append([status(l), l["codigo"], l["produto"], l["acabamento"], l["valor"], l["pagina"],
                   "; ".join(l["alertas"])])
        r = rv.max_row
        rv.cell(r, 5).number_format = rv.cell(r, 9).number_format = "#,##0.00"
        rv.cell(r, 1).fill = PatternFill("solid", fgColor=cores.get(status(l), "FFFFFF"))
        rv.cell(r, 7).alignment = Alignment(wrap_text=True, vertical="top")
        dv.add(rv.cell(r, 8))

    cd = aba(wb, "Condições", ["Condição (não embutida no preço)"], [110])
    for c in ia["condicoes"]:
        cd.append([c])

    rs = aba(wb, "Resumo", ["Indicador", "Valor"], [34, 40])
    for k, v in [("Fornecedor", ia["fornecedor"]), ("Tabela", ia["tabela"]), ("Vigência", ia["vigencia"]),
                 ("Leitura por IA", origem), ("Linhas", "=COUNTA('Preços'!B:B)-1"),
                 ("Com preço", "=COUNT('Preços'!H:H)")]:
        rs.append([k, v])
    for s in ["OK", "CONFERIR", "BLOQUEADO", "SEM PREÇO"]:
        rs.append([s, f'=COUNTIF(\'Preços\'!A:A,"{s}")'])
    wb.save(destino)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pdf")
    p.add_argument("-o", "--saida", default="saida/precos.xlsx")
    p.add_argument("--resposta", help="JSON salvo da leitura por IA")
    a = p.parse_args()
    ia, origem = leitor_ia.ler(a.pdf, a.resposta)
    regras, ocr = leitor_regras.ler(a.pdf)
    linhas = validar(ia, regras, ocr)
    planilha(ia, linhas, origem, a.saida)
    from collections import Counter
    print(len(linhas), "linhas |", dict(Counter(map(status, linhas))), "| OCR nas páginas", ocr)


if __name__ == "__main__":
    main()
