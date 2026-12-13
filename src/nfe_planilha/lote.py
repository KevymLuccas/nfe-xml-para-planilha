"""Processamento em lote: pastas (recursivo), arquivos ZIP e XMLs avulsos."""

from __future__ import annotations

import os
import zipfile
import zlib
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from .leitor import (
    LIMITE_PADRAO_BYTES,
    ArquivoGrandeDemais,
    ErroNFe,
    EventoNFe,
    ZipInvalido,
    ler_nfe_bytes,
)
from .modelos import Nota

#: Máximo de entradas analisadas por ZIP (proteção contra arquivos maliciosos).
MAX_MEMBROS_ZIP = 100_000

MOTIVO_DUPLICADA = "nota duplicada"
MOTIVO_ERRO_INESPERADO = "erro inesperado"


@dataclass
class Ignorado:
    """Arquivo que não virou linha na planilha, com o motivo."""

    arquivo: str
    motivo: str
    detalhe: str = ""


@dataclass
class ResultadoLote:
    notas: list[Nota] = field(default_factory=list)
    ignorados: list[Ignorado] = field(default_factory=list)
    arquivos_lidos: int = 0

    @property
    def itens(self) -> int:
        return sum(len(n.itens) for n in self.notas)

    @property
    def notas_validas(self) -> list[Nota]:
        """Notas que não estão canceladas."""
        return [n for n in self.notas if n.situacao != "cancelada"]

    @property
    def canceladas(self) -> list[Nota]:
        return [n for n in self.notas if n.situacao == "cancelada"]

    @property
    def valor_total(self) -> Decimal:
        """Soma do ``vNF`` das notas exportadas, **sem** as canceladas."""
        return sum((n.valor_total or Decimal("0") for n in self.notas_validas), Decimal("0"))

    @property
    def valor_canceladas(self) -> Decimal:
        return sum((n.valor_total or Decimal("0") for n in self.canceladas), Decimal("0"))

    def por_motivo(self) -> dict[str, int]:
        """Quantidade de arquivos ignorados por motivo, do mais comum para o menos comum."""
        return dict(Counter(i.motivo for i in self.ignorados).most_common())

    def por_modelo(self) -> dict[str, int]:
        return dict(Counter(n.descricao_modelo or "?" for n in self.notas).most_common())


def _ler_limitado(arquivo, limite: int) -> bytes:  # noqa: ANN001 - arquivo binário genérico
    dados = arquivo.read(limite + 1) if limite else arquivo.read()
    if limite and len(dados) > limite:
        raise ArquivoGrandeDemais(f"conteúdo excede o limite de {limite:,} bytes".replace(",", "."))
    return dados


def _iterar_zip(caminho: Path, limite: int) -> Iterator[tuple[str, bytes | ErroNFe]]:
    try:
        arquivo_zip = zipfile.ZipFile(caminho)
    except (zipfile.BadZipFile, OSError) as erro:
        yield str(caminho), ZipInvalido(f"não foi possível abrir o ZIP: {erro}")
        return
    with arquivo_zip:
        membros = [m for m in arquivo_zip.infolist() if not m.is_dir()]
        if len(membros) > MAX_MEMBROS_ZIP:
            yield str(caminho), ZipInvalido(f"ZIP com mais de {MAX_MEMBROS_ZIP} arquivos")
            return
        for membro in sorted(membros, key=lambda m: m.filename):
            nome = membro.filename
            if not nome.lower().endswith(".xml") or nome.startswith("__MACOSX/"):
                continue
            origem = f"{caminho}:{nome}"
            if membro.flag_bits & 0x1:
                yield origem, ZipInvalido("arquivo protegido por senha")
                continue
            if limite and membro.file_size > limite:
                yield origem, ArquivoGrandeDemais(
                    f"{membro.file_size:,} bytes excede o limite de {limite:,} bytes".replace(",", ".")
                )
                continue
            try:
                # Lido só em memória: nada é extraído para o disco (sem risco de "zip slip").
                with arquivo_zip.open(membro) as fluxo:
                    yield origem, _ler_limitado(fluxo, limite)
            except ArquivoGrandeDemais as erro:
                yield origem, erro
            except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError, OSError, zlib.error) as erro:
                yield origem, ZipInvalido(f"não foi possível ler do ZIP: {erro}")


def _arquivos_da_pasta(pasta: Path) -> list[Path]:
    encontrados: list[Path] = []
    for raiz, pastas, arquivos in os.walk(pasta, followlinks=False):
        pastas.sort()
        for nome in arquivos:
            if nome.lower().endswith((".xml", ".zip")):
                encontrados.append(Path(raiz) / nome)
    return sorted(encontrados)


def iterar_xmls(
    entradas: str | Path | Iterable[str | Path], *, limite_bytes: int = LIMITE_PADRAO_BYTES
) -> Iterator[tuple[str, bytes | ErroNFe]]:
    """Percorre as entradas e devolve ``(origem, conteúdo)`` para cada XML encontrado.

    Cada entrada pode ser uma pasta (lida recursivamente, procurando ``.xml`` e ``.zip``),
    um ``.zip`` ou um arquivo XML. Quando um arquivo não pode ser lido, o segundo elemento é
    o :class:`ErroNFe` correspondente em vez dos bytes.

    Levanta ``FileNotFoundError`` se uma entrada não existir.
    """
    if isinstance(entradas, (str, Path)):
        entradas = [entradas]
    for entrada in entradas:
        caminho = Path(entrada)
        if not caminho.exists():
            raise FileNotFoundError(f"entrada não encontrada: {caminho}")
        arquivos = _arquivos_da_pasta(caminho) if caminho.is_dir() else [caminho]
        for arquivo in arquivos:
            if arquivo.suffix.lower() == ".zip":
                yield from _iterar_zip(arquivo, limite_bytes)
                continue
            try:
                tamanho = arquivo.stat().st_size
                if limite_bytes and tamanho > limite_bytes:
                    raise ArquivoGrandeDemais(
                        f"{tamanho:,} bytes excede o limite de {limite_bytes:,} bytes".replace(",", ".")
                    )
                with arquivo.open("rb") as fluxo:
                    yield str(arquivo), _ler_limitado(fluxo, limite_bytes)
            except ArquivoGrandeDemais as erro:
                yield str(arquivo), erro
            except OSError as erro:
                yield str(arquivo), ErroNFe(f"não foi possível ler o arquivo: {erro}")


def _chave_ordenacao(nota: Nota) -> tuple:
    data = nota.data_emissao.replace(tzinfo=None) if nota.data_emissao else None
    return (data is None, data or 0, nota.modelo, nota.serie, nota.numero or 0, nota.chave)


def processar(
    entradas: str | Path | Iterable[str | Path], *, limite_bytes: int = LIMITE_PADRAO_BYTES
) -> ResultadoLote:
    """Lê todas as notas das entradas, descartando duplicadas e registrando o que foi ignorado.

    * Notas com a mesma chave de acesso são exportadas uma única vez. Se uma das cópias tiver
      protocolo de autorização (``nfeProc``) e a outra não, fica a que tem protocolo.
    * XMLs de evento de cancelamento registrado marcam a nota correspondente como cancelada.
    * As notas são ordenadas por data de emissão, modelo, série e número.
    """
    resultado = ResultadoLote()
    indice: dict[str, int] = {}
    canceladas: set[str] = set()

    for origem, conteudo in iterar_xmls(entradas, limite_bytes=limite_bytes):
        resultado.arquivos_lidos += 1
        if isinstance(conteudo, ErroNFe):
            resultado.ignorados.append(Ignorado(origem, conteudo.motivo, str(conteudo)))
            continue
        try:
            nota = ler_nfe_bytes(conteudo, origem=origem, limite_bytes=limite_bytes)
        except EventoNFe as evento:
            resultado.ignorados.append(Ignorado(origem, evento.motivo, str(evento)))
            if evento.cancelamento and evento.registrado and evento.chave:
                canceladas.add(evento.chave)
            continue
        except ErroNFe as erro:
            resultado.ignorados.append(Ignorado(origem, erro.motivo, str(erro)))
            continue
        except Exception as erro:  # noqa: BLE001 - um arquivo estranho não pode derrubar o lote
            resultado.ignorados.append(Ignorado(origem, MOTIVO_ERRO_INESPERADO, f"{type(erro).__name__}: {erro}"))
            continue

        if nota.chave and nota.chave in indice:
            posicao = indice[nota.chave]
            anterior = resultado.notas[posicao]
            if nota.tem_protocolo and not anterior.tem_protocolo:
                resultado.notas[posicao] = nota
                resultado.ignorados.append(
                    Ignorado(anterior.arquivo, MOTIVO_DUPLICADA, f"mesma chave de {origem} (mantida a versão com protocolo)")
                )
            else:
                resultado.ignorados.append(Ignorado(origem, MOTIVO_DUPLICADA, f"mesma chave de {anterior.arquivo}"))
            continue
        if nota.chave:
            indice[nota.chave] = len(resultado.notas)
        resultado.notas.append(nota)

    for nota in resultado.notas:
        if nota.chave in canceladas:
            nota.cancelada = True
    resultado.notas.sort(key=_chave_ordenacao)
    return resultado
