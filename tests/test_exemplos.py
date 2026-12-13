"""Leitura dos XMLs fictícios de ``exemplos/``, campo a campo."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

import pytest

from nfe_planilha import EventoNFe, NaoENFe, XMLInvalido, ler_nfe

BRT = timezone(timedelta(hours=-3))


def test_venda_normal(exemplos):
    nota = ler_nfe(exemplos / "01_venda_normal.xml")
    assert nota.chave == "35260312345678000195550010000010011102030400"
    assert nota.numero == 1001
    assert nota.serie == "1"
    assert nota.modelo == "55"
    assert nota.descricao_modelo == "NF-e"
    assert nota.data_emissao == datetime(2026, 3, 5, 10, 15, tzinfo=BRT)
    assert nota.tipo == "saída"
    assert nota.natureza_operacao == "Venda de mercadoria"
    assert nota.ambiente == "homologação"
    assert nota.emitente.documento == "12345678000195"
    assert nota.emitente.nome == "Loja Exemplo LTDA"
    assert nota.emitente.uf == "SP"
    assert nota.emitente.ie == "111222333444"
    assert nota.emitente.tipo_documento == "CNPJ"
    assert nota.destinatario is not None
    assert nota.destinatario.documento == "98765432000198"
    assert nota.destinatario.nome == "Cliente Exemplo"
    assert nota.destinatario.uf == "RJ"
    assert nota.valor_total == D("945.00")
    assert nota.valor_produtos == D("900.00")
    assert nota.icms_base == D("900.00")
    assert nota.icms_valor == D("108.00")
    assert nota.ipi_valor == D("45.00")
    assert nota.pis_valor == D("14.85")
    assert nota.cofins_valor == D("68.40")
    assert nota.situacao == "sem protocolo"
    assert not nota.tem_protocolo
    assert nota.avisos == []
    assert nota.arquivo.endswith("01_venda_normal.xml")


def test_venda_normal_item(exemplos):
    (item,) = ler_nfe(exemplos / "01_venda_normal.xml").itens
    assert item.n_item == 1
    assert item.codigo == "CAD-001"
    assert item.ean == ""  # "SEM GTIN" vira vazio
    assert item.ncm == "94013000"
    assert item.cfop == "6102"
    assert item.quantidade == D("2.0000")
    assert item.valor_unitario == D("450.0000000000")
    assert item.valor_total == D("900.00")
    assert item.icms_grupo == "ICMS00"
    assert item.icms_origem == "0"
    assert item.icms_cst == "00"
    assert (item.icms_base, item.icms_aliquota, item.icms_valor) == (D("900.00"), D("12.0000"), D("108.00"))
    assert (item.ipi_cst, item.ipi_base, item.ipi_aliquota, item.ipi_valor) == ("50", D("900.00"), D("5.0000"), D("45.00"))
    assert (item.pis_cst, item.pis_aliquota, item.pis_valor) == ("01", D("1.6500"), D("14.85"))
    assert (item.cofins_cst, item.cofins_aliquota, item.cofins_valor) == ("01", D("7.6000"), D("68.40"))
    assert not item.simples_nacional


def test_simples_nacional_csosn(exemplos):
    nota = ler_nfe(exemplos / "02_simples_nacional.xml")
    assert nota.emitente.nome == "Papelaria Exemplo ME"
    assert nota.emitente.documento == "11222333000181"
    assert nota.numero == 57
    assert [i.icms_grupo for i in nota.itens] == ["ICMSSN102", "ICMSSN500", "ICMSSN101"]
    assert [i.icms_cst for i in nota.itens] == ["102", "500", "101"]
    assert all(i.simples_nacional for i in nota.itens)
    assert nota.itens[0].desconto == D("5.00")
    assert nota.itens[1].pis_cst == "04"
    assert nota.valor_produtos == D("249.90")
    assert nota.desconto == D("5.00")
    assert nota.valor_total == D("244.90")
    assert nota.avisos == []


def test_varios_itens_grupos_de_icms(exemplos):
    nota = ler_nfe(exemplos / "03_varios_itens.xml")
    assert len(nota.itens) == 5
    assert [i.n_item for i in nota.itens] == [1, 2, 3, 4, 5]
    assert [i.icms_grupo for i in nota.itens] == ["ICMS00", "ICMS10", "ICMS40", "ICMS60", "ICMS20"]
    assert nota.itens[0].frete == D("30.00")
    com_st = nota.itens[1]
    assert com_st.icms_st_base is not None and com_st.icms_st_valor is not None
    assert sum(i.icms_st_valor or D(0) for i in nota.itens) == nota.icms_st_valor == D("35.64")
    assert nota.icms_st_base == D("693.00")
    assert nota.icms_base == D("994.91")
    assert nota.icms_valor == D("179.08")
    assert nota.frete == D("30.00")
    assert nota.desconto == D("15.00")
    assert nota.valor_produtos == D("1408.76")
    assert nota.valor_total == D("1459.40")
    assert sum(i.valor_total for i in nota.itens) == nota.valor_produtos
    assert nota.avisos == []


def test_nfeproc_com_protocolo(exemplos):
    nota = ler_nfe(exemplos / "04_autorizada_nfeproc.xml")
    assert nota.chave == "35260312345678000195550010000010031304050601"
    assert nota.protocolo == "135260000012345"
    assert nota.status_codigo == "100"
    assert nota.status_motivo
    assert nota.situacao == "autorizada"
    assert nota.tem_protocolo
    assert nota.data_autorizacao is not None
    assert [i.icms_grupo for i in nota.itens] == ["ICMS00", "ICMS90"]
    assert nota.itens[1].icms_origem == "1"
    assert nota.itens[1].ipi_cst == "53"
    assert nota.itens[1].ipi_valor is None
    assert nota.valor_total == D("2148.00")
    assert nota.icms_valor == D("323.64")
    assert nota.avisos == []


def test_nfce_consumidor_com_cpf(exemplos):
    nota = ler_nfe(exemplos / "05_nfce_consumidor.xml")
    assert nota.modelo == "65"
    assert nota.descricao_modelo == "NFC-e"
    assert nota.serie == "2"
    assert nota.numero == 345
    assert nota.destinatario is not None
    assert nota.destinatario.documento == "12345678909"
    assert nota.destinatario.tipo_documento == "CPF"
    assert nota.valor_total == D("47.50")
    assert nota.protocolo == "135260000067890"
    assert len(nota.itens) == 2
    assert nota.avisos == []


def test_evento_de_cancelamento_nao_e_nota(exemplos):
    with pytest.raises(EventoNFe) as info:
        ler_nfe(exemplos / "06_evento_cancelamento.xml")
    evento = info.value
    assert evento.cancelamento
    assert evento.registrado
    assert evento.tipo_evento == "110111"
    assert evento.chave == "35260312345678000195650020000003451405060700"
    assert evento.motivo == "evento de cancelamento"


def test_malformado(exemplos):
    with pytest.raises(XMLInvalido) as info:
        ler_nfe(exemplos / "07_malformado.xml")
    assert "linha" in str(info.value)
    assert info.value.origem.endswith("07_malformado.xml")


def test_outro_documento(exemplos):
    with pytest.raises(NaoENFe) as info:
        ler_nfe(exemplos / "08_outro_documento.xml")
    assert "pedido" in str(info.value)


def test_exemplos_sao_ficticios(exemplos):
    for arquivo in sorted(exemplos.glob("*.xml")):
        texto = arquivo.read_text(encoding="utf-8")
        if arquivo.name.startswith(("01", "02", "03", "04", "05")):
            assert "SEM VALOR FISCAL" in texto
            assert "<tpAmb>2</tpAmb>" in texto  # homologação
