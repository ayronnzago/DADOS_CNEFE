# -*- coding: utf-8 -*-
# Validação das entradas do algoritmo e estimativa de tempo (sem dependência do QGIS)

# Troca de trechos do nome do município
import re
# Remoção de acentos
import unicodedata

# Lista das UFs, para obter a sigla a partir do código
from .constantes import UFS

# Segundos de conversão por MB de zip (Brasília: 47,6 s para 18,9 MB no core final)
SEGUNDOS_POR_MB = 2.5
# Quantidade de bytes em 1 MB
BYTES_POR_MB = 1024 * 1024
# Dicionário código da UF -> sigla (ex.: "53" -> "DF")
SIGLA_POR_CODIGO = {codigo: sigla for codigo, sigla, _ in UFS}


# Confere o código IBGE do município e devolve o código limpo (7 dígitos, como texto)
def validar_municipio(codigo, cod_uf):
    # Remove espaços em volta (None vira texto vazio)
    codigo = (codigo or "").strip()
    # Município em branco: nunca cair para UF inteira
    if not codigo:
        # Explica o que falta
        raise ValueError("Informe o código IBGE de 7 dígitos do município (ou escolha 'UF inteira').")
    # Precisa ter exatamente 7 dígitos (isdecimal recusa sinais e caracteres como "²")
    if len(codigo) != 7 or not codigo.isdecimal():
        # Mostra o valor recebido
        raise ValueError(f"Código de município inválido: '{codigo}'. Use exatamente 7 dígitos.")
    # Os 2 primeiros dígitos são o código da UF do município
    uf_do_codigo = codigo[:2]
    # O município precisa ser da UF escolhida
    if uf_do_codigo != cod_uf:
        # Siglas para a mensagem ("?" se o código não for de nenhuma UF)
        sigla_codigo = SIGLA_POR_CODIGO.get(uf_do_codigo, "?")
        # Sigla da UF escolhida
        sigla_escolhida = SIGLA_POR_CODIGO.get(cod_uf, "?")
        # Explica a divergência
        raise ValueError(
            # Mensagem com as duas UFs
            f"O município {codigo} é da UF {uf_do_codigo} ({sigla_codigo}), não de {sigla_escolhida}."
        )
    # Devolve o código validado
    return codigo


# Lê a lista de códigos separados por vírgula e devolve os códigos validados, sem repetir
def ler_municipios(texto, cod_uf):
    # Lista final, na ordem digitada
    codigos = []
    # Percorre os pedaços separados por vírgula (None vira texto vazio)
    for pedaco in (texto or "").split(","):
        # Pedaço vazio (vírgula sobrando): ignora
        if not pedaco.strip():
            # Vai para o próximo pedaço
            continue
        # Valida formato e UF do código
        codigo = validar_municipio(pedaco, cod_uf)
        # Só acrescenta se ainda não estiver na lista
        if codigo not in codigos:
            # Guarda o código
            codigos.append(codigo)
    # Nenhum código informado: nunca cair para UF inteira
    if not codigos:
        # Explica o que falta
        raise ValueError("Informe ao menos um código IBGE de 7 dígitos (ou escolha 'UF inteira').")
    # Devolve os códigos validados
    return codigos


# Converte os índices marcados em códigos do dicionário (None = todos marcados = sem filtro)
def codigos_filtro(indices, dicionario):
    # Chaves na ordem do dicionário (o índice 0 é a primeira chave)
    chaves = list(dicionario)
    # Nenhum item marcado: não há o que gravar
    if not indices:
        # Pede ao menos um item
        raise ValueError("Marque ao menos um item em cada filtro.")
    # Índices fora do intervalo válido
    invalidos = [i for i in indices if not 0 <= i < len(chaves)]
    # Se houver algum inválido
    if invalidos:
        # Mostra os inválidos e o intervalo aceito
        raise ValueError(f"Índice(s) de filtro inválido(s): {invalidos}. Válidos: 0 a {len(chaves) - 1}.")
    # Todos marcados: sem filtro
    if set(indices) == set(range(len(chaves))):
        # None significa "não filtrar"
        return None
    # Códigos correspondentes, na ordem do dicionário e sem repetir
    return [chaves[i] for i in sorted(set(indices))]


# Estima os segundos de conversão a partir do tamanho do zip em bytes
def estimar_segundos(tamanho_bytes):
    # Tamanho em MB vezes a taxa medida
    return tamanho_bytes / BYTES_POR_MB * SEGUNDOS_POR_MB


# Formata uma duração: em segundos abaixo de 1 minuto (ex.: "~45 s"), senão em minutos ("~3 min")
def formatar_duracao(segundos):
    # Segundos arredondados, no mínimo 1 (nunca "~0 s")
    inteiros = max(1, round(segundos))
    # Menos de 1 minuto: mostra em segundos
    if inteiros < 60:
        # Texto em segundos
        return f"~{inteiros} s"
    # A partir de 1 minuto: mostra em minutos arredondados
    return f"~{round(segundos / 60)} min"


# Devolve as camadas de um GeoPackage que não foram geradas pelo plugin (não começam com "cnefe_")
def camadas_a_apagar(nomes):
    # Mantém a ordem recebida
    return [nome for nome in nomes if not nome.startswith("cnefe_")]


# Monta um aviso por código sem descrição, a partir de {(coluna, código): quantidade de linhas}
def avisos_sem_legenda(contagem):
    # Em ordem de coluna e de código
    return [
        # Mensagem com o código, a coluna e as linhas afetadas
        f"Código {codigo} de {coluna} sem descrição conhecida: legenda vazia em {linhas} linha(s)."
        # Percorre a contagem
        for (coluna, codigo), linhas in sorted(contagem.items())
    ]


# Normaliza o nome do município para o nome da camada (ex.: "PAU D-ARCO" -> "pau_darco")
def nome_para_camada(nome):
    # O IBGE grava o apóstrofo como hífen nos nomes dos arquivos ("D-OESTE", "D-AGUA")
    nome = re.sub(r"\b([Dd])-", r"\1", nome)
    # Remove apóstrofos retos, tipográficos e acentos usados como apóstrofo
    nome = re.sub("['’‘`´]", "", nome)
    # Separa letras de acentos e cedilha (forma NFKD)
    nome = unicodedata.normalize("NFKD", nome)
    # Remove os acentos e passa para minúsculas
    nome = "".join(c for c in nome if not unicodedata.combining(c)).lower()
    # Cada sequência de outros caracteres (espaço, hífen...) vira um único "_", sem sobrar nas pontas
    return re.sub("[^a-z0-9]+", "_", nome).strip("_")
