# -*- coding: utf-8 -*-
# Download dos zips do CNEFE para um cache local, gravando em disco aos poucos

# Funções de caminho e arquivo da biblioteca padrão
import os
# Função para decodificar os caracteres percentuais (%C3%82 etc.) da URL
from urllib.parse import unquote

# Classes de URL e de laço de eventos do Qt, via qgis.PyQt (Qt5 e Qt6)
from qgis.PyQt.QtCore import QUrl, QEventLoop
# Classe de requisição de rede do Qt, via qgis.PyQt
from qgis.PyQt.QtNetwork import QNetworkRequest
# Classes do QGIS: aplicação (pasta do perfil), downloader em disco e requisição bloqueante
from qgis.core import QgsApplication, QgsFileDownloader, QgsBlockingNetworkRequest

# Nome da subpasta do cache dentro da pasta do perfil do QGIS
NOME_PASTA_CACHE = "cache_dados_cnefe"
# Quantidade de bytes em 1 MB (usado nas mensagens e na limpeza)
BYTES_POR_MB = 1024 * 1024


# Envia uma mensagem informativa ao feedback, se ele existir e suportar mensagens
def _info(feedback, mensagem):
    # O QgsFeedback simples não tem pushInfo; o de Processing tem
    if feedback is not None and hasattr(feedback, "pushInfo"):
        # Escreve a mensagem no log do algoritmo
        feedback.pushInfo(mensagem)


# Envia um aviso ao feedback, se ele existir e suportar avisos
def _aviso(feedback, mensagem):
    # O QgsFeedback simples não tem pushWarning; o de Processing tem
    if feedback is not None and hasattr(feedback, "pushWarning"):
        # Escreve o aviso no log do algoritmo
        feedback.pushWarning(mensagem)


# Apaga um arquivo sem lançar erro se ele não existir ou não puder ser apagado
def _apagar(caminho):
    # Tenta remover o arquivo
    try:
        # Remove o arquivo do disco
        os.remove(caminho)
    # Arquivo inexistente ou em uso: não há o que fazer aqui
    except OSError:
        # Ignora o erro silenciosamente
        pass


# Retorna (e cria, se preciso) a pasta de cache dentro do perfil do QGIS
def pasta_cache():
    # Monta o caminho: <pasta do perfil do QGIS>/cache_dados_cnefe
    caminho = os.path.join(QgsApplication.qgisSettingsDirPath(), NOME_PASTA_CACHE)
    # Cria a pasta (e as intermediárias) se ainda não existir
    os.makedirs(caminho, exist_ok=True)
    # Devolve o caminho da pasta
    return caminho


# Obtém o nome do arquivo local a partir da URL (ex.: 5200100_ABADIÂNIA.zip)
def _nome_arquivo(url):
    # Pega o último trecho da URL, depois da última barra
    trecho = url.rstrip("/").rsplit("/", 1)[-1]
    # Decodifica os caracteres percentuais como UTF-8
    nome = unquote(trecho, encoding="utf-8", errors="replace")
    # Garante que é só um nome de arquivo (um "%2F" decodificado não vira subpasta)
    return os.path.basename(nome)


# Consulta o tamanho do arquivo no servidor via HEAD; devolve None se não conseguir
def _tamanho_remoto(url, feedback):
    # Cria a requisição bloqueante do QGIS (usa o QgsNetworkAccessManager e o proxy)
    requisicao = QgsBlockingNetworkRequest()
    # Faz a HEAD forçando consulta ao servidor (sem cache de rede); feedback permite cancelar
    erro = requisicao.head(QNetworkRequest(QUrl(url)), True, feedback)
    # Se a requisição falhou (sem internet, servidor fora etc.)
    if erro != QgsBlockingNetworkRequest.ErrorCode.NoError:
        # Sinaliza que não foi possível obter o tamanho
        return None
    # Lê o cabeçalho Content-Length da resposta
    cabecalho = bytes(requisicao.reply().rawHeader(b"Content-Length")).decode("ascii", errors="ignore")
    # Tenta converter o cabeçalho em número inteiro
    try:
        # Devolve o tamanho em bytes informado pelo servidor
        return int(cabecalho.strip())
    # Cabeçalho ausente ou inválido
    except ValueError:
        # Sinaliza que não foi possível obter o tamanho
        return None


# Versão pública da consulta de tamanho (bytes ou None), usada pelo algoritmo de Processing
def tamanho_remoto(url, feedback=None):
    # Apenas repassa para a função validada
    return _tamanho_remoto(url, feedback)


# Baixa o zip da URL para o cache (ou reutiliza a cópia válida) e devolve o caminho local
def baixar_zip(url, feedback=None):
    # Nome do arquivo local, decodificado da URL
    nome = _nome_arquivo(url)
    # Caminho final do zip dentro da pasta de cache
    destino = os.path.join(pasta_cache(), nome)
    # Caminho temporário usado durante o download
    parcial = destino + ".part"

    # Se já existe uma cópia no cache, verifica se ainda é válida
    if os.path.exists(destino):
        # Tamanho da cópia local em bytes
        tamanho_local = os.path.getsize(destino)
        # Tamanho informado pelo servidor (ou None se não deu para consultar)
        tamanho_servidor = _tamanho_remoto(url, feedback)
        # Mesmo tamanho: a cópia local é reaproveitada
        if tamanho_servidor == tamanho_local:
            # Informa que não será baixado de novo
            _info(feedback, f"Usando arquivo do cache: {destino}")
            # Devolve o caminho da cópia local
            return destino
        # Não foi possível consultar o servidor (ex.: sem internet)
        if tamanho_servidor is None:
            # Avisa que a cópia local será usada sem validação
            _aviso(feedback, f"Não foi possível verificar {nome} no servidor; usando a cópia do cache.")
            # Devolve o caminho da cópia local
            return destino
        # Tamanhos diferentes: a cópia local está desatualizada ou incompleta
        _info(feedback, f"Cache desatualizado para {nome}; baixando de novo.")

    # Se o usuário já cancelou antes de começar
    if feedback is not None and feedback.isCanceled():
        # Interrompe sem baixar nada
        raise RuntimeError("Download cancelado pelo usuário.")

    # Remove um .part que tenha sobrado de uma tentativa anterior
    _apagar(parcial)
    # Informa o início do download
    _info(feedback, f"Baixando {nome}...")

    # Estado do download, preenchido pelos sinais do downloader
    estado = {"concluido": False, "cancelado": False, "erros": [], "ultimo_passo": -1}
    # Cria o downloader do QGIS gravando no .part; delayStart=True para ligar os sinais antes
    downloader = QgsFileDownloader(QUrl(url), parcial, "", True)
    # Laço de eventos local: processa a rede nesta thread até o download terminar
    loop = QEventLoop()

    # Chamado quando o download termina com sucesso
    def ao_concluir(*args):
        # Marca o download como concluído
        estado["concluido"] = True

    # Chamado quando o download é cancelado
    def ao_cancelar(*args):
        # Marca o download como cancelado
        estado["cancelado"] = True

    # Chamado quando ocorre erro de rede ou de gravação
    def ao_errar(mensagens):
        # Guarda as mensagens de erro recebidas
        estado["erros"].extend(list(mensagens))

    # Chamado a cada bloco recebido, com bytes recebidos e total
    def ao_progredir(recebido, total):
        # Se o usuário pediu cancelamento, interrompe o downloader
        if feedback is not None and feedback.isCanceled():
            # Cancela a transferência (o downloader emite downloadCanceled e downloadExited)
            downloader.cancelDownload()
            # Não atualiza o progresso depois de cancelar
            return
        # Sem feedback ou sem tamanho total conhecido, não há como calcular a porcentagem
        if feedback is None or total <= 0:
            # Sai sem atualizar o progresso
            return
        # Porcentagem baixada até agora
        porcentagem = recebido * 100.0 / total
        # Atualiza a barra de progresso (0 a 100)
        feedback.setProgress(porcentagem)
        # Passo de 10 % atual (0, 1, ..., 10)
        passo = int(porcentagem // 10)
        # Só escreve no log quando muda de passo, para não gerar milhares de linhas
        if passo != estado["ultimo_passo"]:
            # Guarda o passo atual
            estado["ultimo_passo"] = passo
            # Escreve MB baixados / MB total
            _info(feedback, f"{recebido / BYTES_POR_MB:.1f} MB de {total / BYTES_POR_MB:.1f} MB")

    # Liga o sinal de sucesso
    downloader.downloadCompleted.connect(ao_concluir)
    # Liga o sinal de cancelamento
    downloader.downloadCanceled.connect(ao_cancelar)
    # Liga o sinal de erro
    downloader.downloadError.connect(ao_errar)
    # Liga o sinal de progresso
    downloader.downloadProgress.connect(ao_progredir)
    # O sinal de saída (sucesso, erro ou cancelamento) encerra o laço local
    downloader.downloadExited.connect(loop.quit)
    # Se há feedback, o botão Cancelar também interrompe o download imediatamente
    if feedback is not None:
        # Conexão entre threads: entregue em fila e processada pelo laço local
        feedback.canceled.connect(downloader.cancelDownload)

    # Bloco protegido para sempre desligar o sinal do feedback no final
    try:
        # Inicia a transferência
        downloader.startDownload()
        # Roda o laço até o downloadExited (nunca usar exec_())
        loop.exec()
    # Executado com sucesso ou erro
    finally:
        # Se há feedback, desfaz a ligação com o downloader
        if feedback is not None:
            # Tenta desconectar o sinal de cancelamento
            try:
                # Desliga o feedback do downloader
                feedback.canceled.disconnect(downloader.cancelDownload)
            # Já desconectado: nada a fazer
            except (TypeError, RuntimeError):
                # Ignora
                pass
        # Libera o downloader (fecha o arquivo .part, se ainda aberto)
        downloader = None

    # Download cancelado (pelo sinal ou pelo feedback)
    if estado["cancelado"] or (feedback is not None and feedback.isCanceled()):
        # Apaga o arquivo incompleto
        _apagar(parcial)
        # Lança a exceção de cancelamento
        raise RuntimeError("Download cancelado pelo usuário.")
    # Houve erro, não concluiu ou o arquivo não foi gravado
    if estado["erros"] or not estado["concluido"] or not os.path.exists(parcial):
        # Apaga o arquivo incompleto
        _apagar(parcial)
        # Junta as mensagens de erro (ou usa uma genérica)
        detalhes = "; ".join(estado["erros"]) or "o download não foi concluído"
        # Lança exceção com mensagem clara
        raise RuntimeError(f"Falha ao baixar {nome} de {url}: {detalhes}")

    # Renomeia o .part para o nome final (substitui uma cópia antiga, inclusive no Windows)
    os.replace(parcial, destino)
    # Se há feedback, marca 100 % no progresso
    if feedback is not None:
        # Barra de progresso completa
        feedback.setProgress(100)
    # Informa o fim do download
    _info(feedback, f"Download concluído: {destino}")
    # Devolve o caminho do zip no cache
    return destino


# Apaga os .zip e .part do cache e devolve quantos MB foram liberados
def limpar_cache():
    # Pasta de cache (criada se não existir)
    pasta = pasta_cache()
    # Total de bytes apagados
    liberados = 0
    # Percorre todos os itens da pasta
    for nome in os.listdir(pasta):
        # Considera apenas zips e downloads incompletos
        if not nome.lower().endswith((".zip", ".part")):
            # Pula outros arquivos
            continue
        # Caminho completo do arquivo
        caminho = os.path.join(pasta, nome)
        # Ignora se não for um arquivo comum
        if not os.path.isfile(caminho):
            # Pula pastas e outros itens
            continue
        # Tenta medir e apagar o arquivo
        try:
            # Tamanho do arquivo em bytes
            tamanho = os.path.getsize(caminho)
            # Apaga o arquivo
            os.remove(caminho)
            # Soma ao total liberado
            liberados += tamanho
        # Arquivo em uso (ex.: aberto pelo GDAL) ou sem permissão
        except OSError:
            # Ignora e continua com os demais
            continue
    # Devolve o total liberado em MB
    return liberados / BYTES_POR_MB
