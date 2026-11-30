# -*- coding: utf-8 -*-
# Listagem dos municípios de uma UF a partir do HTML da pasta do FTP do IBGE

# Analisador de HTML da biblioteca padrão (sem regex, sem bibliotecas externas)
from html.parser import HTMLParser
# Função para decodificar os caracteres percentuais (%C3%82 etc.) do href
from urllib.parse import unquote
# Usado para remover acentos na chave de ordenação
import unicodedata

# Classe de URL do Qt, importada via qgis.PyQt (compatível com Qt5 e Qt6)
from qgis.PyQt.QtCore import QUrl
# Classe de requisição de rede do Qt, importada via qgis.PyQt
from qgis.PyQt.QtNetwork import QNetworkRequest
# Requisição bloqueante do QGIS (usa o QgsNetworkAccessManager e respeita o proxy)
from qgis.core import QgsBlockingNetworkRequest

# Função que monta a URL da pasta de municípios da UF
from .constantes import url_pasta_municipios


# Analisador que coleta os href terminados em .zip das tags <a>
class _ExtratorZips(HTMLParser):
    # Construtor do analisador
    def __init__(self):
        # Inicializa a classe base do HTMLParser
        super().__init__()
        # Lista dos href encontrados, na ordem em que aparecem
        self.hrefs = []

    # Chamado pelo HTMLParser a cada tag de abertura encontrada
    def handle_starttag(self, tag, attrs):
        # Só interessam os links (tag <a>)
        if tag != "a":
            # Ignora qualquer outra tag
            return
        # Percorre os atributos da tag como pares (nome, valor)
        for nome, valor in attrs:
            # Procura o atributo href com valor preenchido
            if nome == "href" and valor:
                # Guarda apenas os que terminam em .zip (sem diferenciar maiúsculas) e sem repetir
                if valor.lower().endswith(".zip") and valor not in self.hrefs:
                    # Adiciona o href exatamente como veio no HTML
                    self.hrefs.append(valor)


# Gera a chave de ordenação do nome sem acentos (para "ÁGUA" não ir para o fim)
def _chave_sem_acento(nome):
    # Separa letras e acentos em caracteres distintos (forma NFKD)
    decomposto = unicodedata.normalize("NFKD", nome)
    # Remove os acentos (marcas combinantes) e padroniza em maiúsculas
    return "".join(c for c in decomposto if not unicodedata.combining(c)).upper()


# Versão pública da chave sem acento, usada pela busca da janela do plugin
def chave_sem_acento(nome):
    # Apenas repassa para a função validada
    return _chave_sem_acento(nome)


# Baixa a listagem da pasta da UF e devolve os municípios disponíveis
def listar_municipios(cod_uf, sigla, feedback=None):
    # Monta a URL da pasta de municípios da UF (termina com "/")
    url_pasta = url_pasta_municipios(cod_uf, sigla)
    # Cria a requisição bloqueante do QGIS
    requisicao = QgsBlockingNetworkRequest()
    # Faz o GET da página (sem forçar recarga do cache; feedback permite cancelar)
    erro = requisicao.get(QNetworkRequest(QUrl(url_pasta)), False, feedback)
    # Se o usuário cancelou durante a requisição
    if feedback is not None and feedback.isCanceled():
        # Interrompe com mensagem clara
        raise RuntimeError("Listagem de municípios cancelada pelo usuário.")
    # Se a requisição terminou com algum erro
    if erro != QgsBlockingNetworkRequest.ErrorCode.NoError:
        # Lança exceção explicando o que falhou e onde
        raise RuntimeError(
            # Mensagem com a UF, a URL e o erro devolvido pelo QGIS
            f"Não foi possível obter a lista de municípios de {sigla} em {url_pasta}: "
            # Texto do erro informado pela requisição
            f"{requisicao.errorMessage()}"
        )
    # Converte o conteúdo recebido (QByteArray) em texto UTF-8
    html = bytes(requisicao.reply().content()).decode("utf-8", errors="replace")
    # Cria o analisador de HTML
    extrator = _ExtratorZips()
    # Processa o HTML inteiro (é pequeno, fica em memória)
    extrator.feed(html)
    # Finaliza o processamento do analisador
    extrator.close()
    # Lista que vai receber os municípios
    municipios = []
    # Percorre cada href de zip encontrado
    for href in extrator.hrefs:
        # Os 7 primeiros caracteres são o código IBGE do município
        codigo = href[:7]
        # Ignora links que não começam com 7 dígitos
        if len(codigo) != 7 or not codigo.isdigit():
            # Pula para o próximo href
            continue
        # Decodifica os caracteres percentuais do href como UTF-8
        decodificado = unquote(href, encoding="utf-8", errors="replace")
        # Remove o código do início e a extensão ".zip" do fim
        nome = decodificado[7:-4]
        # Tira o "_" que separa o código do nome e troca os demais "_" por espaço
        nome = nome.lstrip("_").replace("_", " ").strip()
        # Guarda o município com a URL montada a partir do href ORIGINAL (sem decodificar)
        municipios.append({"codigo": codigo, "nome": nome, "url": url_pasta + href})
    # Se nenhum zip de município foi encontrado na página
    if not municipios:
        # Lança exceção explicando que a listagem veio vazia
        raise RuntimeError(
            # Mensagem com a UF e a URL consultada
            f"Nenhum arquivo de município encontrado para {sigla} em {url_pasta}."
        )
    # Ordena pelo nome ignorando acentos
    municipios.sort(key=lambda m: _chave_sem_acento(m["nome"]))
    # Devolve a lista de dicionários {"codigo", "nome", "url"}
    return municipios
