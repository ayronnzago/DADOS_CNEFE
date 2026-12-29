# -*- coding: utf-8 -*-
# Conversão do CSV do CNEFE (dentro do zip) em GeoPackage de pontos, via laço OGR feição a feição

# Funções de caminho e arquivo da biblioteca padrão
import os
# Medição do tempo da conversão
import time
# Leitura do zip sem extrair (nome do CSV, tamanho e primeiras linhas)
import zipfile
# Contagem de linhas por código sem descrição
from collections import Counter

# Bibliotecas do GDAL/OGR que acompanham o QGIS
from osgeo import gdal, ogr, osr

# Códigos válidos dos filtros (chaves em texto) e colunas de legenda
from .constantes import NIVEIS_GEOCODIFICACAO, ESPECIES, LEGENDAS
# Erros do GDAL como exceções só nesta thread
from .erros_gdal import erros_por_thread

# SRC de saída: SIRGAS 2000 geográfico
EPSG_SAIDA = 4674
# Quantidade de linhas lidas entre cada gravação de transação (e checagem de progresso/cancelamento)
TAMANHO_LOTE = 100000
# Quantidade de linhas usadas para estimar o tamanho médio de uma linha
LINHAS_AMOSTRA = 2000
# Nome da coluna do nível de geocodificação no CSV
CAMPO_NIVEL = "NV_GEO_COORD"
# Nome da coluna da espécie de endereço no CSV
CAMPO_ESPECIE = "COD_ESPECIE"
# Opções de abertura do CSV: colunas de coordenada e descarte delas como atributo
OPCOES_CSV = ["X_POSSIBLE_NAMES=LONGITUDE", "Y_POSSIBLE_NAMES=LATITUDE", "KEEP_GEOM_COLUMNS=NO"]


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


# Apaga o GeoPackage e os arquivos auxiliares que o SQLite pode deixar
def _apagar_gpkg(caminho):
    # Percorre o arquivo principal e os auxiliares (-wal, -shm, -journal)
    for sufixo in ("", "-wal", "-shm", "-journal"):
        # Apaga cada um, se existir
        _apagar(caminho + sufixo)


# Versão pública da limpeza do GeoPackage, usada pelo algoritmo de Processing
def apagar_gpkg(caminho):
    # Apenas repassa para a função validada
    _apagar_gpkg(caminho)


# Formata um número inteiro com ponto como separador de milhar (ex.: 12.570)
def _fmt(numero):
    # Formata com vírgula de milhar e troca por ponto (padrão brasileiro)
    return f"{numero:,}".replace(",", ".")


# Diz se o usuário pediu cancelamento
def _cancelado(feedback):
    # Só há cancelamento se houver feedback e ele estiver cancelado
    return feedback is not None and feedback.isCanceled()


# Valida a lista de códigos de um filtro e devolve um conjunto (ou None = sem filtro)
def _validar_codigos(codigos, validos, rotulo):
    # None significa "sem filtro"
    if codigos is None:
        # Nada a validar
        return None
    # Converte em conjunto (remove repetidos)
    conjunto = set(codigos)
    # Lista vazia não seleciona nada: provavelmente engano de quem chamou
    if not conjunto:
        # Explica que é preciso informar ao menos um código ou None
        raise ValueError(f"Nenhum código de {rotulo} informado (use None para não filtrar).")
    # Códigos que não existem no dicionário do IBGE
    invalidos = sorted(str(c) for c in conjunto if c not in validos)
    # Se houver algum inválido
    if invalidos:
        # Lança erro listando os inválidos e os válidos
        raise ValueError(
            # Mensagem com os códigos inválidos
            f"Código(s) de {rotulo} inválido(s): {', '.join(invalidos)}. "
            # Mensagem com os códigos aceitos
            f"Válidos: {', '.join(validos)}."
        )
    # Devolve o conjunto validado
    return conjunto


# Passo 1: descobre o nome e o tamanho descompactado do único CSV dentro do zip
def _csv_no_zip(caminho_zip):
    # Abre o zip só para leitura do índice (sem extrair)
    try:
        # Abre o arquivo zip
        with zipfile.ZipFile(caminho_zip) as arquivo_zip:
            # Lista os membros que são CSV
            csvs = [i for i in arquivo_zip.infolist() if i.filename.lower().endswith(".csv")]
    # Zip corrompido ou incompleto
    except zipfile.BadZipFile as erro:
        # Explica e sugere limpar o cache
        raise RuntimeError(
            # Mensagem com o caminho do zip
            f"Arquivo zip inválido ou corrompido: {caminho_zip}. Limpe o cache e baixe de novo."
        ) from erro
    # O formato esperado é exatamente 1 CSV por zip
    if len(csvs) != 1:
        # Explica quantos CSVs foram encontrados
        raise RuntimeError(f"Esperado 1 arquivo CSV em {caminho_zip}, encontrado(s) {len(csvs)}.")
    # Devolve o nome do CSV e seu tamanho descompactado em bytes
    return csvs[0].filename, csvs[0].file_size


# Passo 2: estima o total de linhas pelo tamanho descompactado / média de bytes por linha
def _estimar_linhas(caminho_zip, nome_csv, tamanho):
    # Total de bytes lidos na amostra
    total_bytes = 0
    # Total de linhas lidas na amostra
    total_linhas = 0
    # Abre o zip
    with zipfile.ZipFile(caminho_zip) as arquivo_zip:
        # Abre o CSV por streaming (sem descompactar tudo)
        with arquivo_zip.open(nome_csv) as csv:
            # Lê no máximo LINHAS_AMOSTRA linhas
            for _ in range(LINHAS_AMOSTRA):
                # Lê uma linha em bytes
                linha = csv.readline()
                # Fim do arquivo
                if not linha:
                    # Para a leitura
                    break
                # Soma os bytes da linha
                total_bytes += len(linha)
                # Conta a linha
                total_linhas += 1
    # Média de bytes por linha (0 se nada foi lido)
    media = total_bytes / total_linhas if total_linhas else 0
    # Sem média válida (arquivo vazio): evita divisão por zero
    if media == 0:
        # Estimativa mínima
        return 1
    # Estimativa do total de linhas (no mínimo 1)
    return max(1, int(tamanho / media))


# Localiza as colunas de legenda: lista de (índice do código no CSV, índice da legenda no GPKG,
# coluna do código, descrições por código)
def _localizar_legendas(defn_origem, defn_destino):
    # Lista final
    legendas = []
    # Percorre a tabela única das legendas
    for coluna, (coluna_legenda, descricoes) in LEGENDAS.items():
        # Posição do código no CSV
        idx_codigo = defn_origem.GetFieldIndex(coluna)
        # CSV sem esta coluna de código: não há o que explicar
        if idx_codigo < 0:
            # Vai para a próxima
            continue
        # Posição da legenda no GPKG
        idx_legenda = defn_destino.GetFieldIndex(coluna_legenda)
        # Camada existente criada sem a legenda (modo acrescentar)
        if idx_legenda < 0:
            # Explica qual coluna faltou
            raise RuntimeError(f"Coluna {coluna_legenda} não encontrada na camada de saída.")
        # Guarda as posições e as descrições
        legendas.append((idx_codigo, idx_legenda, coluna, descricoes))
    # Devolve a lista
    return legendas


# Grava no disco a transação aberta e interrompe se ela falhar
def _gravar_lote(destino, erros):
    # Diferente de 0 = o lote não foi gravado
    if destino.CommitTransaction() != ogr.OGRERR_NONE:
        # Interrompe com a causa, se o GDAL informou
        erros.falhar("Não foi possível gravar o lote no GeoPackage.")
    # Erro informado pelo GDAL mesmo com retorno 0
    erros.conferir()


# Converte o CSV do zip em GeoPackage de pontos, com filtros opcionais
# (acrescentar=True grava na camada nome_camada de um GPKG já existente, sem apagá-lo antes;
# em erro ou cancelamento o GPKG inteiro é apagado, inclusive o que já havia nele)
def converter_zip(caminho_zip, caminho_saida, niveis=None, especies=None,
                  nome_camada="cnefe", feedback=None, acrescentar=False):
    # Marca o início para medir a duração
    inicio = time.perf_counter()
    # A saída precisa ser GeoPackage (único formato da v1.0)
    if not caminho_saida.lower().endswith(".gpkg"):
        # Explica o formato exigido
        raise ValueError(f"O arquivo de saída deve terminar em .gpkg: {caminho_saida}")
    # Valida os níveis de geocodificação pedidos
    filtro_niveis = _validar_codigos(niveis, NIVEIS_GEOCODIFICACAO, "nível de geocodificação")
    # Valida as espécies de endereço pedidas
    filtro_especies = _validar_codigos(especies, ESPECIES, "espécie de endereço")
    # O zip precisa existir
    if not os.path.isfile(caminho_zip):
        # Explica qual arquivo faltou
        raise RuntimeError(f"Arquivo zip não encontrado: {caminho_zip}")
    # Se o usuário já cancelou antes de começar
    if _cancelado(feedback):
        # Interrompe sem converter
        raise RuntimeError("Conversão cancelada pelo usuário.")

    # Passo 1: nome e tamanho descompactado do CSV
    nome_csv, tamanho_csv = _csv_no_zip(caminho_zip)
    # Passo 2: estimativa do total de linhas
    estimado = _estimar_linhas(caminho_zip, nome_csv, tamanho_csv)
    # Informa a estimativa
    _info(feedback, f"Lendo {nome_csv} (~{_fmt(estimado)} linhas estimadas)")

    # Modo acrescentar: o GPKG de saída precisa existir
    if acrescentar:
        # Sem arquivo não há camada onde acrescentar
        if not os.path.isfile(caminho_saida):
            # Explica qual arquivo faltou
            raise RuntimeError(f"GeoPackage para acrescentar não encontrado: {caminho_saida}")
    # Se a saída já existe, apaga antes de criar de novo
    elif os.path.exists(caminho_saida):
        # Remove o GPKG e auxiliares
        _apagar_gpkg(caminho_saida)
        # Se continuar existindo, provavelmente está aberto em outro programa
        if os.path.exists(caminho_saida):
            # Explica o problema
            raise RuntimeError(
                # Mensagem com o caminho e a causa provável
                f"Não foi possível substituir {caminho_saida}: o arquivo pode estar aberto no QGIS."
            )

    # Caminho do CSV dentro do zip para o GDAL (sempre com barras normais)
    caminho_vsizip = "/vsizip/" + caminho_zip.replace("\\", "/") + "/" + nome_csv
    # Caminho de saída para o GDAL (sempre com barras normais)
    saida_gdal = caminho_saida.replace("\\", "/")

    # Contadores da conversão
    lidos = 0
    # Feições gravadas no GPKG
    gravados = 0
    # Feições que passaram nos filtros mas não têm coordenada
    sem_geometria = 0
    # Linhas gravadas com código sem descrição, por (coluna, código)
    sem_legenda = Counter()
    # Marca se o usuário cancelou no meio do laço
    cancelou = False
    # Erro ocorrido dentro do bloco GDAL (tratado depois de fechar os datasets)
    falha = None

    # Variáveis dos objetos GDAL (precisam existir para o finally)
    origem = camada_origem = destino = camada_destino = srs = None
    # Erros do GDAL interrompem a conversão, só nesta thread (os datasets são fechados aqui dentro)
    with erros_por_thread() as erros:
        # Bloco protegido: tudo que usa GDAL fica aqui
        try:
            # Passo 3: abre o CSV direto do zip, com as colunas de coordenada viradas geometria
            origem = erros.exigir(
                # Abertura só para leitura
                gdal.OpenEx(caminho_vsizip, gdal.OF_VECTOR, open_options=OPCOES_CSV),
                # Mensagem usada se o GDAL não informar a causa
                f"Não foi possível abrir {nome_csv}.",
            )
            # Camada única do CSV
            camada_origem = origem.GetLayer(0)
            # Definição dos campos da origem
            defn_origem = camada_origem.GetLayerDefn()
            # Índice da coluna de nível (só necessário se houver filtro)
            idx_nivel = defn_origem.GetFieldIndex(CAMPO_NIVEL)
            # Índice da coluna de espécie (só necessário se houver filtro)
            idx_especie = defn_origem.GetFieldIndex(CAMPO_ESPECIE)
            # Filtro de nível pedido, mas coluna ausente
            if filtro_niveis is not None and idx_nivel < 0:
                # Explica qual coluna faltou
                raise RuntimeError(f"Coluna {CAMPO_NIVEL} não encontrada em {nome_csv}.")
            # Filtro de espécie pedido, mas coluna ausente
            if filtro_especies is not None and idx_especie < 0:
                # Explica qual coluna faltou
                raise RuntimeError(f"Coluna {CAMPO_ESPECIE} não encontrada em {nome_csv}.")

            # Passo 4 (acrescentar): abre o GeoPackage existente para atualização
            if acrescentar:
                # Abre o GPKG em modo de escrita
                destino = erros.exigir(
                    # Abertura para atualização
                    gdal.OpenEx(saida_gdal, gdal.OF_VECTOR | gdal.OF_UPDATE),
                    # Mensagem usada se o GDAL não informar a causa
                    f"Não foi possível abrir {caminho_saida}.",
                )
                # Camada onde as feições serão acrescentadas
                camada_destino = destino.GetLayerByName(nome_camada)
                # Camada ausente no GPKG
                if camada_destino is None:
                    # Explica qual camada faltou
                    raise RuntimeError(f"Camada {nome_camada} não encontrada em {caminho_saida}.")
            # Passo 4: cria o GeoPackage de destino
            else:
                # Cria o arquivo GPKG
                destino = erros.exigir(
                    # Criação pelo driver GPKG
                    ogr.GetDriverByName("GPKG").CreateDataSource(saida_gdal),
                    # Mensagem usada se o GDAL não informar a causa
                    f"Não foi possível criar {caminho_saida}.",
                )
                # Cria o SRC de saída
                srs = osr.SpatialReference()
                # Define SIRGAS 2000 geográfico (EPSG:4674)
                srs.ImportFromEPSG(EPSG_SAIDA)
                # Ordem de eixos longitude/latitude (a mesma do CSV), sem trocar X e Y
                srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
                # Cria a camada de pontos (o SRC é só atribuído; não há reprojeção)
                camada_destino = erros.exigir(
                    # Criação da camada
                    destino.CreateLayer(nome_camada, srs, ogr.wkbPoint),
                    # Mensagem usada se o GDAL não informar a causa
                    f"Não foi possível criar a camada {nome_camada}.",
                )
                # Copia todas as definições de campo da origem (todas texto), sem alterar nenhuma
                for i in range(defn_origem.GetFieldCount()):
                    # Cria o campo igual ao da origem
                    camada_destino.CreateField(defn_origem.GetFieldDefn(i))
                    # Nome do campo copiado
                    coluna = defn_origem.GetFieldDefn(i).GetName()
                    # Coluna de código com legenda
                    if coluna in LEGENDAS:
                        # Cria a legenda logo depois do código, também como texto
                        camada_destino.CreateField(ogr.FieldDefn(LEGENDAS[coluna][0], ogr.OFTString))
            # Definição dos campos do destino (usada para criar as feições)
            defn_destino = camada_destino.GetLayerDefn()

            # Posições das colunas de código e de legenda
            legendas = _localizar_legendas(defn_origem, defn_destino)
            # Erro na criação do SRC, dos campos ou na abertura: para antes de gravar
            erros.conferir()
            # Último passo de 10 % informado no log
            ultimo_passo = -1
            # Passo 6: abre a primeira transação
            destino.StartTransaction()
            # Passo 5: laço feição a feição
            for feicao in camada_origem:
                # Conta a linha lida
                lidos += 1
                # Fim de lote: grava a transação, atualiza progresso e checa cancelamento
                if lidos % TAMANHO_LOTE == 0:
                    # Erro de leitura ou de gravação durante o lote
                    erros.conferir()
                    # Grava o lote no disco
                    _gravar_lote(destino, erros)
                    # Passo 7: progresso estimado, limitado a 99 % até o fim real
                    porcentagem = min(99.0, lidos * 100.0 / estimado)
                    # Se há feedback, atualiza a barra
                    if feedback is not None:
                        # Barra de progresso
                        feedback.setProgress(porcentagem)
                    # Passo de 10 % atual
                    passo = int(porcentagem // 10)
                    # Só escreve no log quando muda de passo
                    if passo != ultimo_passo:
                        # Guarda o passo atual
                        ultimo_passo = passo
                        # Escreve linhas lidas e gravadas
                        _info(feedback, f"{_fmt(lidos)} linhas lidas, {_fmt(gravados)} gravadas")
                    # Passo 8: cancelamento verificado a cada lote
                    if _cancelado(feedback):
                        # Marca o cancelamento
                        cancelou = True
                        # Sai do laço
                        break
                    # Abre a próxima transação
                    destino.StartTransaction()
                # Filtro de nível: compara o texto da coluna com o conjunto pedido
                if filtro_niveis is not None and feicao.GetFieldAsString(idx_nivel) not in filtro_niveis:
                    # Não atende ao filtro: pula
                    continue
                # Filtro de espécie: compara o texto da coluna com o conjunto pedido
                if filtro_especies is not None and feicao.GetFieldAsString(idx_especie) not in filtro_especies:
                    # Não atende ao filtro: pula
                    continue
                # Geometria montada a partir de LONGITUDE/LATITUDE
                geometria = feicao.GetGeometryRef()
                # Coordenada vazia: não grava, só conta
                if geometria is None or geometria.IsEmpty():
                    # Conta a feição sem geometria
                    sem_geometria += 1
                    # Pula para a próxima
                    continue
                # Cria a feição de destino
                nova = ogr.Feature(defn_destino)
                # Copia atributos (por nome) e geometria da origem
                nova.SetFrom(feicao)
                # Preenche as legendas
                for idx_codigo, idx_legenda, coluna, descricoes in legendas:
                    # Código desta linha
                    codigo = feicao.GetFieldAsString(idx_codigo)
                    # Descrição do código (None = fora da tabela)
                    descricao = descricoes.get(codigo)
                    # Código preenchido, mas desconhecido
                    if descricao is None and codigo:
                        # Conta a linha (se a gravação falhar, a contagem é descartada com o resto)
                        sem_legenda[(coluna, codigo)] += 1
                    # Grava a descrição, ou texto vazio como o IBGE faz com o código vazio
                    nova.SetField(idx_legenda, descricao or "")
                # Grava a feição no GPKG (diferente de 0 = recusada)
                if camada_destino.CreateFeature(nova) != ogr.OGRERR_NONE:
                    # Interrompe com a causa, se o GDAL informou
                    erros.falhar(f"O GeoPackage recusou a feição da linha {lidos}.")
                # Conta a feição gravada
                gravados += 1
            # A leitura pode ter parado no meio por um erro (ex.: zip corrompido)
            erros.conferir()
            # Se não cancelou, grava a última transação aberta
            if not cancelou:
                # Grava o lote final
                _gravar_lote(destino, erros)
        # Qualquer erro do GDAL/OGR ou de validação de colunas
        except Exception as erro:
            # Guarda para tratar depois de fechar os datasets. Sem o traceback, que manteria o GPKG
            # aberto (e impossível de apagar) quando a falha ocorre dentro de um método do dataset
            falha = erro.with_traceback(None)
        # Sempre executado: fecha os datasets
        finally:
            # Libera a camada de destino antes do dataset
            camada_destino = None
            # Fecha o GPKG (grava o que estiver pendente)
            destino = None
            # Libera a camada de origem antes do dataset
            camada_origem = None
            # Fecha o CSV
            origem = None
            # Libera o SRC
            srs = None

    # Cancelado pelo usuário: apaga o GPKG parcial
    if cancelou:
        # Remove o GPKG e auxiliares
        _apagar_gpkg(caminho_saida)
        # Lança a exceção de cancelamento
        raise RuntimeError("Conversão cancelada pelo usuário.")
    # Houve erro: apaga o GPKG parcial para não deixar arquivo quebrado
    if falha is not None:
        # Remove o GPKG e auxiliares
        _apagar_gpkg(caminho_saida)
        # Relança com mensagem clara, preservando a causa original
        raise RuntimeError(f"Falha na conversão de {caminho_zip}: {falha}") from falha

    # Duração total em segundos
    segundos = round(time.perf_counter() - inicio, 1)
    # Se há feedback, marca 100 % só agora, no fim real
    if feedback is not None:
        # Barra de progresso completa
        feedback.setProgress(100)
    # Resumo da conversão
    _info(
        # Feedback que recebe a mensagem
        feedback,
        # Mensagem com lidos, gravados, sem geometria e tempo
        f"Conversão concluída: {_fmt(lidos)} lidas, {_fmt(gravados)} gravadas, "
        # Continuação da mensagem
        f"{_fmt(sem_geometria)} sem coordenada, em {segundos} s"
    )
    # Nenhuma feição gravada: avisa o usuário
    if gravados == 0:
        # No modo acrescentar a camada pode ter feições de outros arquivos
        if acrescentar:
            # Aviso no log, só sobre este arquivo
            _aviso(feedback, "Nenhuma feição deste arquivo atendeu aos filtros.")
        # Camada criada nesta chamada
        else:
            # Aviso no log
            _aviso(feedback, "Nenhuma feição atendeu aos filtros; a camada está vazia.")
    # Devolve o resumo
    return {
        # Caminho do GPKG gerado
        "caminho": caminho_saida,
        # Nome da camada dentro do GPKG
        "camada": nome_camada,
        # Linhas lidas do CSV
        "lidos": lidos,
        # Feições gravadas
        "gravados": gravados,
        # Feições sem coordenada (não gravadas)
        "sem_geometria": sem_geometria,
        # Linhas com código sem descrição, por (coluna, código); quem chama avisa o usuário
        "sem_legenda": sem_legenda,
        # Duração em segundos
        "segundos": segundos,
    }
