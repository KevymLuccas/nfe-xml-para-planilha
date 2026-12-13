"""nfe_planilha — converte XMLs de NF-e/NFC-e (leiaute 4.00) em planilhas CSV/XLSX.

Uso rápido::

    from nfe_planilha import ler_nfe, processar, exportar_csv

    nota = ler_nfe("nota.xml")
    resultado = processar("./xmls")          # pasta, .zip ou lista de caminhos
    exportar_csv(resultado.notas, "./planilhas")
"""

__version__ = "1.0.0"

from .chave import calcular_dv, chave_valida, decompor_chave
from .exportar import (
    COLUNAS_ITENS,
    COLUNAS_NOTAS,
    exportar_csv,
    exportar_ignorados_csv,
    exportar_xlsx,
)
from .leitor import (
    ArquivoGrandeDemais,
    ErroNFe,
    EventoNFe,
    NaoENFe,
    XMLInseguro,
    XMLInvalido,
    ZipInvalido,
    ler_nfe,
    ler_nfe_bytes,
    parse_xml_seguro,
)
from .lote import Ignorado, ResultadoLote, iterar_xmls, processar
from .modelos import Item, Nota, Participante

__all__ = [
    "__version__",
    "ArquivoGrandeDemais",
    "COLUNAS_ITENS",
    "COLUNAS_NOTAS",
    "ErroNFe",
    "EventoNFe",
    "Ignorado",
    "Item",
    "NaoENFe",
    "Nota",
    "Participante",
    "ResultadoLote",
    "XMLInseguro",
    "XMLInvalido",
    "ZipInvalido",
    "calcular_dv",
    "chave_valida",
    "decompor_chave",
    "exportar_csv",
    "exportar_ignorados_csv",
    "exportar_xlsx",
    "iterar_xmls",
    "ler_nfe",
    "ler_nfe_bytes",
    "parse_xml_seguro",
    "processar",
]
