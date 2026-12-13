"""Linha de comando ``nfe-planilha``."""

import subprocess
import sys
from decimal import Decimal as D

import pytest

from conftest import nfe_xml
from nfe_planilha import __version__
from nfe_planilha.cli import formatar_reais, main


def test_exemplos_gera_csvs_e_resumo(exemplos, tmp_path, capsys):
    saida = tmp_path / "planilhas"
    assert main([str(exemplos), "--saida", str(saida)]) == 0
    assert sorted(p.name for p in saida.iterdir()) == ["ignorados.csv", "itens.csv", "notas.csv"]
    texto = capsys.readouterr().out
    assert "Arquivos XML lidos:  8" in texto
    assert "Notas exportadas:    5  (NF-e: 4, NFC-e: 1)" in texto
    assert "Itens exportados:    13" in texto
    assert "Valor total:         R$ 4.797,30" in texto
    assert "Canceladas:          1 (R$ 47,50, fora do valor total)" in texto
    assert "Ignorados:           3" in texto
    assert "- evento de cancelamento: 1" in texto
    assert "- XML inválido: 1" in texto
    assert "- não é NF-e/NFC-e: 1" in texto
    assert "07_malformado.xml" in texto


def test_xlsx_e_sem_csv(exemplos, tmp_path):
    pytest.importorskip("openpyxl")
    saida = tmp_path / "s"
    assert main([str(exemplos), "-s", str(saida), "--xlsx", "--sem-csv", "-q"]) == 0
    assert [p.name for p in saida.iterdir()] == ["nfe_planilha.xlsx"]


def test_formato_us(exemplos, tmp_path):
    saida = tmp_path / "s"
    assert main([str(exemplos / "01_venda_normal.xml"), "-s", str(saida), "--formato-us", "-q"]) == 0
    linhas = (saida / "notas.csv").read_text(encoding="utf-8-sig").splitlines()
    assert linhas[0].startswith("chave,numero,serie,")
    assert ",945.00," in linhas[1]


def test_excel_texto(exemplos, tmp_path):
    saida = tmp_path / "s"
    assert main([str(exemplos / "01_venda_normal.xml"), "-s", str(saida), "--excel-texto", "-q"]) == 0
    assert '"=""35260312345678000195550010000010011102030400"""' in (saida / "notas.csv").read_text(
        encoding="utf-8-sig"
    )


def test_silencioso_nao_imprime(exemplos, tmp_path, capsys):
    assert main([str(exemplos), "-s", str(tmp_path / "s"), "--silencioso"]) == 0
    assert capsys.readouterr().out == ""


def test_formatos_sao_mutuamente_exclusivos(exemplos, capsys):
    with pytest.raises(SystemExit) as info:
        main([str(exemplos), "--formato-br", "--formato-us"])
    assert info.value.code == 2


def test_sem_csv_exige_xlsx(exemplos, capsys):
    with pytest.raises(SystemExit) as info:
        main([str(exemplos), "--sem-csv"])
    assert info.value.code == 2
    assert "--xlsx" in capsys.readouterr().err


def test_limite_mb_invalido(exemplos):
    with pytest.raises(SystemExit) as info:
        main([str(exemplos), "--limite-mb", "0"])
    assert info.value.code == 2


def test_limite_mb_pequeno_ignora_arquivos(tmp_path, capsys):
    (tmp_path / "nota.xml").write_text(nfe_xml(), encoding="utf-8")
    assert main([str(tmp_path / "nota.xml"), "-s", str(tmp_path / "s"), "--limite-mb", "0.001"]) == 1
    assert "arquivo grande demais: 1" in capsys.readouterr().err


def test_entrada_inexistente(tmp_path, capsys):
    assert main([str(tmp_path / "nao_existe"), "-s", str(tmp_path / "s")]) == 1
    assert "entrada não encontrada" in capsys.readouterr().err
    assert not (tmp_path / "s").exists()


def test_nenhuma_nota_valida(exemplos, tmp_path, capsys):
    assert main([str(exemplos / "07_malformado.xml"), "-s", str(tmp_path / "s")]) == 1
    erro = capsys.readouterr().err
    assert "nenhuma NF-e/NFC-e" in erro and "XML inválido: 1" in erro


def test_xlsx_sem_openpyxl(exemplos, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("nfe_planilha.cli.xlsx_disponivel", lambda: False)
    assert main([str(exemplos), "-s", str(tmp_path / "s"), "--xlsx"]) == 1
    assert "openpyxl" in capsys.readouterr().err


def test_erro_ao_gravar(exemplos, tmp_path, capsys):
    bloqueio = tmp_path / "arquivo"
    bloqueio.write_text("não é pasta")
    assert main([str(exemplos), "-s", str(bloqueio / "sub")]) == 1
    assert "não foi possível gravar" in capsys.readouterr().err


def test_sem_ignorados_nao_gera_ignorados_csv(exemplos, tmp_path):
    saida = tmp_path / "s"
    assert main([str(exemplos / "01_venda_normal.xml"), "-s", str(saida), "-q"]) == 0
    assert not (saida / "ignorados.csv").exists()


@pytest.mark.parametrize(
    ("valor", "texto"),
    [("0", "R$ 0,00"), ("1234.5", "R$ 1.234,50"), ("1234567.891", "R$ 1.234.567,89"), ("-3", "-R$ 3,00")],
)
def test_formatar_reais(valor, texto):
    assert formatar_reais(D(valor)) == texto


def test_python_m_e_versao():
    resultado = subprocess.run(
        [sys.executable, "-m", "nfe_planilha", "--version"], capture_output=True, text=True, check=False
    )
    assert resultado.returncode == 0
    assert resultado.stdout.strip() == f"nfe-planilha {__version__}"
