"""Exportação das notas para CSV (biblioteca padrão) e XLSX (``openpyxl``, opcional)."""

from __future__ import annotations

import csv
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from .modelos import Nota

# --------------------------------------------------------------------------------------
# Colunas
# --------------------------------------------------------------------------------------
TEXTO = "texto"
CODIGO = "codigo"  # texto só com dígitos que o Excel estragaria (chave, CNPJ, NCM...)
MOEDA = "moeda"
PERCENTUAL = "percentual"
QUANTIDADE = "quantidade"
DATA = "data"
INTEIRO = "inteiro"


@dataclass(frozen=True)
class Coluna:
    nome: str
    tipo: str
    extrair: Callable[[Any], Any]
    descricao: str = ""


def _dest(nota: Nota, campo: str) -> str:
    return getattr(nota.destinatario, campo) if nota.destinatario else ""


COLUNAS_NOTAS: tuple[Coluna, ...] = (
    Coluna("chave", CODIGO, lambda n: n.chave, "Chave de acesso (44 posições)"),
    Coluna("numero", INTEIRO, lambda n: n.numero, "Número da nota (nNF)"),
    Coluna("serie", CODIGO, lambda n: n.serie, "Série"),
    Coluna("modelo", TEXTO, lambda n: n.descricao_modelo, "NF-e (55) ou NFC-e (65)"),
    Coluna("data_emissao", DATA, lambda n: n.data_emissao, "Data e hora de emissão (dhEmi)"),
    Coluna("tipo", TEXTO, lambda n: n.tipo, "entrada ou saída (tpNF)"),
    Coluna("natureza_operacao", TEXTO, lambda n: n.natureza_operacao, "Natureza da operação (natOp)"),
    Coluna("emitente_documento", CODIGO, lambda n: n.emitente.documento, "CNPJ/CPF do emitente"),
    Coluna("emitente_nome", TEXTO, lambda n: n.emitente.nome, "Razão social do emitente"),
    Coluna("emitente_uf", TEXTO, lambda n: n.emitente.uf, "UF do emitente"),
    Coluna("destinatario_documento", CODIGO, lambda n: _dest(n, "documento"), "CNPJ/CPF/ID estrangeiro"),
    Coluna("destinatario_nome", TEXTO, lambda n: _dest(n, "nome"), "Nome do destinatário"),
    Coluna("destinatario_uf", TEXTO, lambda n: _dest(n, "uf"), "UF do destinatário"),
    Coluna("valor_total", MOEDA, lambda n: n.valor_total, "Valor total da nota (vNF)"),
    Coluna("valor_produtos", MOEDA, lambda n: n.valor_produtos, "Total dos produtos (vProd)"),
    Coluna("desconto", MOEDA, lambda n: n.desconto, "Desconto (vDesc)"),
    Coluna("frete", MOEDA, lambda n: n.frete, "Frete (vFrete)"),
    Coluna("seguro", MOEDA, lambda n: n.seguro, "Seguro (vSeg)"),
    Coluna("outras_despesas", MOEDA, lambda n: n.outras_despesas, "Outras despesas (vOutro)"),
    Coluna("icms_base", MOEDA, lambda n: n.icms_base, "Base de cálculo do ICMS (vBC)"),
    Coluna("icms_valor", MOEDA, lambda n: n.icms_valor, "ICMS (vICMS)"),
    Coluna("icms_st_base", MOEDA, lambda n: n.icms_st_base, "Base do ICMS-ST (vBCST)"),
    Coluna("icms_st_valor", MOEDA, lambda n: n.icms_st_valor, "ICMS-ST (vST)"),
    Coluna("ipi_valor", MOEDA, lambda n: n.ipi_valor, "IPI (vIPI)"),
    Coluna("pis_valor", MOEDA, lambda n: n.pis_valor, "PIS (vPIS)"),
    Coluna("cofins_valor", MOEDA, lambda n: n.cofins_valor, "COFINS (vCOFINS)"),
    Coluna("qtd_itens", INTEIRO, lambda n: len(n.itens), "Quantidade de itens"),
    Coluna("situacao", TEXTO, lambda n: n.situacao, "autorizada, cancelada, denegada, sem protocolo..."),
    Coluna("protocolo", CODIGO, lambda n: n.protocolo, "Número do protocolo (nProt)"),
    Coluna("status_codigo", CODIGO, lambda n: n.status_codigo, "Código de status (cStat)"),
    Coluna("status_motivo", TEXTO, lambda n: n.status_motivo, "Descrição do status (xMotivo)"),
    Coluna("data_autorizacao", DATA, lambda n: n.data_autorizacao, "Data do protocolo (dhRecbto)"),
    Coluna("ambiente", TEXTO, lambda n: n.ambiente, "produção ou homologação"),
    Coluna("avisos", TEXTO, lambda n: " | ".join(n.avisos), "Inconsistências encontradas"),
    Coluna("arquivo", TEXTO, lambda n: n.arquivo, "Arquivo de origem"),
)

# Colunas de itens recebem a tupla (nota, item).
COLUNAS_ITENS: tuple[Coluna, ...] = (
    Coluna("chave", CODIGO, lambda p: p[0].chave, "Chave de acesso da nota"),
    Coluna("numero", INTEIRO, lambda p: p[0].numero, "Número da nota"),
    Coluna("data_emissao", DATA, lambda p: p[0].data_emissao, "Data de emissão da nota"),
    Coluna("emitente_documento", CODIGO, lambda p: p[0].emitente.documento, "CNPJ/CPF do emitente"),
    Coluna("n_item", INTEIRO, lambda p: p[1].n_item, "Número do item (nItem)"),
    Coluna("codigo", CODIGO, lambda p: p[1].codigo, "Código do produto (cProd)"),
    Coluna("ean", CODIGO, lambda p: p[1].ean, "GTIN/EAN (cEAN)"),
    Coluna("descricao", TEXTO, lambda p: p[1].descricao, "Descrição (xProd)"),
    Coluna("ncm", CODIGO, lambda p: p[1].ncm, "NCM"),
    Coluna("cest", CODIGO, lambda p: p[1].cest, "CEST"),
    Coluna("cfop", CODIGO, lambda p: p[1].cfop, "CFOP"),
    Coluna("unidade", TEXTO, lambda p: p[1].unidade, "Unidade comercial (uCom)"),
    Coluna("quantidade", QUANTIDADE, lambda p: p[1].quantidade, "Quantidade (qCom)"),
    Coluna("valor_unitario", QUANTIDADE, lambda p: p[1].valor_unitario, "Valor unitário (vUnCom)"),
    Coluna("valor_total", MOEDA, lambda p: p[1].valor_total, "Valor total do item (vProd)"),
    Coluna("desconto", MOEDA, lambda p: p[1].desconto, "Desconto do item (vDesc)"),
    Coluna("icms_grupo", TEXTO, lambda p: p[1].icms_grupo, "Grupo do ICMS no XML (ICMS00, ICMSSN102...)"),
    Coluna("icms_origem", CODIGO, lambda p: p[1].icms_origem, "Origem da mercadoria (orig)"),
    Coluna("icms_cst_csosn", CODIGO, lambda p: p[1].icms_cst, "CST ou CSOSN do ICMS"),
    Coluna("icms_base", MOEDA, lambda p: p[1].icms_base, "Base do ICMS (vBC)"),
    Coluna("icms_aliquota", PERCENTUAL, lambda p: p[1].icms_aliquota, "Alíquota do ICMS (pICMS)"),
    Coluna("icms_valor", MOEDA, lambda p: p[1].icms_valor, "ICMS (vICMS)"),
    Coluna("icms_st_base", MOEDA, lambda p: p[1].icms_st_base, "Base do ICMS-ST (vBCST)"),
    Coluna("icms_st_valor", MOEDA, lambda p: p[1].icms_st_valor, "ICMS-ST (vICMSST)"),
    Coluna("ipi_cst", CODIGO, lambda p: p[1].ipi_cst, "CST do IPI"),
    Coluna("ipi_base", MOEDA, lambda p: p[1].ipi_base, "Base do IPI"),
    Coluna("ipi_aliquota", PERCENTUAL, lambda p: p[1].ipi_aliquota, "Alíquota do IPI"),
    Coluna("ipi_valor", MOEDA, lambda p: p[1].ipi_valor, "IPI"),
    Coluna("pis_cst", CODIGO, lambda p: p[1].pis_cst, "CST do PIS"),
    Coluna("pis_base", MOEDA, lambda p: p[1].pis_base, "Base do PIS"),
    Coluna("pis_aliquota", PERCENTUAL, lambda p: p[1].pis_aliquota, "Alíquota do PIS"),
    Coluna("pis_valor", MOEDA, lambda p: p[1].pis_valor, "PIS"),
    Coluna("cofins_cst", CODIGO, lambda p: p[1].cofins_cst, "CST da COFINS"),
    Coluna("cofins_base", MOEDA, lambda p: p[1].cofins_base, "Base da COFINS"),
    Coluna("cofins_aliquota", PERCENTUAL, lambda p: p[1].cofins_aliquota, "Alíquota da COFINS"),
    Coluna("cofins_valor", MOEDA, lambda p: p[1].cofins_valor, "COFINS"),
)

COLUNAS_IGNORADOS: tuple[Coluna, ...] = (
    Coluna("arquivo", TEXTO, lambda i: i.arquivo),
    Coluna("motivo", TEXTO, lambda i: i.motivo),
    Coluna("detalhe", TEXTO, lambda i: i.detalhe),
)


# --------------------------------------------------------------------------------------
# Formatação
# --------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Formato:
    delimitador: str
    separador_decimal: str
    formato_data: str


FORMATOS: dict[str, Formato] = {
    # Excel em português: ";" separa colunas e "," é o separador decimal.
    "br": Formato(";", ",", "%d/%m/%Y %H:%M:%S"),
    "us": Formato(",", ".", "%Y-%m-%d %H:%M:%S"),
}

_INICIO_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def normalizar_decimal(valor: Decimal) -> Decimal:
    """Remove zeros à direita, mantendo no mínimo duas casas decimais (``2.0000`` → ``2.00``)."""
    normalizado = valor.normalize()
    expoente = normalizado.as_tuple().exponent
    if isinstance(expoente, int) and expoente > -2:
        return valor.quantize(Decimal("0.01"))
    return normalizado


def formatar_decimal(valor: Decimal, separador: str = ",") -> str:
    texto = format(normalizar_decimal(valor), "f")
    return texto.replace(".", separador) if separador != "." else texto


def _proteger_texto(texto: str) -> str:
    """Evita injeção de fórmula ao abrir o CSV em planilhas (OWASP "CSV injection")."""
    return "'" + texto if texto.startswith(_INICIO_FORMULA) else texto


def formatar_celula(valor: Any, tipo: str, formato: Formato, *, excel_texto: bool = False) -> str:
    """Converte um valor em texto para o CSV, de acordo com o tipo da coluna."""
    if valor is None or valor == "":
        return ""
    if isinstance(valor, Decimal):
        return formatar_decimal(valor, formato.separador_decimal)
    if isinstance(valor, datetime):
        return valor.strftime(formato.formato_data)
    if isinstance(valor, int):
        return str(valor)
    texto = str(valor)
    if tipo == CODIGO and excel_texto:
        return '="' + texto.replace('"', '""') + '"'
    return _proteger_texto(texto)


def linhas_notas(notas: Iterable[Nota]) -> Iterator[list[Any]]:
    for nota in notas:
        yield [c.extrair(nota) for c in COLUNAS_NOTAS]


def linhas_itens(notas: Iterable[Nota]) -> Iterator[list[Any]]:
    for nota in notas:
        for item in nota.itens:
            yield [c.extrair((nota, item)) for c in COLUNAS_ITENS]


def _escrever_csv(
    caminho: Path,
    colunas: Sequence[Coluna],
    linhas: Iterable[Sequence[Any]],
    formato: Formato,
    excel_texto: bool,
) -> int:
    total = 0
    # utf-8-sig grava o BOM, para o Excel reconhecer acentos ao abrir com dois cliques.
    with caminho.open("w", encoding="utf-8-sig", newline="") as arquivo:
        escritor = csv.writer(arquivo, delimiter=formato.delimitador, lineterminator="\r\n")
        escritor.writerow([c.nome for c in colunas])
        for linha in linhas:
            escritor.writerow(
                [formatar_celula(v, c.tipo, formato, excel_texto=excel_texto) for v, c in zip(linha, colunas)]
            )
            total += 1
    return total


def _obter_formato(formato: str | Formato) -> Formato:
    if isinstance(formato, Formato):
        return formato
    try:
        return FORMATOS[formato]
    except KeyError:
        raise ValueError(f"formato desconhecido: {formato!r} (use 'br' ou 'us')") from None


def exportar_csv(
    notas: Iterable[Nota],
    pasta: str | Path,
    *,
    formato: str | Formato = "br",
    excel_texto: bool = False,
) -> tuple[Path, Path]:
    """Grava ``notas.csv`` e ``itens.csv`` em ``pasta`` (criada se não existir).

    :param formato: ``"br"`` (``;`` e vírgula decimal, padrão) ou ``"us"`` (``,`` e ponto).
    :param excel_texto: grava códigos (chave, CNPJ, NCM...) como ``="..."`` para o Excel não
        convertê-los em número (o que apaga zeros à esquerda e arredonda a chave de acesso).
    :return: os caminhos de ``notas.csv`` e ``itens.csv``.
    """
    fmt = _obter_formato(formato)
    destino = Path(pasta)
    destino.mkdir(parents=True, exist_ok=True)
    notas = list(notas)
    caminho_notas = destino / "notas.csv"
    caminho_itens = destino / "itens.csv"
    _escrever_csv(caminho_notas, COLUNAS_NOTAS, linhas_notas(notas), fmt, excel_texto)
    _escrever_csv(caminho_itens, COLUNAS_ITENS, linhas_itens(notas), fmt, excel_texto)
    return caminho_notas, caminho_itens


def exportar_ignorados_csv(
    ignorados: Iterable[Any], caminho: str | Path, *, formato: str | Formato = "br"
) -> Path:
    """Grava a lista de arquivos ignorados (arquivo, motivo, detalhe)."""
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    linhas = ([c.extrair(i) for c in COLUNAS_IGNORADOS] for i in ignorados)
    _escrever_csv(caminho, COLUNAS_IGNORADOS, linhas, _obter_formato(formato), False)
    return caminho


# --------------------------------------------------------------------------------------
# XLSX (opcional)
# --------------------------------------------------------------------------------------
_FORMATOS_XLSX = {
    MOEDA: "#,##0.00",
    PERCENTUAL: "0.00##",
    QUANTIDADE: "#,##0.00##########",
    DATA: "dd/mm/yyyy hh:mm:ss",
    INTEIRO: "0",
}


def xlsx_disponivel() -> bool:
    try:
        import openpyxl  # noqa: F401
    except ImportError:
        return False
    return True


def _preencher_aba(aba, colunas: Sequence[Coluna], linhas: Iterable[Sequence[Any]]) -> None:  # noqa: ANN001
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    aba.append([c.nome for c in colunas])
    larguras = [len(c.nome) for c in colunas]
    for numero_linha, linha in enumerate(linhas, start=2):
        for indice, (valor, coluna) in enumerate(zip(linha, colunas), start=1):
            celula = aba.cell(row=numero_linha, column=indice)
            if valor is None or valor == "":
                continue
            if isinstance(valor, Decimal):
                celula.value = normalizar_decimal(valor)
            elif isinstance(valor, datetime):
                celula.value = valor.replace(tzinfo=None)  # o Excel não guarda fuso horário
            elif isinstance(valor, int):
                celula.value = valor
            else:
                celula.value = str(valor)
                # Força tipo texto: conteúdo iniciado por "=" nunca vira fórmula.
                celula.data_type = "s"
            if coluna.tipo in _FORMATOS_XLSX:
                celula.number_format = _FORMATOS_XLSX[coluna.tipo]
            largura = 19 if coluna.tipo == DATA else len(str(valor))
            larguras[indice - 1] = max(larguras[indice - 1], largura)

    negrito = Font(bold=True, color="FFFFFF")
    fundo = PatternFill("solid", fgColor="1F4E78")
    for celula in aba[1]:
        celula.font = negrito
        celula.fill = fundo
    for indice, largura in enumerate(larguras, start=1):
        aba.column_dimensions[get_column_letter(indice)].width = min(largura + 2, 60)
    aba.freeze_panes = "A2"
    if aba.max_row > 1:
        aba.auto_filter.ref = aba.dimensions


def exportar_xlsx(
    notas: Iterable[Nota], caminho: str | Path, *, ignorados: Iterable[Any] | None = None
) -> Path:
    """Grava uma planilha Excel com as abas "Notas" e "Itens" (e "Ignorados", se houver).

    Requer ``openpyxl`` (``pip install "nfe-xml-para-planilha[xlsx]"``).
    """
    try:
        from openpyxl import Workbook
    except ImportError:
        raise RuntimeError(
            "para gerar XLSX instale o openpyxl: pip install \"nfe-xml-para-planilha[xlsx]\" "
            "(ou pip install openpyxl)"
        ) from None

    notas = list(notas)
    ignorados = list(ignorados or [])
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)

    livro = Workbook()
    aba_notas = livro.active
    aba_notas.title = "Notas"
    _preencher_aba(aba_notas, COLUNAS_NOTAS, linhas_notas(notas))
    _preencher_aba(livro.create_sheet("Itens"), COLUNAS_ITENS, linhas_itens(notas))
    if ignorados:
        _preencher_aba(
            livro.create_sheet("Ignorados"),
            COLUNAS_IGNORADOS,
            ([c.extrair(i) for c in COLUNAS_IGNORADOS] for i in ignorados),
        )
    livro.save(caminho)
    return caminho
