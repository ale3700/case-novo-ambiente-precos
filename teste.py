"""Testes: python teste.py tabela.pdf"""
import copy, sys
import extrator, leitor_ia, leitor_regras

pdf = sys.argv[1]
ia, _ = leitor_ia.ler(pdf, "leitura_ia_exemplo.json")
regras, ocr = leitor_regras.ler(pdf)

def rodar(dados):
    return {(l["codigo"], l["acabamento"]): l for l in extrator.validar(dados, regras, ocr)}

base = rodar(ia)
assert len(base) == 104
assert not any("divergem" in a or "não encontrou" in a for l in base.values() for a in l["alertas"])
assert base["CAM-01", "Couro"]["valor"] == 7940
assert extrator.status(base["JAT-02", "Grade 2"]) == "BLOQUEADO"
assert base["ALE-65", "Freijó"]["valor"] == 1390 and base["ALE-65", "Freijó"]["depois"] == 1650

# erro simulado da IA: dígito trocado
ruim = copy.deepcopy(ia); ruim["itens"][0]["preco"] = "9.780,00"
assert extrator.status(rodar(ruim)["JAT-01", "Grade 1"]) == "BLOQUEADO"
# erro simulado da IA: linha omitida
ruim = copy.deepcopy(ia); del ruim["itens"][0]
assert extrator.status(rodar(ruim)["JAT-01", "Grade 1"]) == "BLOQUEADO"
print("OK: 104 linhas, leituras concordam, erros simulados são bloqueados")
