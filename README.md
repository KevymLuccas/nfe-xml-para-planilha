# nfe-xml-para-planilha

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/) ![Testes](https://img.shields.io/badge/testes-158%20passando-2ea44f) ![Licença](https://img.shields.io/badge/licen%C3%A7a-MIT-green)

Aponte para uma pasta (ou ZIP) de XMLs de **NF-e / NFC-e** e receba uma planilha com **uma linha por nota** e
outra com **uma linha por produto** — pronta para abrir no Excel, conferir, filtrar e somar.

Biblioteca + linha de comando. O CSV usa **só a biblioteca padrão do Python**; o XLSX é opcional (`openpyxl`).

<p align="center"><img src="docs/terminal.png" alt="nfe-xml-para-planilha rodando no terminal" width="90%"></p>

## Para quem é

- **Escritórios de contabilidade** que recebem do cliente um ZIP com centenas de XMLs e precisam conferir
  valores, CFOP, CST/CSOSN e impostos antes de escriturar.
- **Lojistas e pequenas empresas** que querem uma visão simples das notas emitidas ou recebidas no mês, sem
  depender de um sistema.
- **Desenvolvedores e analistas** que precisam transformar XMLs de NF-e em dados tabulares para importar em
  outro sistema, banco de dados ou ferramenta de BI.

## Recursos

- Lê **NF-e (modelo 55) e NFC-e (modelo 65), leiaute 4.00**, com ou sem o envelope de autorização
  (`nfeProc` + `protNFe`). Funciona também com XMLs sem namespace.
- Entradas flexíveis: **pastas (recursivo), arquivos `.zip`** (inclusive ZIPs dentro das pastas) e XMLs avulsos.
- **ICMS lido de forma genérica**: qualquer grupo (`ICMS00` … `ICMS90`, `ICMSPart`, `ICMSST`,
  `ICMSSN101` … `ICMSSN900`) vai para as mesmas colunas, com o nome do grupo e o CST **ou** CSOSN.
  PIS e COFINS (`Aliq`, `Qtde`, `NT`, `Outr`) e IPI (`IPITrib`, `IPINT`) também.
- **Duplicadas** (mesma chave de acesso) entram uma vez só — se uma das cópias tiver protocolo de autorização,
  fica a que tem.
- **Cancelamentos**: XMLs de evento de cancelamento registrado (`procEventoNFe`, tipo 110111/110112) marcam a
  nota correspondente como `cancelada`, e ela sai do valor total do resumo.
- **Resumo ao final**: notas por modelo, itens, valor total, canceladas e arquivos ignorados com o motivo
  (XML inválido, não é NF-e, evento, duplicada, grande demais...). A lista completa vai para `ignorados.csv`.
- **Conferência automática**: chave de acesso (formato e dígito verificador), soma dos itens × total de
  produtos, datas e números inválidos viram avisos na coluna `avisos` — a nota é exportada mesmo assim.
- **CSV pronto para o Excel em português** (`;` e vírgula decimal) por padrão, ou formato internacional.
  UTF-8 com BOM, para os acentos aparecerem certos com dois cliques.
- **XLSX opcional** com abas `Notas`, `Itens` e `Ignorados`, números como números, datas como datas e códigos
  (chave, CNPJ, NCM) como texto.
- **Seguro para arquivos de terceiros**: veja [Segurança](#segurança).

## Instalação

Requer Python 3.10 ou superior.

```bash
pip install git+https://github.com/KevymLuccas/nfe-xml-para-planilha
```

Para gerar também o arquivo Excel (`.xlsx`):

```bash
pip install "nfe-xml-para-planilha[xlsx] @ git+https://github.com/KevymLuccas/nfe-xml-para-planilha"
```

## Uso rápido

```bash
nfe-planilha ./xmls --saida ./planilhas
```

Saída (com os XMLs fictícios de [`exemplos/`](exemplos)):

```text
Planilhas geradas em: planilhas
  notas.csv
  itens.csv
  ignorados.csv
  nfe_planilha.xlsx

Resumo
  Arquivos XML lidos:  8
  Notas exportadas:    5  (NF-e: 4, NFC-e: 1)
  Itens exportados:    13
  Valor total:         R$ 4.797,30
  Canceladas:          1 (R$ 47,50, fora do valor total)
  Ignorados:           3
    - evento de cancelamento: 1
    - XML inválido: 1
    - não é NF-e/NFC-e: 1
      06_evento_cancelamento.xml: XML de evento 110111 (Cancelamento) da chave 35260312345678000195650020000003451405060700
      07_malformado.xml: XML malformado: no element found (linha 16, coluna 0)
      08_outro_documento.xml: elemento raiz <pedido> não é de NF-e/NFC-e
```

O resultado desse exemplo está em [`exemplos/planilhas/`](exemplos/planilhas). Outros usos:

```bash
nfe-planilha notas_marco.zip --xlsx                 # ZIP + planilha Excel
nfe-planilha ./xmls ./mais_xmls avulsa.xml -s saida  # várias entradas de uma vez
nfe-planilha ./xmls --xlsx --sem-csv                 # só o .xlsx
nfe-planilha ./xmls --formato-us                     # CSV com "," e ponto decimal
python -m nfe_planilha ./xmls                        # sem o script no PATH
```

### Opções

| Opção | Descrição |
| --- | --- |
| `ENTRADA ...` | Uma ou mais pastas, arquivos `.zip` ou arquivos `.xml` |
| `-s`, `--saida` | Pasta de saída (padrão: `./planilhas`) |
| `--formato-br` | `;` entre colunas, vírgula decimal, datas `dd/mm/aaaa hh:mm:ss` (**padrão**) |
| `--formato-us` | `,` entre colunas, ponto decimal, datas `aaaa-mm-dd hh:mm:ss` |
| `--xlsx` | Gera também `nfe_planilha.xlsx` (requer `openpyxl`) |
| `--sem-csv` | Não gera os CSVs (use junto com `--xlsx`) |
| `--excel-texto` | Grava chave, CNPJ, NCM etc. como `="..."` no CSV, para o Excel não transformá-los em número |
| `--limite-mb` | Tamanho máximo de cada XML, em MB (padrão: `10`) |
| `-q`, `--silencioso` | Não mostra o resumo |
| `--version` | Mostra a versão |

### Códigos de saída

| Código | Significado |
| --- | --- |
| `0` | Planilhas geradas |
| `1` | Entrada não encontrada, nenhuma nota válida, `openpyxl` ausente com `--xlsx` ou falha ao gravar |
| `2` | Uso incorreto dos argumentos |

## Colunas geradas

### `notas.csv` / aba `Notas` — uma linha por nota

| Coluna | Origem no XML |
| --- | --- |
| `chave` | Chave de acesso (atributo `Id` de `infNFe`, sem o prefixo `NFe`) |
| `numero`, `serie` | `ide/nNF`, `ide/serie` |
| `modelo` | `NF-e` (55) ou `NFC-e` (65) |
| `data_emissao` | `ide/dhEmi` (ou `dEmi` em XMLs antigos) |
| `tipo` | `entrada` ou `saída` (`ide/tpNF`, do ponto de vista do emitente) |
| `natureza_operacao` | `ide/natOp` |
| `emitente_documento`, `emitente_nome`, `emitente_uf` | `emit/CNPJ` ou `CPF`, `xNome`, `enderEmit/UF` |
| `destinatario_documento`, `destinatario_nome`, `destinatario_uf` | `dest/CNPJ`, `CPF` ou `idEstrangeiro`, `xNome`, `enderDest/UF` (vazio se não houver) |
| `valor_total` | `ICMSTot/vNF` |
| `valor_produtos`, `desconto`, `frete`, `seguro`, `outras_despesas` | `vProd`, `vDesc`, `vFrete`, `vSeg`, `vOutro` |
| `icms_base`, `icms_valor`, `icms_st_base`, `icms_st_valor` | `vBC`, `vICMS`, `vBCST`, `vST` |
| `ipi_valor`, `pis_valor`, `cofins_valor` | `vIPI`, `vPIS`, `vCOFINS` |
| `qtd_itens` | Quantidade de itens (`det`) |
| `situacao` | `autorizada`, `cancelada`, `denegada`, `sem protocolo` ou `status NNN` |
| `protocolo`, `status_codigo`, `status_motivo`, `data_autorizacao` | `protNFe/infProt`: `nProt`, `cStat`, `xMotivo`, `dhRecbto` |
| `ambiente` | `produção` ou `homologação` (`ide/tpAmb`) |
| `avisos` | Inconsistências encontradas, separadas por ` \| ` |
| `arquivo` | Arquivo de origem (para ZIP: `lote.zip:pasta/nota.xml`) |

### `itens.csv` / aba `Itens` — uma linha por produto

| Coluna | Origem no XML |
| --- | --- |
| `chave`, `numero`, `data_emissao`, `emitente_documento` | Da nota, para filtrar e cruzar com `notas.csv` |
| `n_item` | Atributo `nItem` de `det` |
| `codigo`, `ean`, `descricao` | `prod/cProd`, `cEAN` (vazio quando `SEM GTIN`), `xProd` |
| `ncm`, `cest`, `cfop`, `unidade` | `prod/NCM`, `CEST`, `CFOP`, `uCom` |
| `quantidade`, `valor_unitario`, `valor_total`, `desconto` | `prod/qCom`, `vUnCom`, `vProd`, `vDesc` |
| `icms_grupo` | Nome do grupo encontrado (`ICMS00`, `ICMS60`, `ICMSSN102`...) |
| `icms_origem`, `icms_cst_csosn` | `orig` e `CST` (regime normal) ou `CSOSN` (Simples Nacional) |
| `icms_base`, `icms_aliquota`, `icms_valor` | `vBC`, `pICMS`, `vICMS` do grupo de ICMS |
| `icms_st_base`, `icms_st_valor` | `vBCST`, `vICMSST` |
| `ipi_cst`, `ipi_base`, `ipi_aliquota`, `ipi_valor` | `IPI/IPITrib` ou `IPI/IPINT` |
| `pis_cst`, `pis_base`, `pis_aliquota`, `pis_valor` | Grupo de PIS (`PISAliq`, `PISQtde`, `PISNT`, `PISOutr`) |
| `cofins_cst`, `cofins_base`, `cofins_aliquota`, `cofins_valor` | Grupo de COFINS |

`ignorados.csv` (gerado só quando algo foi ignorado) tem as colunas `arquivo`, `motivo` e `detalhe`.

Valores monetários saem sem arredondamento (`450.0000000000` vira `450,00`; `1.6500` vira `1,65`).
Campos ausentes no XML ficam vazios — nunca viram zero.

## Uso como biblioteca

```python
from nfe_planilha import ler_nfe, exportar_csv, exportar_xlsx, processar

nota = ler_nfe("nota.xml")
print(nota.chave, nota.numero, nota.emitente.nome, nota.valor_total, nota.situacao)
for item in nota.itens:
    print(item.n_item, item.descricao, item.cfop, item.icms_grupo, item.icms_cst, item.valor_total)

exportar_csv([nota], "planilhas")                      # -> (planilhas/notas.csv, planilhas/itens.csv)
exportar_csv([nota], "planilhas", formato="us")

# Lote: pastas, ZIPs e XMLs, com duplicadas, eventos e erros tratados
resultado = processar(["./xmls", "lote.zip"])
print(len(resultado.notas), resultado.valor_total, resultado.por_motivo())
exportar_xlsx(resultado.notas, "planilhas/notas.xlsx", ignorados=resultado.ignorados)
```

`ler_nfe` devolve dataclasses (`Nota`, `Participante`, `Item`) com valores em `Decimal` e datas em `datetime`
(com fuso). Quando o arquivo não é uma nota, levanta uma subclasse de `ErroNFe`: `XMLInvalido`, `XMLInseguro`,
`ArquivoGrandeDemais`, `NaoENFe` ou `EventoNFe` — todas com o atributo `motivo`. Também estão expostos
`ler_nfe_bytes`, `chave_valida`, `calcular_dv` e `decompor_chave`.

## Privacidade

**Tudo roda 100% no seu computador.** Os XMLs não são enviados para lugar nenhum: a ferramenta não faz nenhuma
conexão de rede, não consulta a SEFAZ e não guarda nada além das planilhas na pasta de saída que você escolher.
Lembre que XMLs e planilhas de notas contêm dados de clientes (CPF/CNPJ, valores) — trate-os de acordo com a LGPD.

## Segurança

XMLs de fornecedores e clientes são arquivos de terceiros, então a leitura é defensiva:

- **DTD e entidades são recusados** (`<!DOCTYPE ...>`, `<!ENTITY ...>`): XML de NF-e nunca tem DTD, e isso
  elimina ataques como *billion laughs* e XXE (leitura de arquivos locais ou URLs). O parser é o `expat` da
  biblioteca padrão, configurado manualmente.
- **Limite de tamanho** por XML (padrão 10 MB, `--limite-mb`), verificado antes da leitura — também para
  arquivos dentro de ZIPs.
- **ZIPs são lidos só em memória**: nada é extraído para o disco (sem *zip slip*); ZIPs protegidos por senha
  ou com arquivos demais são ignorados com o motivo.
- **Nada do conteúdo é executado**: o XML é tratado só como dado.
- **Proteção contra injeção de fórmula** na planilha: textos que começam com `=`, `+`, `-` ou `@` recebem um
  `'` na frente no CSV, e no XLSX são gravados sempre como texto.

## Limitações

- A **assinatura digital não é verificada** (nem a autenticidade na SEFAZ). Para confirmar que uma nota é
  autêntica, consulte a chave no portal da NF-e.
- A situação `cancelada` depende de o **XML do evento de cancelamento estar no mesmo lote** (ou do protocolo
  já trazer o `cStat` de cancelada). Sem ele, a nota aparece como `autorizada`.
- Campos da **Reforma Tributária (IBS/CBS/IS)**, ICMS interestadual (DIFAL), FCP por item, duplicatas, pagamentos
  e transporte não são exportados.
- ZIP dentro de ZIP não é aberto. CT-e, NFS-e, MDF-e e outros documentos são listados como ignorados.
- Ao abrir o **CSV** com dois cliques, o Excel pode converter a chave de acesso (44 dígitos) e o CNPJ em número,
  perdendo dígitos. Use `--xlsx` (recomendado) ou `--excel-texto`.

## Desenvolvimento e testes

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   |   Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

São 158 testes cobrindo leitura campo a campo dos exemplos, variações do leiaute (sem namespace, ISO-8859-1,
grupos opcionais ausentes, todos os tipos de grupo de ICMS), segurança (DTD, XXE, *billion laughs*, limite de
tamanho, ZIP), lote (duplicadas, cancelamentos, ZIPs), exportação, linha de comando e uma **conferência ponta a
ponta**: as planilhas geradas são relidas com `csv` e `openpyxl` e os totais são comparados com a soma dos
valores lidos diretamente dos XMLs.

### Validação contra o XSD oficial

Os exemplos de [`exemplos/`](exemplos) são validados contra os **schemas oficiais** publicados no
[Portal Nacional da NF-e](https://www.nfe.fazenda.gov.br/portal/listaConteudo.aspx?tipoConteudo=BMPFMBoln3w=).
Os schemas não são redistribuídos aqui; para rodar esses testes, baixe na página acima e extraia:

- **"Schemas XML NF-e"** (pacote de liberação vigente, ex.: `PL_010i`) → `tests/schemas/nfe/`
  (com `nfe_v4.00.xsd`, `leiauteNFe_v4.00.xsd` e os arquivos que ele inclui);
- **"Esquemas XML NF-e / NFC-e - Evento Cancelamento"** → `tests/schemas/evento_cancelamento/`
  (com `procEventoCancNFe_v1.00.xsd`).

Ou aponte outra pasta com a variável de ambiente `NFE_XSD_DIR`. Sem os schemas, esses testes são pulados
automaticamente. A assinatura (`Signature`) dos exemplos é estruturalmente válida, mas fictícia.

Todos os XMLs de `exemplos/` são **fictícios** (ambiente de homologação, "Loja Exemplo LTDA",
"Cliente Exemplo", documentos gerados para teste) e não têm valor fiscal.

## Autor

**Kevym Luccas** — <https://github.com/KevymLuccas>

## Licença

[MIT](LICENSE)
