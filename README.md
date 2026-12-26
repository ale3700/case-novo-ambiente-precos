# Tabela de preços em PDF -> planilha

Protótipo do case de Analista de IA e Automação (Novo Ambiente). O PDF de exemplo é fictício.

## Como funciona
1. **Leitor A (IA com visão)** `leitor_ia.py`: lê o PDF e devolve JSON (itens, erratas, condições).
2. **Leitor B (sem IA)** `leitor_regras.py`: camada de texto do PDF e OCR na página escaneada.
3. **Validação** `extrator.py`: compara A e B, aplica erratas e regras de negócio.
4. **Saída**: Excel com abas Preços, Revisão, Condições e Resumo.

## Rodar
Requer Python 3.10+, Tesseract (idioma `por`) e Poppler.

    pip install -r requirements.txt
    # com a resposta de IA salva
    python extrator.py tabela.pdf --resposta leitura_ia_exemplo.json
    # chamando a API
    export ANTHROPIC_API_KEY=...
    python extrator.py tabela.pdf
    python teste.py tabela.pdf

## O que foi e o que não foi testado
- A resposta em `leitura_ia_exemplo.json` foi transcrita pelo Claude, em uma conversa,
  a partir das páginas do PDF. Não veio de uma chamada de API.
- A função `ler_api` **ainda não foi executada** (sem chave no ambiente de desenvolvimento).
- O leitor B foi escrito para o layout deste fornecedor. Para um fornecedor novo ele pode não
  achar nada, e os itens caem em BLOQUEADO para revisão humana.
- A regra de ordem das grades supõe Grade 1 < 2 < 3 < 4 < Couro.
- Comparação com a tabela anterior (nº 26) não foi feita: não a temos.
