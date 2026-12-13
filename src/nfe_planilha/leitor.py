"""Leitura segura de um XML de NF-e/NFC-e (leiaute 4.00) para a dataclass :class:`Nota`.

Segurança
---------
O XML é lido com o ``expat`` da biblioteca padrão, configurado manualmente:

* qualquer declaração ``<!DOCTYPE ...>`` é **recusada** antes de ser processada — XML de
  NF-e nunca tem DTD, e sem DTD não existem entidades declaradas, o que elimina ataques
  como *billion laughs* (expansão exponencial) e XXE (entidades externas);
* entidades externas e declarações de entidade também disparam erro, por garantia;
* arquivos maiores que um limite (padrão: 10 MB) são recusados antes da leitura;
* o conteúdo do arquivo nunca é executado nem usado para abrir outros arquivos ou URLs.
"""

from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.parsers import expat

from .chave import chave_valida
from .modelos import Item, Nota, Participante

NS_NFE = "http://www.portalfiscal.inf.br/nfe"
LIMITE_PADRAO_BYTES = 10 * 1024 * 1024

#: Elementos raiz de XMLs de evento (cancelamento, carta de correção, manifestação...).
RAIZES_EVENTO = frozenset({"procEventoNFe", "evento", "envEvento", "retEnvEvento", "retEvento"})
#: Eventos de cancelamento: 110111 (cancelamento) e 110112 (cancelamento por substituição).
EVENTOS_CANCELAMENTO = frozenset({"110111", "110112"})
#: cStat do retorno de evento que indicam evento registrado/vinculado.
STATUS_EVENTO_REGISTRADO = frozenset({"135", "136", "155"})

_DECIMAL = re.compile(r"^-?\d+(\.\d+)?$")


# --------------------------------------------------------------------------------------
# Erros
# --------------------------------------------------------------------------------------
class ErroNFe(Exception):
    """Erro base: o arquivo não pôde ser convertido em uma :class:`Nota`."""

    motivo = "erro"

    def __init__(self, mensagem: str, *, origem: str = "") -> None:
        super().__init__(mensagem)
        self.origem = origem


class XMLInvalido(ErroNFe):
    """O arquivo não é um XML bem formado."""

    motivo = "XML inválido"


class XMLInseguro(XMLInvalido):
    """O XML contém DTD/entidades, recusados por segurança."""

    motivo = "XML inseguro (DTD/entidades)"


class ArquivoGrandeDemais(ErroNFe):
    """O arquivo ultrapassa o limite de tamanho configurado."""

    motivo = "arquivo grande demais"


class ZipInvalido(ErroNFe):
    """ZIP corrompido, protegido por senha ou com compressão não suportada."""

    motivo = "ZIP inválido"


class NaoENFe(ErroNFe):
    """XML válido, mas que não é uma NF-e/NFC-e (ex.: CT-e, NFS-e, outro documento)."""

    motivo = "não é NF-e/NFC-e"


class EventoNFe(ErroNFe):
    """XML de evento (cancelamento, carta de correção...) — não é uma nota."""

    def __init__(
        self,
        mensagem: str,
        *,
        tipo_evento: str,
        chave: str,
        status_codigo: str = "",
        origem: str = "",
    ) -> None:
        super().__init__(mensagem, origem=origem)
        self.tipo_evento = tipo_evento
        self.chave = chave
        self.status_codigo = status_codigo

    @property
    def cancelamento(self) -> bool:
        return self.tipo_evento in EVENTOS_CANCELAMENTO

    @property
    def registrado(self) -> bool:
        """``True`` se o XML traz o retorno da SEFAZ com o evento registrado."""
        return self.status_codigo in STATUS_EVENTO_REGISTRADO

    @property  # type: ignore[override]
    def motivo(self) -> str:  # noqa: D401
        return "evento de cancelamento" if self.cancelamento else "evento (não é nota)"


# --------------------------------------------------------------------------------------
# Parser seguro
# --------------------------------------------------------------------------------------
def _nome_local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_xml_seguro(dados: bytes | str) -> ET.Element:
    """Converte bytes/texto XML em ``Element`` recusando DTD e entidades.

    Elementos do namespace da NF-e (``http://www.portalfiscal.inf.br/nfe``) ou sem namespace
    ficam com o nome simples (``infNFe``); os demais mantêm a notação ``{namespace}nome``
    (ex.: a assinatura ``{http://www.w3.org/2000/09/xmldsig#}Signature``).
    """
    construtor = ET.TreeBuilder()
    parser = expat.ParserCreate(namespace_separator=" ")

    def nome(bruto: str) -> str:
        if " " in bruto:
            namespace, local = bruto.split(" ", 1)
            return local if namespace == NS_NFE else "{%s}%s" % (namespace, local)
        return bruto

    def inicio(tag: str, atributos: dict[str, str]) -> None:
        construtor.start(nome(tag), {nome(k): v for k, v in atributos.items()})

    def fim(tag: str) -> None:
        construtor.end(nome(tag))

    def recusar_doctype(*_args: object) -> None:
        raise XMLInseguro("o XML contém declaração DOCTYPE/DTD, que não existe em NF-e e foi recusada")

    def recusar_entidade(*_args: object) -> None:
        raise XMLInseguro("o XML declara ou referencia entidades, recurso recusado por segurança")

    parser.StartElementHandler = inicio
    parser.EndElementHandler = fim
    parser.CharacterDataHandler = construtor.data
    parser.StartDoctypeDeclHandler = recusar_doctype
    parser.EntityDeclHandler = recusar_entidade
    parser.UnparsedEntityDeclHandler = recusar_entidade
    parser.ExternalEntityRefHandler = recusar_entidade
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)

    try:
        parser.Parse(dados, True)
    except expat.ExpatError as erro:
        raise XMLInvalido(
            f"XML malformado: {expat.ErrorString(erro.code)} (linha {erro.lineno}, coluna {erro.offset})"
        ) from None
    except UnicodeError as erro:
        raise XMLInvalido(f"codificação de caracteres inválida: {erro}") from None
    return construtor.close()


# --------------------------------------------------------------------------------------
# Extração
# --------------------------------------------------------------------------------------
def _texto(elemento: ET.Element | None, caminho: str) -> str:
    if elemento is None:
        return ""
    achado = elemento.find(caminho)
    if achado is None or achado.text is None:
        return ""
    return achado.text.strip()


def _primeiro_filho(elemento: ET.Element | None) -> ET.Element | None:
    if elemento is None:
        return None
    for filho in elemento:
        return filho
    return None


def _data_hora(texto: str) -> datetime | None:
    if not texto:
        return None
    valor = texto.strip()
    if valor.endswith("Z"):
        valor = valor[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(valor)
    except ValueError:
        return None


class _Extrator:
    """Lê os campos de uma ``infNFe`` acumulando avisos de valores inválidos."""

    def __init__(self) -> None:
        self.avisos: list[str] = []

    def decimal(self, elemento: ET.Element | None, caminho: str) -> Decimal | None:
        texto = _texto(elemento, caminho)
        if not texto:
            return None
        if not _DECIMAL.fullmatch(texto):
            self.avisos.append(f"valor numérico inválido em {_nome_local(caminho)}: {texto!r}")
            return None
        return Decimal(texto)

    def participante(self, elemento: ET.Element | None, endereco: str) -> Participante:
        documento = _texto(elemento, "CNPJ") or _texto(elemento, "CPF") or _texto(elemento, "idEstrangeiro")
        return Participante(
            documento=documento,
            nome=_texto(elemento, "xNome"),
            uf=_texto(elemento, f"{endereco}/UF"),
            ie=_texto(elemento, "IE"),
        )

    def item(self, det: ET.Element) -> Item:
        prod = det.find("prod")
        imposto = det.find("imposto")
        n_item_txt = det.get("nItem", "")
        item = Item(
            n_item=int(n_item_txt) if n_item_txt.isdigit() else 0,
            codigo=_texto(prod, "cProd"),
            ean=_texto(prod, "cEAN"),
            descricao=_texto(prod, "xProd"),
            ncm=_texto(prod, "NCM"),
            cest=_texto(prod, "CEST"),
            cfop=_texto(prod, "CFOP"),
            unidade=_texto(prod, "uCom"),
            quantidade=self.decimal(prod, "qCom"),
            valor_unitario=self.decimal(prod, "vUnCom"),
            valor_total=self.decimal(prod, "vProd"),
            desconto=self.decimal(prod, "vDesc"),
            frete=self.decimal(prod, "vFrete"),
            compoe_total=_texto(prod, "indTot") != "0",
        )
        if item.ean.upper() == "SEM GTIN":
            item.ean = ""
        if imposto is None:
            return item

        # ICMS: o grupo varia (ICMS00, ICMS10, ..., ICMSPart, ICMSST, ICMSSN101 ... ICMSSN900).
        # Lemos genericamente o primeiro (e único) filho de <ICMS>.
        icms = _primeiro_filho(imposto.find("ICMS"))
        if icms is not None:
            item.icms_grupo = _nome_local(icms.tag)
            item.icms_origem = _texto(icms, "orig")
            item.icms_cst = _texto(icms, "CST") or _texto(icms, "CSOSN")
            item.icms_base = self.decimal(icms, "vBC")
            item.icms_aliquota = self.decimal(icms, "pICMS")
            item.icms_valor = self.decimal(icms, "vICMS")
            item.icms_st_base = self.decimal(icms, "vBCST")
            item.icms_st_valor = self.decimal(icms, "vICMSST")

        ipi = imposto.find("IPI")
        if ipi is not None:
            tributado = ipi.find("IPITrib")
            grupo = tributado if tributado is not None else ipi.find("IPINT")
            item.ipi_cst = _texto(grupo, "CST")
            if tributado is not None:
                item.ipi_base = self.decimal(tributado, "vBC")
                item.ipi_aliquota = self.decimal(tributado, "pIPI")
                item.ipi_valor = self.decimal(tributado, "vIPI")

        # PIS/COFINS: grupos Aliq, Qtde, NT ou Outr — também lidos genericamente.
        pis = _primeiro_filho(imposto.find("PIS"))
        if pis is not None:
            item.pis_cst = _texto(pis, "CST")
            item.pis_base = self.decimal(pis, "vBC")
            item.pis_aliquota = self.decimal(pis, "pPIS")
            item.pis_valor = self.decimal(pis, "vPIS")

        cofins = _primeiro_filho(imposto.find("COFINS"))
        if cofins is not None:
            item.cofins_cst = _texto(cofins, "CST")
            item.cofins_base = self.decimal(cofins, "vBC")
            item.cofins_aliquota = self.decimal(cofins, "pCOFINS")
            item.cofins_valor = self.decimal(cofins, "vCOFINS")
        return item


def _erro_evento(raiz: ET.Element, origem: str) -> EventoNFe:
    inf_evento = next(raiz.iter("infEvento"), None)
    tipo = _texto(inf_evento, "tpEvento")
    chave = _texto(inf_evento, "chNFe")
    descricao = _texto(inf_evento, "detEvento/descEvento") or "evento"
    status = ""
    for inf in raiz.iter("infEvento"):
        # O retorno da SEFAZ (retEvento/infEvento) é o que traz cStat.
        status = _texto(inf, "cStat") or status
    return EventoNFe(
        f"XML de evento {tipo or '?'} ({descricao}) da chave {chave or '?'}",
        tipo_evento=tipo,
        chave=chave,
        status_codigo=status,
        origem=origem,
    )


def ler_nfe_bytes(dados: bytes | str, origem: str = "", *, limite_bytes: int = LIMITE_PADRAO_BYTES) -> Nota:
    """Lê uma NF-e/NFC-e a partir do conteúdo XML (bytes ou texto).

    Aceita o XML da nota (raiz ``<NFe>``) ou da nota processada (raiz ``<nfeProc>`` com
    ``<protNFe>``). Levanta uma subclasse de :class:`ErroNFe` quando o conteúdo não é uma nota.
    """
    tamanho = len(dados.encode("utf-8")) if isinstance(dados, str) else len(dados)
    if limite_bytes and tamanho > limite_bytes:
        raise ArquivoGrandeDemais(
            f"{tamanho:,} bytes excede o limite de {limite_bytes:,} bytes".replace(",", "."), origem=origem
        )
    try:
        raiz = parse_xml_seguro(dados)
    except ErroNFe as erro:
        erro.origem = origem
        raise

    raiz_nome = raiz.tag
    protocolo = None
    if raiz_nome == "nfeProc":
        nfe = raiz.find("NFe")
        protocolo = raiz.find("protNFe/infProt")
    elif raiz_nome == "NFe":
        nfe = raiz
    elif raiz_nome in RAIZES_EVENTO:
        raise _erro_evento(raiz, origem)
    else:
        raise NaoENFe(f"elemento raiz <{_nome_local(raiz_nome)}> não é de NF-e/NFC-e", origem=origem)

    inf = nfe.find("infNFe") if nfe is not None else None
    if inf is None:
        raise NaoENFe("grupo <infNFe> não encontrado", origem=origem)

    extrator = _Extrator()
    ide = inf.find("ide")
    emit = inf.find("emit")
    dest = inf.find("dest")
    tot = inf.find("total/ICMSTot")

    chave = inf.get("Id", "")
    chave = chave[3:] if chave.startswith("NFe") else chave
    chave_protocolo = _texto(protocolo, "chNFe")
    if not chave:
        chave = chave_protocolo

    numero_txt = _texto(ide, "nNF")
    tipo_nf = _texto(ide, "tpNF")
    ambiente = _texto(ide, "tpAmb")
    data_txt = _texto(ide, "dhEmi") or _texto(ide, "dEmi")

    nota = Nota(
        chave=chave,
        numero=int(numero_txt) if numero_txt.isdigit() else None,
        serie=_texto(ide, "serie"),
        modelo=_texto(ide, "mod"),
        data_emissao=_data_hora(data_txt),
        tipo={"0": "entrada", "1": "saída"}.get(tipo_nf, tipo_nf),
        natureza_operacao=_texto(ide, "natOp"),
        ambiente={"1": "produção", "2": "homologação"}.get(ambiente, ambiente),
        emitente=extrator.participante(emit, "enderEmit"),
        destinatario=extrator.participante(dest, "enderDest") if dest is not None else None,
        valor_total=extrator.decimal(tot, "vNF"),
        valor_produtos=extrator.decimal(tot, "vProd"),
        desconto=extrator.decimal(tot, "vDesc"),
        frete=extrator.decimal(tot, "vFrete"),
        seguro=extrator.decimal(tot, "vSeg"),
        outras_despesas=extrator.decimal(tot, "vOutro"),
        icms_base=extrator.decimal(tot, "vBC"),
        icms_valor=extrator.decimal(tot, "vICMS"),
        icms_st_base=extrator.decimal(tot, "vBCST"),
        icms_st_valor=extrator.decimal(tot, "vST"),
        ipi_valor=extrator.decimal(tot, "vIPI"),
        pis_valor=extrator.decimal(tot, "vPIS"),
        cofins_valor=extrator.decimal(tot, "vCOFINS"),
        protocolo=_texto(protocolo, "nProt"),
        status_codigo=_texto(protocolo, "cStat"),
        status_motivo=_texto(protocolo, "xMotivo"),
        data_autorizacao=_data_hora(_texto(protocolo, "dhRecbto")),
        itens=[extrator.item(det) for det in inf.findall("det")],
        arquivo=origem,
    )

    avisos = extrator.avisos
    if not nota.chave:
        avisos.append("chave de acesso ausente")
    elif not chave_valida(nota.chave):
        avisos.append("chave de acesso com formato ou dígito verificador inválido")
    if chave_protocolo and nota.chave and chave_protocolo != nota.chave:
        avisos.append(f"chave do protocolo ({chave_protocolo}) difere da chave da nota")
    if data_txt and nota.data_emissao is None:
        avisos.append(f"data de emissão inválida: {data_txt!r}")
    if tot is None:
        avisos.append("grupo de totais <ICMSTot> não encontrado")
    elif nota.valor_produtos is not None and nota.itens:
        soma = sum(
            (i.valor_total for i in nota.itens if i.compoe_total and i.valor_total is not None),
            Decimal("0"),
        )
        if soma != nota.valor_produtos:
            avisos.append(f"soma dos itens ({soma}) difere do total de produtos ({nota.valor_produtos})")
    if not nota.itens:
        avisos.append("nota sem itens")
    nota.avisos = avisos
    return nota


def ler_nfe(caminho: str | Path, *, limite_bytes: int = LIMITE_PADRAO_BYTES) -> Nota:
    """Lê um arquivo XML de NF-e/NFC-e e devolve uma :class:`Nota`.

    Levanta :class:`ArquivoGrandeDemais`, :class:`XMLInvalido`, :class:`XMLInseguro`,
    :class:`NaoENFe` ou :class:`EventoNFe` quando o arquivo não pode ser convertido.
    """
    caminho = Path(caminho)
    tamanho = caminho.stat().st_size
    if limite_bytes and tamanho > limite_bytes:
        raise ArquivoGrandeDemais(
            f"{tamanho:,} bytes excede o limite de {limite_bytes:,} bytes".replace(",", "."),
            origem=str(caminho),
        )
    return ler_nfe_bytes(caminho.read_bytes(), origem=str(caminho), limite_bytes=limite_bytes)
