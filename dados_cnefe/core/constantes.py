# -*- coding: utf-8 -*-
# Constantes da fonte de dados do CNEFE 2022 (IBGE), conforme a seção "Fonte de dados" do CLAUDE.md

# Endereço base da pasta CSV dos microdados do CNEFE 2022 no FTP do IBGE (termina com "/")
URL_BASE = "https://ftp.ibge.gov.br/Cadastro_Nacional_de_Enderecos_para_Fins_Estatisticos/Censo_Demografico_2022/Arquivos_CNEFE/CSV/"

# Lista das 27 UFs no formato (código IBGE como texto, sigla, nome por extenso)
UFS = [
    # Rondônia
    ("11", "RO", "Rondônia"),
    # Acre
    ("12", "AC", "Acre"),
    # Amazonas
    ("13", "AM", "Amazonas"),
    # Roraima
    ("14", "RR", "Roraima"),
    # Pará
    ("15", "PA", "Pará"),
    # Amapá
    ("16", "AP", "Amapá"),
    # Tocantins
    ("17", "TO", "Tocantins"),
    # Maranhão
    ("21", "MA", "Maranhão"),
    # Piauí
    ("22", "PI", "Piauí"),
    # Ceará
    ("23", "CE", "Ceará"),
    # Rio Grande do Norte
    ("24", "RN", "Rio Grande do Norte"),
    # Paraíba
    ("25", "PB", "Paraíba"),
    # Pernambuco
    ("26", "PE", "Pernambuco"),
    # Alagoas
    ("27", "AL", "Alagoas"),
    # Sergipe
    ("28", "SE", "Sergipe"),
    # Bahia
    ("29", "BA", "Bahia"),
    # Minas Gerais
    ("31", "MG", "Minas Gerais"),
    # Espírito Santo
    ("32", "ES", "Espírito Santo"),
    # Rio de Janeiro
    ("33", "RJ", "Rio de Janeiro"),
    # São Paulo
    ("35", "SP", "São Paulo"),
    # Paraná
    ("41", "PR", "Paraná"),
    # Santa Catarina
    ("42", "SC", "Santa Catarina"),
    # Rio Grande do Sul
    ("43", "RS", "Rio Grande do Sul"),
    # Mato Grosso do Sul
    ("50", "MS", "Mato Grosso do Sul"),
    # Mato Grosso
    ("51", "MT", "Mato Grosso"),
    # Goiás
    ("52", "GO", "Goiás"),
    # Distrito Federal
    ("53", "DF", "Distrito Federal"),
]

# Códigos do campo NV_GEO_COORD (nível de geocodificação), chave como texto
NIVEIS_GEOCODIFICACAO = {
    # Coordenada original coletada no Censo 2022
    "1": "Endereço – coordenada original do Censo 2022",
    # Coordenada ajustada para apartamentos no mesmo número
    "2": "Endereço – coordenada modificada (apartamentos no mesmo número)",
    # Coordenada estimada
    "3": "Endereço – coordenada estimada",
    # Ponto na face de quadra
    "4": "Face de quadra",
    # Ponto na localidade
    "5": "Localidade",
    # Ponto no setor censitário
    "6": "Setor censitário",
}

# Códigos do campo COD_ESPECIE (espécie de endereço), chave como texto
ESPECIES = {
    # Domicílio particular
    "1": "Domicílio particular",
    # Domicílio coletivo
    "2": "Domicílio coletivo",
    # Estabelecimento agropecuário
    "3": "Estabelecimento agropecuário",
    # Estabelecimento de ensino
    "4": "Estabelecimento de ensino",
    # Estabelecimento de saúde
    "5": "Estabelecimento de saúde",
    # Estabelecimento de outras finalidades
    "6": "Estabelecimento de outras finalidades",
    # Edificação em construção ou reforma
    "7": "Edificação em construção ou reforma",
    # Estabelecimento religioso
    "8": "Estabelecimento religioso",
}

# Códigos do campo COD_TIPO_ESPECI (tipo da edificação dos domicílios), chave como texto
TIPOS_ESPECIE = {
    # Casa
    "101": "Casa",
    # Casa de vila ou em condomínio
    "102": "Casa de vila ou em condomínio",
    # Apartamento
    "103": "Apartamento",
    # Outros
    "104": "Outros",
}

# Colunas de legenda da saída: coluna do código -> (coluna da legenda, descrições por código)
LEGENDAS = {
    # Espécie de endereço (as mesmas descrições do filtro)
    "COD_ESPECIE": ("DSC_ESPECIE", ESPECIES),
    # Tipo da edificação (nome como vem no CSV; o dicionário do IBGE escreve COD_TIPO_ESPECIE)
    "COD_TIPO_ESPECI": ("DSC_TIPO_ESPECI", TIPOS_ESPECIE),
}


# Monta a URL do zip da UF inteira (ex.: .../UF/53_DF.zip)
def url_zip_uf(cod_uf, sigla):
    # Junta a base com a pasta UF e o nome "{código}_{sigla}.zip"
    return URL_BASE + f"UF/{cod_uf}_{sigla}.zip"


# Monta a URL da pasta com os zips dos municípios da UF (ex.: .../Municipio/53_DF/)
def url_pasta_municipios(cod_uf, sigla):
    # Junta a base com a pasta Municipio e a subpasta "{código}_{sigla}/" (com barra final)
    return URL_BASE + f"Municipio/{cod_uf}_{sigla}/"
