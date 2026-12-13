"""Estruturas de dados (dataclasses) que representam uma NF-e/NFC-e lida do XML."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

#: cStat do protocolo que indicam nota autorizada.
STATUS_AUTORIZADA = frozenset({"100", "150"})
#: cStat que indicam nota cancelada (quando o protocolo já foi atualizado).
STATUS_CANCELADA = frozenset({"101", "151", "155"})
#: cStat que indicam uso denegado.
STATUS_DENEGADA = frozenset({"110", "205", "301", "302", "303"})

MODELOS = {"55": "NF-e", "65": "NFC-e"}


@dataclass
class Participante:
    """Emitente ou destinatário da nota."""

    documento: str = ""
    """CNPJ, CPF ou identificação de estrangeiro (somente o conteúdo da tag)."""
    nome: str = ""
    uf: str = ""
    ie: str = ""

    @property
    def tipo_documento(self) -> str:
        """``"CNPJ"``, ``"CPF"``, ``"estrangeiro"`` ou ``""`` se não houver documento."""
        if not self.documento:
            return ""
        if len(self.documento) == 14:
            return "CNPJ"
        if len(self.documento) == 11 and self.documento.isdigit():
            return "CPF"
        return "estrangeiro"


@dataclass
class Item:
    """Uma linha de produto (grupo ``det``) da nota."""

    n_item: int
    codigo: str = ""
    ean: str = ""
    descricao: str = ""
    ncm: str = ""
    cest: str = ""
    cfop: str = ""
    unidade: str = ""
    quantidade: Decimal | None = None
    valor_unitario: Decimal | None = None
    valor_total: Decimal | None = None
    desconto: Decimal | None = None
    frete: Decimal | None = None
    compoe_total: bool = True
    """``False`` quando ``indTot = 0`` (o valor do item não entra no total da nota)."""

    icms_grupo: str = ""
    """Nome do grupo de ICMS encontrado no XML (ex.: ``ICMS00``, ``ICMSSN102``)."""
    icms_origem: str = ""
    icms_cst: str = ""
    """CST (regime normal) ou CSOSN (Simples Nacional)."""
    icms_base: Decimal | None = None
    icms_aliquota: Decimal | None = None
    icms_valor: Decimal | None = None
    icms_st_base: Decimal | None = None
    icms_st_valor: Decimal | None = None

    ipi_cst: str = ""
    ipi_base: Decimal | None = None
    ipi_aliquota: Decimal | None = None
    ipi_valor: Decimal | None = None

    pis_cst: str = ""
    pis_base: Decimal | None = None
    pis_aliquota: Decimal | None = None
    pis_valor: Decimal | None = None

    cofins_cst: str = ""
    cofins_base: Decimal | None = None
    cofins_aliquota: Decimal | None = None
    cofins_valor: Decimal | None = None

    @property
    def simples_nacional(self) -> bool:
        """``True`` se o ICMS do item veio em um grupo ``ICMSSN*`` (CSOSN)."""
        return self.icms_grupo.startswith("ICMSSN")


@dataclass
class Nota:
    """Uma NF-e (modelo 55) ou NFC-e (modelo 65)."""

    chave: str = ""
    numero: int | None = None
    serie: str = ""
    modelo: str = ""
    data_emissao: datetime | None = None
    tipo: str = ""
    """``"entrada"`` ou ``"saída"`` (campo ``tpNF``, do ponto de vista do emitente)."""
    natureza_operacao: str = ""
    ambiente: str = ""
    """``"produção"`` ou ``"homologação"``."""
    emitente: Participante = field(default_factory=Participante)
    destinatario: Participante | None = None

    valor_total: Decimal | None = None
    valor_produtos: Decimal | None = None
    desconto: Decimal | None = None
    frete: Decimal | None = None
    seguro: Decimal | None = None
    outras_despesas: Decimal | None = None
    icms_base: Decimal | None = None
    icms_valor: Decimal | None = None
    icms_st_base: Decimal | None = None
    icms_st_valor: Decimal | None = None
    ipi_valor: Decimal | None = None
    pis_valor: Decimal | None = None
    cofins_valor: Decimal | None = None

    protocolo: str = ""
    status_codigo: str = ""
    status_motivo: str = ""
    data_autorizacao: datetime | None = None

    itens: list[Item] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    """Inconsistências encontradas na leitura (a nota é exportada mesmo assim)."""
    arquivo: str = ""
    """Arquivo de origem (para ZIP: ``lote.zip:pasta/nota.xml``)."""
    cancelada: bool = False
    """Marcado quando um evento de cancelamento homologado da mesma chave é encontrado no lote."""

    @property
    def descricao_modelo(self) -> str:
        return MODELOS.get(self.modelo, self.modelo)

    @property
    def tem_protocolo(self) -> bool:
        return bool(self.status_codigo)

    @property
    def situacao(self) -> str:
        """Situação resumida: autorizada, cancelada, denegada, sem protocolo ou ``status NNN``."""
        if self.cancelada or self.status_codigo in STATUS_CANCELADA:
            return "cancelada"
        if not self.status_codigo:
            return "sem protocolo"
        if self.status_codigo in STATUS_AUTORIZADA:
            return "autorizada"
        if self.status_codigo in STATUS_DENEGADA:
            return "denegada"
        return f"status {self.status_codigo}"
