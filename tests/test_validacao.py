# -*- coding: utf-8 -*-
# Testes das funções puras de core/validacao.py (rodar da raiz: .venv\Scripts\python -m pytest)

# Framework de testes (ferramenta de desenvolvimento, não dependência do plugin)
import pytest

# Funções testadas
from dados_cnefe.core.validacao import (
    # Validação dos códigos de município
    validar_municipio, ler_municipios,
    # Filtros, estimativa e formatação do tempo
    codigos_filtro, estimar_segundos, formatar_duracao,
    # Camadas de um GeoPackage que seriam apagadas
    camadas_a_apagar,
    # Avisos de códigos sem descrição
    avisos_sem_legenda,
    # Nome do município no nome da camada
    nome_para_camada,
)
# Dicionários reais dos filtros e das legendas
from dados_cnefe.core.constantes import ESPECIES, LEGENDAS, NIVEIS_GEOCODIFICACAO


# Código válido da UF certa é aceito e devolvido igual
def test_municipio_valido_e_aceito():
    # Brasília pertence à UF 53
    assert validar_municipio("5300108", "53") == "5300108"


# Espaços em volta são removidos
def test_municipio_com_espacos_e_limpo():
    # Espaços antes e depois do código
    assert validar_municipio("  5300108 ", "53") == "5300108"


# Valores fora do formato de 7 dígitos são recusados
@pytest.mark.parametrize("codigo", ["", "   ", None, "530010", "53001080", "53001O8", "5300-08"])
def test_municipio_fora_do_formato_e_recusado(codigo):
    # Cada valor inválido deve gerar ValueError
    with pytest.raises(ValueError):
        # Chama a validação com a UF certa
        validar_municipio(codigo, "53")


# Código de outra UF é recusado com mensagem citando as duas UFs
def test_municipio_de_outra_uf_e_recusado():
    # Brasília (DF, 53) informada com GO (52)
    with pytest.raises(ValueError) as erro:
        # Chama a validação com a UF errada
        validar_municipio("5300108", "52")
    # A mensagem cita a UF do código e a UF escolhida
    assert "DF" in str(erro.value) and "GO" in str(erro.value)


# Um código só vira lista com um item
def test_lista_com_um_municipio():
    # Brasília na UF 53
    assert ler_municipios("5300108", "53") == ["5300108"]


# Vários códigos separados por vírgula, com espaços variados
@pytest.mark.parametrize("texto", ["5200100, 5200050", " 5200100 ,5200050 "])
def test_lista_com_varios_municipios(texto):
    # Dois municípios de GO, na ordem digitada
    assert ler_municipios(texto, "52") == ["5200100", "5200050"]


# Duplicados são removidos mantendo a ordem digitada
def test_lista_remove_duplicados_na_ordem():
    # O 3º código repete o 1º
    assert ler_municipios("5200100, 5200050, 5200100", "52") == ["5200100", "5200050"]


# Vírgulas sobrando geram pedaços vazios, que são ignorados
@pytest.mark.parametrize("texto", ["5200100,", ",5200100", "5200100,,"])
def test_lista_ignora_pedacos_vazios(texto):
    # Só o código preenchido conta
    assert ler_municipios(texto, "52") == ["5200100"]


# Lista sem nenhum código é recusada (nunca cair para UF inteira)
@pytest.mark.parametrize("texto", ["", "   ", None, ", ,", ","])
def test_lista_vazia_e_recusada(texto):
    # Cada caso deve gerar ValueError
    with pytest.raises(ValueError):
        # Chama a leitura
        ler_municipios(texto, "52")


# Código de outra UF no meio da lista é recusado, citando as duas UFs
def test_lista_com_municipio_de_outra_uf_e_recusada():
    # Brasília (DF) numa lista de GO
    with pytest.raises(ValueError) as erro:
        # Chama a leitura com UF = GO
        ler_municipios("5200100, 5300108", "52")
    # A mensagem cita as duas UFs
    assert "DF" in str(erro.value) and "GO" in str(erro.value)


# Formato inválido ou separador diferente de vírgula é recusado
@pytest.mark.parametrize("texto", ["5200100, 520005", "5200100 5200050", "5200100;5200050"])
def test_lista_com_formato_invalido_e_recusada(texto):
    # Cada caso deve gerar ValueError
    with pytest.raises(ValueError):
        # Chama a leitura
        ler_municipios(texto, "52")


# Todos os índices marcados significa "sem filtro"
def test_filtro_com_todos_marcados_vira_none():
    # Índices 0..7 das espécies
    assert codigos_filtro(list(range(len(ESPECIES))), ESPECIES) is None


# Subconjunto devolve os códigos correspondentes
def test_filtro_subconjunto_devolve_codigos():
    # Índices 0 e 3 dos níveis
    assert codigos_filtro([0, 3], NIVEIS_GEOCODIFICACAO) == ["1", "4"]


# O mapeamento usa a ordem das chaves do dicionário, não índice + 1
def test_filtro_usa_ordem_das_chaves():
    # Dicionário cujas chaves não seguem "1", "2", ...
    dicionario = {"7": "a", "2": "b", "9": "c"}
    # Índices 0 e 2 devem virar as chaves "7" e "9"
    assert codigos_filtro([0, 2], dicionario) == ["7", "9"]


# Lista vazia é recusada (processing.run pode passar [])
def test_filtro_vazio_e_recusado():
    # Nenhum índice marcado
    with pytest.raises(ValueError):
        # Chama com lista vazia
        codigos_filtro([], ESPECIES)


# Índice fora do intervalo é recusado
@pytest.mark.parametrize("indice", [-1, 8])
def test_filtro_indice_invalido_e_recusado(indice):
    # ESPECIES tem índices válidos de 0 a 7
    with pytest.raises(ValueError):
        # Chama com o índice inválido
        codigos_filtro([indice], ESPECIES)


# Estimativa de Brasília: 18,9 MB a 2,5 s/MB ≈ 47 s
def test_estimativa_brasilia():
    # Tamanho do zip de Brasília em bytes
    assert estimar_segundos(18.9 * 1024 * 1024) == pytest.approx(47.25)


# Estimativa de 1 GB ≈ 43 min
def test_estimativa_um_gb():
    # 1 GB em bytes
    assert estimar_segundos(1024 ** 3) / 60 == pytest.approx(42.7, abs=0.1)


# Menos de 1 minuto aparece em segundos; a partir disso, em minutos
@pytest.mark.parametrize("segundos, texto", [
    # 0,5 MB a 2,5 s/MB: o caso relatado (antes saía "~1 min")
    (1.25, "~1 s"),
    # Arredonda para o segundo mais próximo
    (45.4, "~45 s"),
    # Brasília
    (47.25, "~47 s"),
    # Abaixo de meio segundo não mostra "~0 s"
    (0.2, "~1 s"),
    # 59,6 s arredonda para 60 s, que já é 1 minuto
    (59.6, "~1 min"),
    # Exatamente 1 minuto
    (60, "~1 min"),
    # Minutos arredondados
    (150.1, "~3 min"),
    # 1 GB
    (2560, "~43 min"),
])
def test_formatar_duracao(segundos, texto):
    # Compara o texto formatado
    assert formatar_duracao(segundos) == texto


# Só as camadas que não são do CNEFE (prefixo "cnefe_" exato) são listadas, na ordem recebida
@pytest.mark.parametrize("nomes, esperado", [
    # GeoPackage sem camadas
    ([], []),
    # Só camada gerada pelo plugin
    (["cnefe_5300108"], []),
    # Mistura: lista só as de fora, na ordem
    (["cnefe_GO_3mun", "rios", "lotes"], ["rios", "lotes"]),
    # Maiúsculas não contam como prefixo do plugin
    (["CNEFE_x"], ["CNEFE_x"]),
    # Sem o "_" também não conta
    (["cnefe"], ["cnefe"]),
])
def test_camadas_a_apagar(nomes, esperado):
    # Compara a lista devolvida
    assert camadas_a_apagar(nomes) == esperado


# Tabela única das legendas: colunas, códigos (iguais aos do IBGE) e textos
def test_legendas():
    # Compara a tabela inteira
    assert LEGENDAS == {
        # Espécie de endereço
        "COD_ESPECIE": ("DSC_ESPECIE", {
            "1": "Domicílio particular", "2": "Domicílio coletivo",
            "3": "Estabelecimento agropecuário", "4": "Estabelecimento de ensino",
            "5": "Estabelecimento de saúde", "6": "Estabelecimento de outras finalidades",
            "7": "Edificação em construção ou reforma", "8": "Estabelecimento religioso"}),
        # Tipo da edificação dos domicílios
        "COD_TIPO_ESPECI": ("DSC_TIPO_ESPECI", {
            "101": "Casa", "102": "Casa de vila ou em condomínio",
            "103": "Apartamento", "104": "Outros"}),
    }


# Uma mensagem por código desconhecido, em ordem de coluna e código
def test_avisos_sem_legenda():
    # Nada desconhecido: nenhum aviso
    assert avisos_sem_legenda({}) == []
    # Dois códigos desconhecidos
    assert avisos_sem_legenda({("COD_TIPO_ESPECI", "105"): 12, ("COD_ESPECIE", "9"): 1}) == [
        "Código 9 de COD_ESPECIE sem descrição conhecida: legenda vazia em 1 linha(s).",
        "Código 105 de COD_TIPO_ESPECI sem descrição conhecida: legenda vazia em 12 linha(s).",
    ]


# Nome do município normalizado para o nome da camada
@pytest.mark.parametrize("nome, esperado", [
    # Simples
    ("BRASILIA", "brasilia"),
    # Espaços
    ("Abadia de Goiás", "abadia_de_goias"),
    # Acentos
    ("ABADIÂNIA", "abadiania"),
    # Cedilha e til
    ("Conceição do Araguaia", "conceicao_do_araguaia"),
    # Hífen comum
    ("GUAJARA-MIRIM", "guajara_mirim"),
    # Apóstrofo reto
    ("Pau d'Arco", "pau_darco"),
    # Apóstrofo tipográfico
    ("Pau d’Arco", "pau_darco"),
    # Como o IBGE grava o apóstrofo nos nomes dos arquivos
    ("PAU D-ARCO", "pau_darco"),
    # Apóstrofo depois de hífen
    ("OLHO-D-AGUA DO BORGES", "olho_dagua_do_borges"),
    # "d" no fim de uma palavra não é apóstrofo
    ("DAVID-CANABARRO", "david_canabarro"),
    # Vários hífens
    ("NAO-ME-TOQUE", "nao_me_toque"),
    # Separadores repetidos e nas pontas
    ("  São  João - (Novo). ", "sao_joao_novo"),
    # Números
    ("Vila 2", "vila_2"),
])
def test_nome_para_camada(nome, esperado):
    # Compara o nome normalizado
    assert nome_para_camada(nome) == esperado
