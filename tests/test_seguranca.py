"""Parser seguro: DTD, entidades, XXE e limite de tamanho."""

import pytest

from conftest import nfe_xml
from nfe_planilha import (
    ArquivoGrandeDemais,
    XMLInseguro,
    XMLInvalido,
    ler_nfe,
    ler_nfe_bytes,
    parse_xml_seguro,
)

BILLION_LAUGHS = """<?xml version="1.0"?>
<!DOCTYPE lolz [
  <!ENTITY lol "lol">
  <!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">
  <!ENTITY lol3 "&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;">
  <!ENTITY lol4 "&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;">
]>
<NFe xmlns="http://www.portalfiscal.inf.br/nfe">&lol4;</NFe>"""

XXE_ARQUIVO = """<?xml version="1.0"?>
<!DOCTYPE NFe [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>
<NFe xmlns="http://www.portalfiscal.inf.br/nfe"><infNFe><ide><natOp>&xxe;</natOp></ide></infNFe></NFe>"""

XXE_PARAMETRO = """<?xml version="1.0"?>
<!DOCTYPE NFe [<!ENTITY % remoto SYSTEM "http://exemplo.invalid/x.dtd"> %remoto;]>
<NFe/>"""

DTD_EXTERNA = """<?xml version="1.0"?>
<!DOCTYPE NFe SYSTEM "http://exemplo.invalid/nfe.dtd">
<NFe/>"""


@pytest.mark.parametrize("xml", [BILLION_LAUGHS, XXE_ARQUIVO, XXE_PARAMETRO, DTD_EXTERNA])
def test_dtd_e_entidades_sao_recusados(xml):
    with pytest.raises(XMLInseguro):
        parse_xml_seguro(xml)


def test_xml_inseguro_tem_motivo_proprio():
    with pytest.raises(XMLInseguro) as info:
        ler_nfe_bytes(XXE_ARQUIVO, origem="x.xml")
    assert info.value.motivo == "XML inseguro (DTD/entidades)"
    assert info.value.origem == "x.xml"
    assert isinstance(info.value, XMLInvalido)


def test_entidades_predefinidas_continuam_funcionando():
    raiz = parse_xml_seguro("<a>Loja &amp; Cia &lt;Exemplo&gt; &#233;</a>")
    assert raiz.text == "Loja & Cia <Exemplo> é"


def test_xml_truncado():
    with pytest.raises(XMLInvalido, match="linha"):
        parse_xml_seguro(nfe_xml()[:500])


def test_bytes_invalidos_para_a_codificacao():
    with pytest.raises(XMLInvalido):
        parse_xml_seguro(b'<?xml version="1.0" encoding="UTF-8"?><a>\xff\xfe</a>')


def test_arquivo_vazio():
    with pytest.raises(XMLInvalido):
        ler_nfe_bytes(b"")


def test_limite_de_tamanho_em_bytes():
    with pytest.raises(ArquivoGrandeDemais):
        ler_nfe_bytes(nfe_xml(), limite_bytes=1000)
    assert ler_nfe_bytes(nfe_xml(), limite_bytes=0).numero == 9001  # 0 = sem limite


def test_limite_de_tamanho_no_arquivo_e_verificado_antes_de_ler(escrever, monkeypatch):
    caminho = escrever("grande.xml", nfe_xml())

    def nao_deveria_ler(*_args, **_kwargs):
        raise AssertionError("o arquivo não deveria ser lido")

    monkeypatch.setattr(type(caminho), "read_bytes", nao_deveria_ler)
    with pytest.raises(ArquivoGrandeDemais) as info:
        ler_nfe(caminho, limite_bytes=1000)
    assert info.value.motivo == "arquivo grande demais"


def test_conteudo_nunca_e_executado(tmp_path, monkeypatch):
    # Instruções de processamento e texto com cara de código são tratados como dado.
    monkeypatch.chdir(tmp_path)
    xml = nfe_xml().replace(
        "<natOp>Venda de teste</natOp>", "<natOp>__import__('os').system('echo x &gt; pwned')</natOp>"
    )
    xml = xml.replace("<NFe", '<?xml-stylesheet href="file:///etc/passwd"?><NFe', 1)
    nota = ler_nfe_bytes(xml)
    assert nota.natureza_operacao.startswith("__import__")
    assert not (tmp_path / "pwned").exists()
