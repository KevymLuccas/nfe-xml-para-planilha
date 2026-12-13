"""Processamento em lote: pastas, ZIPs, duplicadas, eventos e arquivos ignorados."""

import zipfile
from decimal import Decimal as D

import pytest

from conftest import evento_cancelamento_xml, montar_chave, nfe_xml
from nfe_planilha import ZipInvalido, iterar_xmls, processar
from nfe_planilha import lote as modulo_lote


def test_processar_pasta_de_exemplos(exemplos):
    resultado = processar(exemplos)
    assert resultado.arquivos_lidos == 8
    assert len(resultado.notas) == 5
    assert resultado.itens == 13
    assert resultado.por_modelo() == {"NF-e": 4, "NFC-e": 1}
    assert resultado.por_motivo() == {
        "evento de cancelamento": 1,
        "XML inválido": 1,
        "não é NF-e/NFC-e": 1,
    }
    # A NFC-e 345 tem evento de cancelamento registrado no mesmo lote.
    (cancelada,) = resultado.canceladas
    assert cancelada.numero == 345
    assert cancelada.situacao == "cancelada"
    assert resultado.valor_canceladas == D("47.50")
    assert resultado.valor_total == D("945.00") + D("244.90") + D("1459.40") + D("2148.00")
    assert resultado.valor_total == D("4797.30")


def test_notas_ordenadas_por_data(exemplos):
    notas = processar(exemplos).notas
    datas = [n.data_emissao for n in notas]
    assert datas == sorted(datas)


def test_entrada_unica_ou_lista(exemplos):
    unico = processar(exemplos / "01_venda_normal.xml")
    assert [n.numero for n in unico.notas] == [1001]
    varios = processar([str(exemplos / "01_venda_normal.xml"), exemplos / "02_simples_nacional.xml"])
    assert sorted(n.numero for n in varios.notas) == [57, 1001]


def test_entrada_inexistente(tmp_path):
    with pytest.raises(FileNotFoundError):
        processar(tmp_path / "nao_existe")


def test_pasta_recursiva_e_extensoes(escrever, tmp_path):
    escrever("a/b/c/nota1.xml", nfe_xml(numero=1))
    escrever("a/NOTA2.XML", nfe_xml(numero=2))
    escrever("a/leia-me.txt", "não é xml")
    escrever("a/planilha.csv", "x;y")
    escrever("fora_da_pasta.xml", nfe_xml(numero=3))
    resultado = processar(tmp_path / "xmls" / "a")
    assert sorted(n.numero for n in resultado.notas) == [1, 2]
    assert resultado.arquivos_lidos == 2
    assert resultado.ignorados == []


def test_duplicada_pela_chave(escrever, tmp_path):
    escrever("lote1/nota.xml", nfe_xml())
    escrever("lote2/nota.xml", nfe_xml())
    resultado = processar(tmp_path / "xmls")
    assert len(resultado.notas) == 1
    (ignorado,) = resultado.ignorados
    assert ignorado.motivo == "nota duplicada"
    assert "lote2" in ignorado.arquivo


def test_duplicada_mantem_a_versao_com_protocolo(escrever, tmp_path):
    escrever("a_sem_protocolo.xml", nfe_xml())
    escrever("b_com_protocolo.xml", nfe_xml(proc=True))
    resultado = processar(tmp_path / "xmls")
    (nota,) = resultado.notas
    assert nota.tem_protocolo
    assert nota.arquivo.endswith("b_com_protocolo.xml")
    (ignorado,) = resultado.ignorados
    assert ignorado.arquivo.endswith("a_sem_protocolo.xml")
    assert "protocolo" in ignorado.detalhe


def test_cancelamento_registrado_marca_a_nota(escrever, tmp_path):
    escrever("nota.xml", nfe_xml(proc=True))
    escrever("cancelamento.xml", evento_cancelamento_xml(montar_chave()))
    resultado = processar(tmp_path / "xmls")
    (nota,) = resultado.notas
    assert nota.cancelada and nota.situacao == "cancelada"
    assert resultado.valor_total == D("0")
    assert resultado.valor_canceladas == D("100.00")


def test_cancelamento_sem_retorno_da_sefaz_nao_cancela(escrever, tmp_path):
    escrever("nota.xml", nfe_xml(proc=True))
    escrever("cancelamento.xml", evento_cancelamento_xml(montar_chave(), c_stat=None))
    resultado = processar(tmp_path / "xmls")
    assert resultado.notas[0].situacao == "autorizada"
    assert resultado.por_motivo() == {"evento de cancelamento": 1}


def test_cancelamento_rejeitado_nao_cancela(escrever, tmp_path):
    escrever("nota.xml", nfe_xml(proc=True))
    escrever("cancelamento.xml", evento_cancelamento_xml(montar_chave(), c_stat="573"))
    assert processar(tmp_path / "xmls").notas[0].situacao == "autorizada"


def test_outro_evento_e_ignorado_sem_cancelar(escrever, tmp_path):
    escrever("nota.xml", nfe_xml(proc=True))
    escrever("cce.xml", evento_cancelamento_xml(montar_chave(), tp_evento="110110"))
    resultado = processar(tmp_path / "xmls")
    assert resultado.notas[0].situacao == "autorizada"
    assert resultado.por_motivo() == {"evento (não é nota)": 1}


def test_zip_com_notas_e_pastas(tmp_path):
    caminho = tmp_path / "lote.zip"
    with zipfile.ZipFile(caminho, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("2026/04/nota1.xml", nfe_xml(numero=1))
        zf.writestr("2026/04/nota2.xml", nfe_xml(numero=2, proc=True))
        zf.writestr("2026/04/cancel.xml", evento_cancelamento_xml(montar_chave(numero=2)))
        zf.writestr("__MACOSX/2026/._nota1.xml", b"\x00\x05\x16\x07lixo")
        zf.writestr("leia-me.txt", "ignorado")
    resultado = processar(caminho)
    assert sorted(n.numero for n in resultado.notas) == [1, 2]
    assert [n.numero for n in resultado.canceladas] == [2]
    assert resultado.arquivos_lidos == 3
    assert all(n.arquivo.startswith(f"{caminho}:2026/04/") for n in resultado.notas)


def test_zip_dentro_de_pasta(tmp_path):
    pasta = tmp_path / "entrada"
    pasta.mkdir()
    with zipfile.ZipFile(pasta / "lote.zip", "w") as zf:
        zf.writestr("nota.xml", nfe_xml())
    assert len(processar(pasta).notas) == 1


def test_zip_nao_extrai_nada_para_o_disco(tmp_path):
    # Nome com "../" (zip slip): o conteúdo é lido apenas em memória.
    pasta = tmp_path / "entrada"
    pasta.mkdir()
    with zipfile.ZipFile(pasta / "lote.zip", "w") as zf:
        zf.writestr("../../fora.xml", nfe_xml())
    antes = sorted(p.name for p in tmp_path.rglob("*"))
    assert len(processar(pasta).notas) == 1
    assert sorted(p.name for p in tmp_path.rglob("*")) == antes
    assert not (tmp_path / "fora.xml").exists()


def test_zip_corrompido(escrever, tmp_path):
    caminho = escrever("quebrado.zip", b"PK\x03\x04 isto nao e um zip")
    resultado = processar(caminho)
    (ignorado,) = resultado.ignorados
    assert ignorado.motivo == ZipInvalido.motivo


def test_zip_com_membro_grande_demais(tmp_path):
    caminho = tmp_path / "lote.zip"
    with zipfile.ZipFile(caminho, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("grande.xml", nfe_xml() + "<!--" + "x" * 50_000 + "-->")
        zf.writestr("pequena.xml", nfe_xml(numero=2))
    resultado = processar(caminho, limite_bytes=20_000)
    assert [n.numero for n in resultado.notas] == [2]
    assert resultado.por_motivo() == {"arquivo grande demais": 1}


def test_zip_com_senha_e_ignorado(tmp_path):
    caminho = tmp_path / "lote.zip"
    with zipfile.ZipFile(caminho, "w") as zf:
        zf.writestr("protegida.xml", b"conteudo cifrado")
    # O zipfile não grava ZIP criptografado: liga o bit 0 ("encrypted") dos cabeçalhos à mão.
    dados = bytearray(caminho.read_bytes())
    dados[6] |= 0x1  # cabeçalho local
    dados[dados.index(b"PK\x01\x02") + 8] |= 0x1  # diretório central
    caminho.write_bytes(bytes(dados))
    resultado = processar(caminho)
    (ignorado,) = resultado.ignorados
    assert ignorado.motivo == ZipInvalido.motivo
    assert "senha" in ignorado.detalhe


def test_zip_com_arquivos_demais(tmp_path, monkeypatch):
    monkeypatch.setattr(modulo_lote, "MAX_MEMBROS_ZIP", 2)
    caminho = tmp_path / "lote.zip"
    with zipfile.ZipFile(caminho, "w") as zf:
        for numero in range(1, 4):
            zf.writestr(f"n{numero}.xml", nfe_xml(numero=numero))
    resultado = processar(caminho)
    assert resultado.notas == []
    assert resultado.por_motivo() == {ZipInvalido.motivo: 1}


def test_xml_avulso_grande_demais(escrever, tmp_path):
    escrever("nota.xml", nfe_xml())
    resultado = processar(tmp_path / "xmls", limite_bytes=1000)
    assert resultado.notas == []
    assert resultado.por_motivo() == {"arquivo grande demais": 1}


def test_erro_inesperado_nao_derruba_o_lote(escrever, tmp_path, monkeypatch):
    escrever("a.xml", nfe_xml(numero=1))
    escrever("b.xml", nfe_xml(numero=2))
    original = modulo_lote.ler_nfe_bytes

    def falhar_na_primeira(dados, origem="", **kwargs):
        if origem.endswith("a.xml"):
            raise ValueError("falha simulada")
        return original(dados, origem, **kwargs)

    monkeypatch.setattr(modulo_lote, "ler_nfe_bytes", falhar_na_primeira)
    resultado = processar(tmp_path / "xmls")
    assert [n.numero for n in resultado.notas] == [2]
    (ignorado,) = resultado.ignorados
    assert ignorado.motivo == "erro inesperado"
    assert "ValueError: falha simulada" in ignorado.detalhe


def test_iterar_xmls_devolve_bytes_ou_erro(tmp_path):
    (tmp_path / "ok.xml").write_text(nfe_xml(), encoding="utf-8")
    (tmp_path / "ruim.zip").write_bytes(b"nada")
    itens = dict(iterar_xmls(tmp_path))
    assert isinstance(itens[str(tmp_path / "ok.xml")], bytes)
    assert isinstance(itens[str(tmp_path / "ruim.zip")], ZipInvalido)
