"""Conferência ponta a ponta: as planilhas geradas pela CLI abrem corretamente e os totais
batem com a soma dos valores lidos **diretamente** dos XMLs (sem usar o leitor do pacote).
"""

from __future__ import annotations

import csv
from decimal import Decimal
from xml.etree import ElementTree as ET

import pytest

from conftest import EXEMPLOS
from nfe_planilha import COLUNAS_ITENS, COLUNAS_NOTAS
from nfe_planilha.cli import main

NS = {"n": "http://www.portalfiscal.inf.br/nfe"}
CAMPOS_TOTAIS = {
    "valor_total": "vNF",
    "valor_produtos": "vProd",
    "desconto": "vDesc",
    "frete": "vFrete",
    "icms_base": "vBC",
    "icms_valor": "vICMS",
    "icms_st_base": "vBCST",
    "icms_st_valor": "vST",
    "ipi_valor": "vIPI",
    "pis_valor": "vPIS",
    "cofins_valor": "vCOFINS",
}
CAMPOS_ITENS = {
    "valor_total": "n:prod/n:vProd",
    "quantidade": "n:prod/n:qCom",
    "icms_valor": "n:imposto/n:ICMS/*/n:vICMS",
    "icms_st_valor": "n:imposto/n:ICMS/*/n:vICMSST",
    "ipi_valor": "n:imposto/n:IPI/n:IPITrib/n:vIPI",
    "pis_valor": "n:imposto/n:PIS/*/n:vPIS",
    "cofins_valor": "n:imposto/n:COFINS/*/n:vCOFINS",
}


def _xml_dos_exemplos():
    """Lê os exemplos com o ElementTree puro (os arquivos são de confiança: estão no repositório)."""
    notas = {}
    for arquivo in sorted(EXEMPLOS.glob("*.xml")):
        try:
            raiz = ET.parse(arquivo).getroot()
        except ET.ParseError:
            continue
        inf = raiz.find(".//n:NFe/n:infNFe", NS) if raiz.tag.endswith("nfeProc") else raiz.find("n:infNFe", NS)
        if inf is None:
            continue
        notas[inf.get("Id")[3:]] = inf
    return notas


def _soma_xml(notas, campo):
    return sum((Decimal(inf.findtext(f"n:total/n:ICMSTot/n:{campo}", "0", NS)) for inf in notas.values()), Decimal(0))


def _soma_xml_itens(notas, caminho):
    total = Decimal(0)
    for inf in notas.values():
        for det in inf.findall("n:det", NS):
            total += sum((Decimal(e.text) for e in det.findall(caminho, NS)), Decimal(0))
    return total


def _decimal(texto: str, separador: str) -> Decimal:
    return Decimal(texto.replace(separador, ".")) if texto else Decimal(0)


@pytest.fixture(scope="module")
def xml_exemplos():
    notas = _xml_dos_exemplos()
    assert len(notas) == 5
    return notas


@pytest.mark.parametrize(("opcao", "delimitador", "separador"), [("--formato-br", ";", ","), ("--formato-us", ",", ".")])
def test_csv_relido_bate_com_os_xmls(tmp_path, xml_exemplos, opcao, delimitador, separador):
    saida = tmp_path / "planilhas"
    assert main([str(EXEMPLOS), "-s", str(saida), opcao, "-q"]) == 0

    with open(saida / "notas.csv", encoding="utf-8-sig", newline="") as arquivo:
        leitor = csv.DictReader(arquivo, delimiter=delimitador)
        assert leitor.fieldnames == [c.nome for c in COLUNAS_NOTAS]
        notas = list(leitor)
    with open(saida / "itens.csv", encoding="utf-8-sig", newline="") as arquivo:
        leitor = csv.DictReader(arquivo, delimiter=delimitador)
        assert leitor.fieldnames == [c.nome for c in COLUNAS_ITENS]
        itens = list(leitor)

    # Todas as linhas têm o número certo de colunas (nenhum separador "vazou" dos textos).
    assert all(None not in linha and None not in linha.values() for linha in notas + itens)
    assert {n["chave"] for n in notas} == set(xml_exemplos)
    assert len(itens) == sum(len(inf.findall("n:det", NS)) for inf in xml_exemplos.values())

    for coluna, campo in CAMPOS_TOTAIS.items():
        assert sum(_decimal(n[coluna], separador) for n in notas) == _soma_xml(xml_exemplos, campo), coluna
    for coluna, caminho in CAMPOS_ITENS.items():
        assert sum(_decimal(i[coluna], separador) for i in itens) == _soma_xml_itens(xml_exemplos, caminho), coluna

    # Por nota: a soma dos itens (indTot=1) bate com o total de produtos da própria nota.
    for nota in notas:
        soma = sum(_decimal(i["valor_total"], separador) for i in itens if i["chave"] == nota["chave"])
        assert soma == _decimal(nota["valor_produtos"], separador), nota["chave"]
        assert int(nota["qtd_itens"]) == sum(1 for i in itens if i["chave"] == nota["chave"])

    # Valor do resumo (sem a NFC-e cancelada) e valor bruto de todas as notas.
    assert _soma_xml(xml_exemplos, "vNF") == Decimal("4844.80")
    validas = [n for n in notas if n["situacao"] != "cancelada"]
    assert sum(_decimal(n["valor_total"], separador) for n in validas) == Decimal("4797.30")


def test_xlsx_relido_bate_com_os_xmls(tmp_path, xml_exemplos):
    openpyxl = pytest.importorskip("openpyxl")
    saida = tmp_path / "planilhas"
    assert main([str(EXEMPLOS), "-s", str(saida), "--xlsx", "--sem-csv", "-q"]) == 0
    livro = openpyxl.load_workbook(saida / "nfe_planilha.xlsx", read_only=True)
    assert livro.sheetnames == ["Notas", "Itens", "Ignorados"]

    def linhas(aba):
        valores = list(livro[aba].iter_rows(values_only=True))
        return [dict(zip(valores[0], linha)) for linha in valores[1:]]

    notas, itens, ignorados = linhas("Notas"), linhas("Itens"), linhas("Ignorados")
    assert {n["chave"] for n in notas} == set(xml_exemplos)
    assert all(isinstance(n["chave"], str) and len(n["chave"]) == 44 for n in notas)
    assert len(itens) == sum(len(inf.findall("n:det", NS)) for inf in xml_exemplos.values())
    assert len(ignorados) == 3

    def soma(linhas_, coluna):
        # O Excel guarda números como ponto flutuante; arredonda para centavos na conferência.
        return Decimal(str(round(sum(float(l[coluna] or 0) for l in linhas_), 2))).quantize(Decimal("0.01"))

    for coluna, campo in CAMPOS_TOTAIS.items():
        assert soma(notas, coluna) == _soma_xml(xml_exemplos, campo), coluna
    for coluna, caminho in CAMPOS_ITENS.items():
        if coluna == "quantidade":
            continue
        assert soma(itens, coluna) == _soma_xml_itens(xml_exemplos, caminho), coluna
    livro.close()
