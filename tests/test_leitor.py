"""Leitor com XMLs montados em memória: variações de leiaute e grupos opcionais."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

import pytest

from conftest import DEST_CNPJ, item_xml, montar_chave, nfe_xml
from nfe_planilha import NaoENFe, ler_nfe, ler_nfe_bytes


def _unico_item(icms: str | None = None, **kwargs):
    nota = ler_nfe_bytes(nfe_xml(itens=[item_xml(1, icms=icms, **kwargs)]))
    return nota.itens[0]


def test_xml_montado_e_lido_sem_avisos():
    nota = ler_nfe_bytes(nfe_xml())
    assert nota.chave == montar_chave()
    assert nota.numero == 9001
    assert nota.valor_total == D("100.00")
    assert nota.avisos == []


def test_aceita_texto_str_e_bytes():
    texto = nfe_xml()
    assert ler_nfe_bytes(texto).chave == ler_nfe_bytes(texto.encode("utf-8")).chave


def test_ler_nfe_aceita_str_e_path(escrever):
    caminho = escrever("nota.xml", nfe_xml())
    assert ler_nfe(str(caminho)).chave == ler_nfe(caminho).chave


def test_xml_sem_namespace():
    nota = ler_nfe_bytes(nfe_xml(namespace=False))
    assert nota.numero == 9001
    assert nota.itens[0].icms_grupo == "ICMS00"


def test_xml_em_iso_8859_1():
    xml = nfe_xml(
        declaracao='<?xml version="1.0" encoding="ISO-8859-1"?>',
        itens=[item_xml(1, descricao="Cadeira de ação ficticia")],
    )
    nota = ler_nfe_bytes(xml.encode("latin-1"))
    assert nota.itens[0].descricao == "Cadeira de ação ficticia"


def test_namespace_estranho_nao_e_nfe():
    xml = nfe_xml().replace("http://www.portalfiscal.inf.br/nfe", "urn:outro:documento")
    with pytest.raises(NaoENFe):
        ler_nfe_bytes(xml)


def test_outro_documento_fiscal_nao_e_nfe():
    with pytest.raises(NaoENFe, match="cteProc"):
        ler_nfe_bytes('<cteProc xmlns="http://www.portalfiscal.inf.br/cte"><CTe/></cteProc>')


def test_nfe_sem_infnfe():
    with pytest.raises(NaoENFe, match="infNFe"):
        ler_nfe_bytes('<NFe xmlns="http://www.portalfiscal.inf.br/nfe"></NFe>')


def test_nota_de_entrada():
    assert ler_nfe_bytes(nfe_xml(tp_nf="0")).tipo == "entrada"


def test_icmssn900_completo():
    item = _unico_item(
        "<ICMSSN900><orig>0</orig><CSOSN>900</CSOSN><modBC>3</modBC><vBC>100.00</vBC>"
        "<pICMS>4.0000</pICMS><vICMS>4.00</vICMS><modBCST>4</modBCST><vBCST>150.00</vBCST>"
        "<pICMSST>18.0000</pICMSST><vICMSST>23.00</vICMSST></ICMSSN900>"
    )
    assert item.icms_grupo == "ICMSSN900"
    assert item.icms_cst == "900"
    assert item.simples_nacional
    assert (item.icms_base, item.icms_aliquota, item.icms_valor) == (D("100.00"), D("4.0000"), D("4.00"))
    assert (item.icms_st_base, item.icms_st_valor) == (D("150.00"), D("23.00"))


def test_icmssn201_com_st():
    item = _unico_item(
        "<ICMSSN201><orig>2</orig><CSOSN>201</CSOSN><modBCST>4</modBCST><vBCST>140.00</vBCST>"
        "<pICMSST>18.0000</pICMSST><vICMSST>7.20</vICMSST><pCredSN>1.2500</pCredSN>"
        "<vCredICMSSN>1.25</vCredICMSSN></ICMSSN201>"
    )
    assert (item.icms_grupo, item.icms_cst, item.icms_origem) == ("ICMSSN201", "201", "2")
    assert item.icms_base is None
    assert item.icms_st_valor == D("7.20")


def test_icms_part():
    item = _unico_item(
        "<ICMSPart><orig>0</orig><CST>90</CST><modBC>3</modBC><vBC>100.00</vBC><pICMS>12.0000</pICMS>"
        "<vICMS>12.00</vICMS><modBCST>4</modBCST><vBCST>120.00</vBCST><pICMSST>18.0000</pICMSST>"
        "<vICMSST>9.60</vICMSST><pBCOp>100.0000</pBCOp><UFST>RJ</UFST></ICMSPart>"
    )
    assert (item.icms_grupo, item.icms_cst, item.icms_valor, item.icms_st_valor) == (
        "ICMSPart", "90", D("12.00"), D("9.60"),
    )


def test_icms_st_repasse():
    item = _unico_item(
        "<ICMSST><orig>0</orig><CST>41</CST><vBCSTRet>80.00</vBCSTRet><vICMSSTRet>14.40</vICMSSTRet>"
        "<vBCSTDest>0.00</vBCSTDest><vICMSSTDest>0.00</vICMSSTDest></ICMSST>"
    )
    assert (item.icms_grupo, item.icms_cst) == ("ICMSST", "41")
    assert item.icms_valor is None


def test_ipi_tributado_e_nao_tributado():
    tributado = _unico_item(
        imposto_extra="<IPI><cEnq>999</cEnq><IPITrib><CST>50</CST><vBC>100.00</vBC>"
        "<pIPI>10.0000</pIPI><vIPI>10.00</vIPI></IPITrib></IPI>"
    )
    assert (tributado.ipi_cst, tributado.ipi_valor, tributado.ipi_aliquota) == ("50", D("10.00"), D("10.0000"))
    nao_tributado = _unico_item(imposto_extra="<IPI><cEnq>999</cEnq><IPINT><CST>53</CST></IPINT></IPI>")
    assert (nao_tributado.ipi_cst, nao_tributado.ipi_valor) == ("53", None)


def test_pis_e_cofins_por_quantidade():
    xml = nfe_xml().replace(
        "<PIS><PISNT><CST>07</CST></PISNT></PIS>",
        "<PIS><PISQtde><CST>03</CST><qBCProd>10.0000</qBCProd><vAliqProd>0.5000</vAliqProd>"
        "<vPIS>5.00</vPIS></PISQtde></PIS>",
    ).replace(
        "<COFINS><COFINSNT><CST>07</CST></COFINSNT></COFINS>",
        "<COFINS><COFINSOutr><CST>99</CST><vBC>100.00</vBC><pCOFINS>3.0000</pCOFINS>"
        "<vCOFINS>3.00</vCOFINS></COFINSOutr></COFINS>",
    )
    item = ler_nfe_bytes(xml).itens[0]
    assert (item.pis_cst, item.pis_base, item.pis_valor) == ("03", None, D("5.00"))
    assert (item.cofins_cst, item.cofins_base, item.cofins_valor) == ("99", D("100.00"), D("3.00"))


def test_nota_sem_destinatario():
    nota = ler_nfe_bytes(nfe_xml(dest=None, modelo="65"))
    assert nota.destinatario is None
    assert nota.descricao_modelo == "NFC-e"


def test_destinatario_estrangeiro():
    dest = DEST_CNPJ.replace("<CNPJ>98765432000198</CNPJ>", "<idEstrangeiro>AB123456</idEstrangeiro>")
    nota = ler_nfe_bytes(nfe_xml(dest=dest))
    assert nota.destinatario.documento == "AB123456"
    assert nota.destinatario.tipo_documento == "estrangeiro"


def test_tolera_grupos_opcionais_ausentes():
    xml = nfe_xml()
    for trecho in ("<transp><modFrete>9</modFrete></transp>",):
        xml = xml.replace(trecho, "")
    inicio, fim = xml.index("<pag>"), xml.index("</pag>") + len("</pag>")
    xml = xml[:inicio] + xml[fim:]
    inicio, fim = xml.index("<PIS>"), xml.index("</COFINS>") + len("</COFINS>")
    xml = xml[:inicio] + xml[fim:]
    nota = ler_nfe_bytes(xml)
    assert nota.avisos == []
    assert nota.itens[0].pis_cst == "" and nota.itens[0].pis_valor is None


def test_item_sem_imposto():
    xml = nfe_xml()
    inicio, fim = xml.index("<imposto>"), xml.index("</imposto>") + len("</imposto>")
    item = ler_nfe_bytes(xml[:inicio] + xml[fim:]).itens[0]
    assert item.icms_grupo == "" and item.valor_total == D("100.00")


def test_sem_totais_gera_aviso():
    xml = nfe_xml()
    inicio, fim = xml.index("<total>"), xml.index("</total>") + len("</total>")
    nota = ler_nfe_bytes(xml[:inicio] + xml[fim:])
    assert nota.valor_total is None
    assert any("ICMSTot" in a for a in nota.avisos)


def test_data_no_formato_antigo_demi():
    nota = ler_nfe_bytes(nfe_xml(data="<dEmi>2026-04-01</dEmi>"))
    assert nota.data_emissao == datetime(2026, 4, 1)


def test_data_em_utc_com_z():
    nota = ler_nfe_bytes(nfe_xml(data="<dhEmi>2026-04-01T11:00:00Z</dhEmi>"))
    assert nota.data_emissao == datetime(2026, 4, 1, 11, 0, tzinfo=timezone.utc)
    assert nota.data_emissao == datetime(2026, 4, 1, 8, 0, tzinfo=timezone(timedelta(hours=-3)))


def test_data_invalida_gera_aviso():
    nota = ler_nfe_bytes(nfe_xml(data="<dhEmi>01/04/2026</dhEmi>"))
    assert nota.data_emissao is None
    assert any("data de emissão inválida" in a for a in nota.avisos)


def test_decimal_invalido_gera_aviso_e_fica_vazio():
    nota = ler_nfe_bytes(nfe_xml(v_nf="1.234,50"))
    assert nota.valor_total is None
    assert any("vNF" in a and "1.234,50" in a for a in nota.avisos)


def test_item_com_indtot_zero_fica_fora_da_soma():
    itens = [item_xml(1, v_prod="100.00"), item_xml(2, v_prod="40.00", ind_tot="0")]
    nota = ler_nfe_bytes(nfe_xml(itens=itens))
    assert nota.valor_produtos == D("100.00")
    assert not nota.itens[1].compoe_total
    assert nota.avisos == []


def test_soma_dos_itens_diferente_do_total_gera_aviso():
    nota = ler_nfe_bytes(nfe_xml(v_prod="150.00"))
    assert any("soma dos itens (100.00) difere" in a for a in nota.avisos)


def test_chave_com_dv_invalido_gera_aviso():
    chave = montar_chave()
    errada = chave[:43] + str((int(chave[43]) + 1) % 10)
    nota = ler_nfe_bytes(nfe_xml(chave=errada))
    assert nota.chave == errada
    assert any("dígito verificador" in a for a in nota.avisos)


def test_chave_do_protocolo_diferente_gera_aviso():
    outra = montar_chave(numero=1)
    nota = ler_nfe_bytes(nfe_xml(proc=True, chave_protocolo=outra))
    assert any("chave do protocolo" in a for a in nota.avisos)


def test_chave_vem_do_protocolo_quando_falta_id():
    xml = nfe_xml(proc=True).replace(f' Id="NFe{montar_chave()}"', "")
    nota = ler_nfe_bytes(xml)
    assert nota.chave == montar_chave()
    assert nota.avisos == []


def test_nota_sem_itens_gera_aviso():
    nota = ler_nfe_bytes(nfe_xml(itens=[], v_prod="0.00"))
    assert nota.itens == []
    assert "nota sem itens" in nota.avisos


@pytest.mark.parametrize(
    ("c_stat", "situacao"),
    [("100", "autorizada"), ("150", "autorizada"), ("101", "cancelada"), ("110", "denegada"), ("999", "status 999")],
)
def test_situacao_pelo_cstat(c_stat, situacao):
    assert ler_nfe_bytes(nfe_xml(proc=True, c_stat=c_stat)).situacao == situacao


def test_ean_preenchido_e_mantido():
    xml = nfe_xml().replace("<cEAN>SEM GTIN</cEAN>", "<cEAN>7890000000000</cEAN>")
    assert ler_nfe_bytes(xml).itens[0].ean == "7890000000000"
