"""Exportação para CSV e XLSX."""

import csv
from datetime import datetime
from decimal import Decimal as D

import pytest

from conftest import item_xml, nfe_xml
from nfe_planilha import (
    COLUNAS_ITENS,
    COLUNAS_NOTAS,
    Ignorado,
    exportar_csv,
    exportar_ignorados_csv,
    exportar_xlsx,
    ler_nfe,
    ler_nfe_bytes,
)
from nfe_planilha.exportar import FORMATOS, MOEDA, TEXTO, formatar_celula, normalizar_decimal


def _ler_csv(caminho, delimitador=";"):
    with open(caminho, encoding="utf-8-sig", newline="") as arquivo:
        return list(csv.DictReader(arquivo, delimiter=delimitador))


@pytest.fixture
def nota_01(exemplos):
    return ler_nfe(exemplos / "01_venda_normal.xml")


def test_gera_notas_e_itens_com_cabecalho(tmp_path, nota_01):
    caminho_notas, caminho_itens = exportar_csv([nota_01], tmp_path / "saida")
    assert caminho_notas.name == "notas.csv" and caminho_itens.name == "itens.csv"
    with open(caminho_notas, encoding="utf-8-sig") as arquivo:
        assert arquivo.readline().strip().split(";") == [c.nome for c in COLUNAS_NOTAS]
    with open(caminho_itens, encoding="utf-8-sig") as arquivo:
        assert arquivo.readline().strip().split(";") == [c.nome for c in COLUNAS_ITENS]


def test_csv_tem_bom_e_crlf(tmp_path, nota_01):
    caminho_notas, _ = exportar_csv([nota_01], tmp_path)
    bruto = caminho_notas.read_bytes()
    assert bruto.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" in bruto and b"\r\r\n" not in bruto
    assert "saída".encode() in bruto  # UTF-8


def test_formato_br(tmp_path, nota_01):
    (linha,) = _ler_csv(exportar_csv([nota_01], tmp_path)[0])
    assert linha["chave"] == "35260312345678000195550010000010011102030400"
    assert linha["valor_total"] == "945,00"
    assert linha["pis_valor"] == "14,85"
    assert linha["data_emissao"] == "05/03/2026 10:15:00"
    assert linha["modelo"] == "NF-e"
    assert linha["tipo"] == "saída"
    assert linha["qtd_itens"] == "1"
    assert linha["situacao"] == "sem protocolo"
    assert linha["destinatario_nome"] == "Cliente Exemplo"


def test_formato_us(tmp_path, nota_01):
    caminho_notas, caminho_itens = exportar_csv([nota_01], tmp_path, formato="us")
    (linha,) = _ler_csv(caminho_notas, ",")
    assert linha["valor_total"] == "945.00"
    assert linha["data_emissao"] == "2026-03-05 10:15:00"
    (item,) = _ler_csv(caminho_itens, ",")
    assert item["quantidade"] == "2.00"
    assert item["valor_unitario"] == "450.00"
    assert item["icms_aliquota"] == "12.00"


def test_itens_uma_linha_por_produto(tmp_path, exemplos):
    nota = ler_nfe(exemplos / "03_varios_itens.xml")
    itens = _ler_csv(exportar_csv([nota], tmp_path)[1])
    assert len(itens) == 5
    assert {i["chave"] for i in itens} == {nota.chave}
    assert [i["n_item"] for i in itens] == ["1", "2", "3", "4", "5"]
    assert [i["icms_grupo"] for i in itens] == ["ICMS00", "ICMS10", "ICMS40", "ICMS60", "ICMS20"]


def test_csosn_na_coluna_de_cst(tmp_path, exemplos):
    nota = ler_nfe(exemplos / "02_simples_nacional.xml")
    itens = _ler_csv(exportar_csv([nota], tmp_path)[1])
    assert [i["icms_cst_csosn"] for i in itens] == ["102", "500", "101"]


def test_formato_desconhecido(tmp_path, nota_01):
    with pytest.raises(ValueError, match="formato desconhecido"):
        exportar_csv([nota_01], tmp_path, formato="xx")


def test_lista_vazia_gera_so_cabecalho(tmp_path):
    caminho_notas, caminho_itens = exportar_csv([], tmp_path)
    assert _ler_csv(caminho_notas) == [] and _ler_csv(caminho_itens) == []


def test_excel_texto_protege_codigos(tmp_path, nota_01):
    (linha,) = _ler_csv(exportar_csv([nota_01], tmp_path, excel_texto=True)[0])
    assert linha["chave"] == '="35260312345678000195550010000010011102030400"'
    assert linha["emitente_documento"] == '="12345678000195"'
    assert linha["valor_total"] == "945,00"  # números continuam números


def test_campos_vazios_ficam_vazios(tmp_path):
    nota = ler_nfe_bytes(nfe_xml(dest=None, modelo="65"))
    (linha,) = _ler_csv(exportar_csv([nota], tmp_path)[0])
    assert linha["destinatario_documento"] == ""
    assert linha["protocolo"] == "" and linha["data_autorizacao"] == ""


@pytest.mark.parametrize("perigoso", ["=1+1", "+1", "-1+1", "@SUM(A1)", "=HYPERLINK(\"http://exemplo.invalid\")"])
def test_protege_contra_injecao_de_formula(tmp_path, perigoso):
    nota = ler_nfe_bytes(nfe_xml(itens=[item_xml(1, descricao=perigoso, codigo=perigoso[:5])]))
    _, caminho_itens = exportar_csv([nota], tmp_path)
    (item,) = _ler_csv(caminho_itens)
    assert item["descricao"] == "'" + perigoso
    assert item["codigo"].startswith("'")


def test_valores_negativos_continuam_numeros():
    assert formatar_celula(D("-5.00"), MOEDA, FORMATOS["br"]) == "-5,00"


@pytest.mark.parametrize(
    ("entrada", "saida"),
    [("2.0000", "2.00"), ("450.0000000000", "450.00"), ("1.6500", "1.65"), ("0.123400", "0.1234"),
     ("100", "100.00"), ("0", "0.00"), ("12.5", "12.50"), ("1234567.891", "1234567.891")],
)
def test_normalizar_decimal(entrada, saida):
    assert format(normalizar_decimal(D(entrada)), "f") == saida


def test_formatar_celula_tipos():
    br = FORMATOS["br"]
    assert formatar_celula(None, TEXTO, br) == ""
    assert formatar_celula("", TEXTO, br) == ""
    assert formatar_celula(7, TEXTO, br) == "7"
    assert formatar_celula(datetime(2026, 1, 2, 3, 4, 5), TEXTO, br) == "02/01/2026 03:04:05"
    assert formatar_celula('a"b', "codigo", br, excel_texto=True) == '="a""b"'


def test_avisos_vao_para_a_coluna(tmp_path):
    nota = ler_nfe_bytes(nfe_xml(v_prod="150.00", data="<dhEmi>ontem</dhEmi>"))
    (linha,) = _ler_csv(exportar_csv([nota], tmp_path)[0])
    assert "soma dos itens" in linha["avisos"] and " | " in linha["avisos"]


def test_exportar_ignorados(tmp_path):
    caminho = exportar_ignorados_csv(
        [Ignorado("a.xml", "XML inválido", "XML malformado"), Ignorado("b.xml", "nota duplicada")],
        tmp_path / "sub" / "ignorados.csv",
    )
    linhas = _ler_csv(caminho)
    assert [l["arquivo"] for l in linhas] == ["a.xml", "b.xml"]
    assert linhas[1]["detalhe"] == ""


# ----------------------------------------------------------------------------- XLSX
@pytest.fixture
def openpyxl():
    return pytest.importorskip("openpyxl")


def test_xlsx_abas_e_tipos(tmp_path, exemplos, openpyxl):
    notas = [ler_nfe(exemplos / "01_venda_normal.xml"), ler_nfe(exemplos / "03_varios_itens.xml")]
    caminho = exportar_xlsx(notas, tmp_path / "x" / "planilha.xlsx", ignorados=[Ignorado("z.xml", "XML inválido")])
    livro = openpyxl.load_workbook(caminho)
    assert livro.sheetnames == ["Notas", "Itens", "Ignorados"]
    aba = livro["Notas"]
    cabecalho = [c.value for c in aba[1]]
    assert cabecalho == [c.nome for c in COLUNAS_NOTAS]
    linha = {nome: aba.cell(row=2, column=i + 1).value for i, nome in enumerate(cabecalho)}
    assert linha["chave"] == notas[0].chave and isinstance(linha["chave"], str)
    assert linha["valor_total"] == pytest.approx(945.00)
    assert linha["numero"] == 1001
    assert linha["data_emissao"] == datetime(2026, 3, 5, 10, 15)
    assert linha["destinatario_documento"] == "98765432000198"
    assert aba.freeze_panes == "A2"
    assert livro["Itens"].max_row == 1 + 6
    assert livro["Ignorados"]["A2"].value == "z.xml"


def test_xlsx_sem_ignorados_tem_duas_abas(tmp_path, nota_01, openpyxl):
    livro = openpyxl.load_workbook(exportar_xlsx([nota_01], tmp_path / "p.xlsx"))
    assert livro.sheetnames == ["Notas", "Itens"]


def test_xlsx_nunca_grava_formula(tmp_path, openpyxl):
    nota = ler_nfe_bytes(nfe_xml(itens=[item_xml(1, descricao="=1+2")]))
    livro = openpyxl.load_workbook(exportar_xlsx([nota], tmp_path / "p.xlsx"))
    celulas = [c for aba in livro for linha in aba.iter_rows() for c in linha]
    assert not [c for c in celulas if c.data_type == "f"]
    descricao = [c for c in celulas if c.value == "=1+2"]
    assert descricao and descricao[0].data_type == "s"


def test_xlsx_sem_openpyxl_da_erro_claro(tmp_path, nota_01, monkeypatch):
    import builtins

    importar = builtins.__import__

    def sem_openpyxl(nome, *args, **kwargs):
        if nome.startswith("openpyxl"):
            raise ImportError("simulado")
        return importar(nome, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", sem_openpyxl)
    with pytest.raises(RuntimeError, match="pip install"):
        exportar_xlsx([nota_01], tmp_path / "p.xlsx")
