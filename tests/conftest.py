"""Fixtures e um montador de XML de NF-e fictícia para os testes."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from nfe_planilha.chave import calcular_dv

RAIZ = Path(__file__).resolve().parent.parent
EXEMPLOS = RAIZ / "exemplos"

CNPJ_LOJA = "12345678000195"  # fictício (gerado para testes)
CNPJ_CLIENTE = "98765432000198"  # fictício (gerado para testes)
CPF_CLIENTE = "12345678909"  # fictício (gerado para testes)

ASSINATURA_FICTICIA = """
  <Signature xmlns="http://www.w3.org/2000/09/xmldsig#">
    <SignedInfo>
      <CanonicalizationMethod Algorithm="http://www.w3.org/TR/2001/REC-xml-c14n-20010315"/>
      <SignatureMethod Algorithm="http://www.w3.org/2000/09/xmldsig#rsa-sha1"/>
      <Reference URI="#NFe{chave}">
        <Transforms>
          <Transform Algorithm="http://www.w3.org/2000/09/xmldsig#enveloped-signature"/>
          <Transform Algorithm="http://www.w3.org/TR/2001/REC-xml-c14n-20010315"/>
        </Transforms>
        <DigestMethod Algorithm="http://www.w3.org/2000/09/xmldsig#sha1"/>
        <DigestValue>AAAAAAAAAAAAAAAAAAAAAAAAAAA=</DigestValue>
      </Reference>
    </SignedInfo>
    <SignatureValue>RE9DVU1FTlRPIEZJQ1RJQ0lPIC0gU0VNIFZBTE9SIEZJU0NBTA==</SignatureValue>
    <KeyInfo><X509Data><X509Certificate>RE9DVU1FTlRPIEZJQ1RJQ0lPIC0gU0VNIFZBTE9SIEZJU0NBTA==</X509Certificate></X509Data></KeyInfo>
  </Signature>"""

DEST_CNPJ = f"""
    <dest>
      <CNPJ>{CNPJ_CLIENTE}</CNPJ>
      <xNome>Cliente Exemplo</xNome>
      <enderDest>
        <xLgr>Avenida Ficticia</xLgr><nro>200</nro><xBairro>Bairro Teste</xBairro>
        <cMun>3304557</cMun><xMun>Rio de Janeiro</xMun><UF>RJ</UF>
      </enderDest>
      <indIEDest>9</indIEDest>
    </dest>"""

ICMS00 = (
    "<ICMS00><orig>0</orig><CST>00</CST><modBC>3</modBC><vBC>{v}</vBC>"
    "<pICMS>18.0000</pICMS><vICMS>0.00</vICMS></ICMS00>"
)


def montar_chave(numero: int = 9001, codigo: str = "87654321", cnpj: str = CNPJ_LOJA, modelo: str = "55") -> str:
    base = f"352604{cnpj}{modelo}001{numero:09d}1{codigo}"
    return base + calcular_dv(base)


def item_xml(
    n: int = 1,
    *,
    v_prod: str = "100.00",
    icms: str | None = None,
    imposto_extra: str = "",
    ind_tot: str = "1",
    prod_extra: str = "",
    descricao: str = "Produto ficticio",
    codigo: str | None = None,
) -> str:
    icms = icms if icms is not None else ICMS00.format(v=v_prod)
    return f"""
    <det nItem="{n}">
      <prod>
        <cProd>{codigo or f"COD-{n:03d}"}</cProd><cEAN>SEM GTIN</cEAN><xProd>{descricao}</xProd>
        <NCM>94013000</NCM><CFOP>5102</CFOP><uCom>UN</uCom><qCom>1.0000</qCom>
        <vUnCom>{v_prod}</vUnCom><vProd>{v_prod}</vProd><cEANTrib>SEM GTIN</cEANTrib><uTrib>UN</uTrib>
        <qTrib>1.0000</qTrib><vUnTrib>{v_prod}</vUnTrib>{prod_extra}<indTot>{ind_tot}</indTot>
      </prod>
      <imposto>
        <ICMS>{icms}</ICMS>{imposto_extra}
        <PIS><PISNT><CST>07</CST></PISNT></PIS>
        <COFINS><COFINSNT><CST>07</CST></COFINSNT></COFINS>
      </imposto>
    </det>"""


def nfe_xml(
    *,
    numero: int = 9001,
    itens: list[str] | None = None,
    tp_nf: str = "1",
    dest: str | None = DEST_CNPJ,
    chave: str | None = None,
    v_prod: str | None = None,
    v_nf: str | None = None,
    totais_extra: dict[str, str] | None = None,
    proc: bool = False,
    c_stat: str = "100",
    chave_protocolo: str | None = None,
    data: str = "<dhEmi>2026-04-01T08:00:00-03:00</dhEmi>",
    modelo: str = "55",
    namespace: bool = True,
    declaracao: str = '<?xml version="1.0" encoding="UTF-8"?>',
) -> str:
    """Monta uma NF-e fictícia completa (válida no XSD oficial com os valores padrão)."""
    itens = itens if itens is not None else [item_xml(1)]
    chave = chave or montar_chave(numero, modelo=modelo)
    if v_prod is None:
        soma = Decimal("0")
        for trecho in itens:
            if "<indTot>1</indTot>" in trecho:
                soma += Decimal(trecho.split("<vProd>")[1].split("</vProd>")[0])
        v_prod = f"{soma:.2f}"
    v_nf = v_nf or v_prod
    totais = {
        "vBC": "0.00", "vICMS": "0.00", "vICMSDeson": "0.00", "vFCP": "0.00", "vBCST": "0.00",
        "vST": "0.00", "vFCPST": "0.00", "vFCPSTRet": "0.00", "vProd": v_prod, "vFrete": "0.00",
        "vSeg": "0.00", "vDesc": "0.00", "vII": "0.00", "vIPI": "0.00", "vIPIDevol": "0.00",
        "vPIS": "0.00", "vCOFINS": "0.00", "vOutro": "0.00", "vNF": v_nf,
    }
    totais.update(totais_extra or {})
    tot_xml = "".join(f"<{k}>{v}</{k}>" for k, v in totais.items())
    xmlns = ' xmlns="http://www.portalfiscal.inf.br/nfe"' if namespace else ""
    nfe = f"""<NFe{xmlns}>
  <infNFe versao="4.00" Id="NFe{chave}">
    <ide>
      <cUF>35</cUF><cNF>{chave[35:43]}</cNF><natOp>Venda de teste</natOp><mod>{modelo}</mod><serie>1</serie>
      <nNF>{numero}</nNF>{data}<tpNF>{tp_nf}</tpNF><idDest>1</idDest><cMunFG>3550308</cMunFG>
      <tpImp>1</tpImp><tpEmis>1</tpEmis><cDV>{chave[-1]}</cDV><tpAmb>2</tpAmb><finNFe>1</finNFe>
      <indFinal>1</indFinal><indPres>1</indPres><procEmi>0</procEmi><verProc>teste</verProc>
    </ide>
    <emit>
      <CNPJ>{CNPJ_LOJA}</CNPJ><xNome>Loja Exemplo LTDA</xNome>
      <enderEmit>
        <xLgr>Rua Exemplo</xLgr><nro>100</nro><xBairro>Centro</xBairro><cMun>3550308</cMun>
        <xMun>Sao Paulo</xMun><UF>SP</UF><CEP>01000000</CEP>
      </enderEmit>
      <IE>111222333444</IE><CRT>3</CRT>
    </emit>{dest or ""}{"".join(itens)}
    <total><ICMSTot>{tot_xml}</ICMSTot></total>
    <transp><modFrete>9</modFrete></transp>
    <pag><detPag><tPag>01</tPag><vPag>{v_nf}</vPag></detPag></pag>
  </infNFe>{ASSINATURA_FICTICIA.format(chave=chave)}
</NFe>"""
    if not proc:
        return f"{declaracao}\n{nfe}"
    return f"""{declaracao}
<nfeProc{xmlns} versao="4.00">
{nfe}
<protNFe versao="4.00"><infProt>
  <tpAmb>2</tpAmb><verAplic>TESTE</verAplic><chNFe>{chave_protocolo or chave}</chNFe>
  <dhRecbto>2026-04-01T08:00:05-03:00</dhRecbto><nProt>135260000099999</nProt>
  <digVal>AAAAAAAAAAAAAAAAAAAAAAAAAAA=</digVal><cStat>{c_stat}</cStat><xMotivo>Motivo de teste</xMotivo>
</infProt></protNFe>
</nfeProc>"""


def evento_cancelamento_xml(chave: str, *, c_stat: str | None = "135", tp_evento: str = "110111") -> str:
    retorno = (
        f"""<retEvento versao="1.00"><infEvento><tpAmb>2</tpAmb><verAplic>TESTE</verAplic>
        <cOrgao>35</cOrgao><cStat>{c_stat}</cStat><xMotivo>Evento registrado</xMotivo><chNFe>{chave}</chNFe>
        <tpEvento>{tp_evento}</tpEvento><nSeqEvento>1</nSeqEvento>
        <dhRegEvento>2026-04-02T10:00:00-03:00</dhRegEvento></infEvento></retEvento>"""
        if c_stat
        else ""
    )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<procEventoNFe xmlns="http://www.portalfiscal.inf.br/nfe" versao="1.00">
  <evento versao="1.00"><infEvento Id="ID{tp_evento}{chave}01">
    <cOrgao>35</cOrgao><tpAmb>2</tpAmb><CNPJ>{CNPJ_LOJA}</CNPJ><chNFe>{chave}</chNFe>
    <dhEvento>2026-04-02T10:00:00-03:00</dhEvento><tpEvento>{tp_evento}</tpEvento><nSeqEvento>1</nSeqEvento>
    <verEvento>1.00</verEvento>
    <detEvento versao="1.00"><descEvento>Cancelamento</descEvento><nProt>135260000099999</nProt>
    <xJust>Teste de cancelamento ficticio</xJust></detEvento>
  </infEvento></evento>
  {retorno}
</procEventoNFe>"""


@pytest.fixture
def exemplos() -> Path:
    return EXEMPLOS


@pytest.fixture
def escrever(tmp_path: Path):
    """Grava texto/bytes em ``tmp_path/xmls/<nome>`` e devolve o caminho."""

    def _escrever(nome: str, conteudo: str | bytes) -> Path:
        caminho = tmp_path / "xmls" / nome
        caminho.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(conteudo, str):
            caminho.write_text(conteudo, encoding="utf-8")
        else:
            caminho.write_bytes(conteudo)
        return caminho

    return _escrever
