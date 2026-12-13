import pytest

from nfe_planilha import calcular_dv, chave_valida, decompor_chave

CHAVES_EXEMPLOS = [
    "35260312345678000195550010000010011102030400",
    "35260311222333000181550010000000571556677884",
    "35260312345678000195550010000010021203040506",
    "35260312345678000195550010000010031304050601",
    "35260312345678000195650020000003451405060700",
]


@pytest.mark.parametrize("chave", CHAVES_EXEMPLOS)
def test_chaves_dos_exemplos_tem_dv_correto(chave):
    assert calcular_dv(chave[:43]) == chave[43]
    assert chave_valida(chave)


def test_dv_calculado_manualmente():
    # Soma ponderada (pesos 2..9 da direita para a esquerda) de "0"*42 + "1" = 1*2 = 2;
    # 2 % 11 = 2 -> DV = 11 - 2 = 9.
    assert calcular_dv("0" * 42 + "1") == "9"


def test_resto_zero_ou_um_gera_dv_zero():
    assert calcular_dv("0" * 43) == "0"  # resto 0
    # "6" na última posição: 6*2 = 12, 12 % 11 = 1 -> DV 0
    assert calcular_dv("0" * 42 + "6") == "0"


def test_chave_com_dv_errado_e_invalida():
    chave = CHAVES_EXEMPLOS[0]
    errada = chave[:43] + str((int(chave[43]) + 1) % 10)
    assert not chave_valida(errada)


@pytest.mark.parametrize(
    "chave",
    ["", "123", "3526031234567800019555001000001001110203040", "3526031234567800019555001000001001110203040X"],
)
def test_chave_com_formato_invalido(chave):
    assert not chave_valida(chave)


def test_cnpj_alfanumerico_usa_ascii_menos_48():
    base = "352603" + "AB12CD34EF5601" + "55" + "001" + "000000001" + "1" + "12345678"
    assert chave_valida(base + calcular_dv(base))
    # "B" vale 18 (66 - 48): 18 * 2 = 36; 36 % 11 = 3 -> DV = 8.
    assert calcular_dv("0" * 42 + "B") == "8"


def test_calcular_dv_recusa_base_com_tamanho_errado():
    with pytest.raises(ValueError):
        calcular_dv("123")


def test_decompor_chave():
    partes = decompor_chave(CHAVES_EXEMPLOS[4])
    assert partes.uf == "35"
    assert partes.ano_mes == "2603"
    assert partes.documento == "12345678000195"
    assert partes.modelo == "65"
    assert partes.serie == "002"
    assert partes.numero == "000000345"
    assert partes.tipo_emissao == "1"
    assert partes.codigo_numerico == "40506070"
    assert partes.dv == "0"


def test_decompor_chave_recusa_tamanho_errado():
    with pytest.raises(ValueError):
        decompor_chave("1234")
