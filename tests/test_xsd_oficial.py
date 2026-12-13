"""Validação dos exemplos contra os schemas XSD oficiais da NF-e 4.00.

Os XSDs são publicados pelo Portal Nacional da NF-e e **não** são distribuídos neste
repositório. Para rodar estes testes, baixe e extraia (veja o README):

* "Schemas XML NF-e" (pacote de liberação vigente, ex.: PL_010i) -> ``tests/schemas/nfe/``
  (precisa conter ``nfe_v4.00.xsd`` e ``leiauteNFe_v4.00.xsd``);
* "Esquemas XML NF-e/NFC-e - Evento Cancelamento" -> ``tests/schemas/evento_cancelamento/``
  (precisa conter ``procEventoCancNFe_v1.00.xsd``).

Também é possível apontar outra pasta com a variável de ambiente ``NFE_XSD_DIR``.
Sem os schemas (ou sem ``lxml``), os testes são pulados automaticamente.

Observação: o pacote de liberação atual não traz um ``procNFe_v4.00.xsd``; o elemento
``<nfeProc>`` é validado com um schema mínimo que declara ``nfeProc`` com o tipo oficial
``TNfeProc`` definido em ``leiauteNFe_v4.00.xsd``. A assinatura digital (``Signature``) dos
exemplos é estruturalmente válida, mas fictícia: o XSD não verifica criptografia.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from conftest import EXEMPLOS, item_xml, nfe_xml

etree = pytest.importorskip("lxml.etree")

PASTA_SCHEMAS = Path(os.environ.get("NFE_XSD_DIR") or Path(__file__).parent / "schemas")
PASTA_NFE = PASTA_SCHEMAS / "nfe"
PASTA_EVENTO = PASTA_SCHEMAS / "evento_cancelamento"

precisa_nfe = pytest.mark.skipif(
    not (PASTA_NFE / "nfe_v4.00.xsd").is_file(), reason=f"schemas oficiais da NF-e ausentes em {PASTA_NFE}"
)
precisa_evento = pytest.mark.skipif(
    not (PASTA_EVENTO / "procEventoCancNFe_v1.00.xsd").is_file(),
    reason=f"schemas oficiais do evento de cancelamento ausentes em {PASTA_EVENTO}",
)

NOTAS_VALIDAS = [
    "01_venda_normal.xml",
    "02_simples_nacional.xml",
    "03_varios_itens.xml",
    "04_autorizada_nfeproc.xml",
    "05_nfce_consumidor.xml",
]


def _parser():
    # Nada de rede nem entidades, também na validação.
    return etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)


@pytest.fixture(scope="module")
def schemas():
    if not (PASTA_NFE / "nfe_v4.00.xsd").is_file():
        pytest.skip("schemas oficiais ausentes")
    wrapper = f"""<?xml version="1.0" encoding="UTF-8"?>
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns="http://www.portalfiscal.inf.br/nfe"
  targetNamespace="http://www.portalfiscal.inf.br/nfe" elementFormDefault="qualified">
  <xs:include schemaLocation="{(PASTA_NFE / 'leiauteNFe_v4.00.xsd').resolve().as_uri()}"/>
  <xs:element name="nfeProc" type="TNfeProc"/>
</xs:schema>"""
    return {
        "NFe": etree.XMLSchema(etree.parse(str(PASTA_NFE / "nfe_v4.00.xsd"), _parser())),
        "nfeProc": etree.XMLSchema(etree.fromstring(wrapper.encode("utf-8"), _parser())),
    }


def _validar(schemas, documento) -> list[str]:
    nome = etree.QName(documento.getroot()).localname
    schema = schemas[nome]
    if schema.validate(documento):
        return []
    return [f"linha {e.line}: {e.message}" for e in schema.error_log]


@precisa_nfe
@pytest.mark.parametrize("nome", NOTAS_VALIDAS)
def test_exemplo_valido_no_xsd_oficial(schemas, nome):
    documento = etree.parse(str(EXEMPLOS / nome), _parser())
    assert _validar(schemas, documento) == []


@precisa_nfe
@pytest.mark.parametrize("proc", [False, True], ids=["NFe", "nfeProc"])
def test_xml_montado_pelos_testes_tambem_e_valido(schemas, proc):
    """Garante que os XMLs em memória usados nos outros testes seguem o leiaute oficial."""
    xml = nfe_xml(proc=proc, itens=[item_xml(1), item_xml(2, v_prod="40.00")])
    documento = etree.ElementTree(etree.fromstring(xml.encode("utf-8"), _parser()))
    assert _validar(schemas, documento) == []


@precisa_nfe
def test_xsd_rejeita_nota_sem_campo_obrigatorio(schemas):
    """Controle negativo: a validação realmente detecta um XML fora do leiaute."""
    texto = (EXEMPLOS / "01_venda_normal.xml").read_text(encoding="utf-8")
    sem_vnf = texto.replace("<vNF>945.00</vNF>", "")
    documento = etree.ElementTree(etree.fromstring(sem_vnf.encode("utf-8"), _parser()))
    erros = _validar(schemas, documento)
    assert erros and any("vNF" in e or "vTotTrib" in e or "ICMSTot" in e for e in erros)


@precisa_nfe
def test_xsd_rejeita_chave_com_formato_errado(schemas):
    texto = (EXEMPLOS / "01_venda_normal.xml").read_text(encoding="utf-8")
    errado = texto.replace('Id="NFe3526', 'Id="NFeXX26')
    documento = etree.ElementTree(etree.fromstring(errado.encode("utf-8"), _parser()))
    assert _validar(schemas, documento)


@precisa_evento
def test_evento_de_cancelamento_valido_no_xsd_oficial():
    schema = etree.XMLSchema(etree.parse(str(PASTA_EVENTO / "procEventoCancNFe_v1.00.xsd"), _parser()))
    documento = etree.parse(str(EXEMPLOS / "06_evento_cancelamento.xml"), _parser())
    assert schema.validate(documento), [e.message for e in schema.error_log]
