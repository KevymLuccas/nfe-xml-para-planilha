"""Linha de comando: ``nfe-planilha ENTRADA [ENTRADA ...] --saida PASTA``."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path

from . import __version__
from .exportar import exportar_csv, exportar_ignorados_csv, exportar_xlsx, xlsx_disponivel
from .leitor import LIMITE_PADRAO_BYTES
from .lote import ResultadoLote, processar

NOME_XLSX = "nfe_planilha.xlsx"
NOME_IGNORADOS = "ignorados.csv"
MAX_IGNORADOS_LISTADOS = 10


def formatar_reais(valor: Decimal) -> str:
    """``Decimal('1234.5')`` → ``'R$ 1.234,50'``."""
    sinal = "-" if valor < 0 else ""
    texto = f"{abs(valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{sinal}R$ {texto}"


def _criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nfe-planilha",
        description=(
            "Converte XMLs de NF-e/NFC-e (pastas, ZIPs ou arquivos) em planilhas: notas.csv "
            "(uma linha por nota) e itens.csv (uma linha por produto). Tudo roda localmente."
        ),
        epilog="Exemplo: nfe-planilha ./xmls --saida ./planilhas --xlsx",
    )
    parser.add_argument("entradas", nargs="+", metavar="ENTRADA", help="pasta, arquivo .zip ou arquivo .xml")
    parser.add_argument(
        "-s", "--saida", default="planilhas", metavar="PASTA", help="pasta de saída (padrão: ./planilhas)"
    )
    formato = parser.add_mutually_exclusive_group()
    formato.add_argument(
        "--formato-br",
        dest="formato",
        action="store_const",
        const="br",
        help="CSV para Excel em português: ';' entre colunas, vírgula decimal, datas dd/mm/aaaa (padrão)",
    )
    formato.add_argument(
        "--formato-us",
        dest="formato",
        action="store_const",
        const="us",
        help="CSV internacional: ',' entre colunas, ponto decimal, datas aaaa-mm-dd",
    )
    parser.set_defaults(formato="br")
    parser.add_argument(
        "--xlsx", action="store_true", help=f"também gera {NOME_XLSX} com as abas Notas e Itens (requer openpyxl)"
    )
    parser.add_argument("--sem-csv", action="store_true", help="não gera os CSVs (use junto com --xlsx)")
    parser.add_argument(
        "--excel-texto",
        action="store_true",
        help='grava chave, CNPJ, NCM etc. como ="..." no CSV para o Excel não transformá-los em número',
    )
    parser.add_argument(
        "--limite-mb",
        type=float,
        default=LIMITE_PADRAO_BYTES / (1024 * 1024),
        metavar="MB",
        help="tamanho máximo de cada XML, em MB (padrão: 10)",
    )
    parser.add_argument(
        "-q", "--silencioso", action="store_true", help="não mostra o resumo (apenas erros)"
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def _imprimir_resumo(resultado: ResultadoLote, gerados: list[Path], saida: Path) -> None:
    print(f"Planilhas geradas em: {saida}")
    for caminho in gerados:
        print(f"  {caminho.name}")
    print()
    print("Resumo")
    print(f"  Arquivos XML lidos:  {resultado.arquivos_lidos}")
    modelos = ", ".join(f"{nome}: {qtd}" for nome, qtd in resultado.por_modelo().items())
    print(f"  Notas exportadas:    {len(resultado.notas)}" + (f"  ({modelos})" if modelos else ""))
    print(f"  Itens exportados:    {resultado.itens}")
    print(f"  Valor total:         {formatar_reais(resultado.valor_total)}")
    if resultado.canceladas:
        print(
            f"  Canceladas:          {len(resultado.canceladas)} "
            f"({formatar_reais(resultado.valor_canceladas)}, fora do valor total)"
        )
    com_aviso = [n for n in resultado.notas if n.avisos]
    if com_aviso:
        print(f"  Notas com aviso:     {len(com_aviso)} (veja a coluna 'avisos')")
    print(f"  Ignorados:           {len(resultado.ignorados)}")
    for motivo, quantidade in resultado.por_motivo().items():
        print(f"    - {motivo}: {quantidade}")
    for ignorado in resultado.ignorados[:MAX_IGNORADOS_LISTADOS]:
        print(f"      {ignorado.arquivo}: {ignorado.detalhe or ignorado.motivo}")
    if len(resultado.ignorados) > MAX_IGNORADOS_LISTADOS:
        print(f"      ... lista completa em {NOME_IGNORADOS}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = _criar_parser()
    args = parser.parse_args(argv)

    if args.sem_csv and not args.xlsx:
        parser.error("--sem-csv só faz sentido junto com --xlsx")
    if args.limite_mb <= 0:
        parser.error("--limite-mb deve ser maior que zero")
    if args.xlsx and not xlsx_disponivel():
        print(
            'erro: --xlsx requer o openpyxl. Instale com: pip install "nfe-xml-para-planilha[xlsx]"',
            file=sys.stderr,
        )
        return 1

    limite = int(args.limite_mb * 1024 * 1024)
    try:
        resultado = processar(args.entradas, limite_bytes=limite)
    except FileNotFoundError as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 1

    if not resultado.notas:
        print("erro: nenhuma NF-e/NFC-e válida encontrada nas entradas.", file=sys.stderr)
        if resultado.ignorados and not args.silencioso:
            for motivo, quantidade in resultado.por_motivo().items():
                print(f"  - {motivo}: {quantidade}", file=sys.stderr)
        return 1

    saida = Path(args.saida)
    gerados: list[Path] = []
    try:
        if not args.sem_csv:
            gerados.extend(exportar_csv(resultado.notas, saida, formato=args.formato, excel_texto=args.excel_texto))
            if resultado.ignorados:
                gerados.append(exportar_ignorados_csv(resultado.ignorados, saida / NOME_IGNORADOS, formato=args.formato))
        if args.xlsx:
            gerados.append(exportar_xlsx(resultado.notas, saida / NOME_XLSX, ignorados=resultado.ignorados))
    except OSError as erro:
        print(f"erro: não foi possível gravar em {saida}: {erro}", file=sys.stderr)
        return 1

    if not args.silencioso:
        _imprimir_resumo(resultado, gerados, saida)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
