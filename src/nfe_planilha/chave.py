"""Chave de acesso da NF-e/NFC-e (44 posições).

Composição: ``cUF(2) AAMM(4) CNPJ/CPF(14) mod(2) serie(3) nNF(9) tpEmis(1) cNF(8) cDV(1)``.

O dígito verificador é calculado em módulo 11 com pesos de 2 a 9, aplicados da direita
para a esquerda sobre as 43 primeiras posições; resto 0 ou 1 gera DV ``0``.

Para o CNPJ alfanumérico (letras maiúsculas nas posições do CNPJ), cada caractere vale
``código ASCII - 48`` — para dígitos, isso é o próprio valor numérico.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_FORMATO = re.compile(r"^\d{6}[0-9A-Z]{12}\d{25}\d$")


def calcular_dv(chave43: str) -> str:
    """Calcula o dígito verificador para as 43 primeiras posições da chave."""
    if len(chave43) != 43 or not re.fullmatch(r"[0-9A-Z]{43}", chave43):
        raise ValueError("a base da chave deve ter 43 caracteres (dígitos ou letras maiúsculas)")
    total = 0
    peso = 2
    for caractere in reversed(chave43):
        total += (ord(caractere) - 48) * peso
        peso = 2 if peso == 9 else peso + 1
    resto = total % 11
    return "0" if resto < 2 else str(11 - resto)


def chave_valida(chave: str) -> bool:
    """``True`` se a chave tem 44 posições no formato esperado e o DV confere."""
    if not chave or not _FORMATO.fullmatch(chave):
        return False
    return calcular_dv(chave[:43]) == chave[43]


@dataclass(frozen=True)
class PartesChave:
    uf: str
    ano_mes: str
    documento: str
    modelo: str
    serie: str
    numero: str
    tipo_emissao: str
    codigo_numerico: str
    dv: str


def decompor_chave(chave: str) -> PartesChave:
    """Separa a chave em seus campos. Não valida o DV (use :func:`chave_valida`)."""
    if len(chave) != 44:
        raise ValueError("a chave de acesso deve ter 44 posições")
    return PartesChave(
        uf=chave[0:2],
        ano_mes=chave[2:6],
        documento=chave[6:20],
        modelo=chave[20:22],
        serie=chave[22:25],
        numero=chave[25:34],
        tipo_emissao=chave[34],
        codigo_numerico=chave[35:43],
        dv=chave[43],
    )
