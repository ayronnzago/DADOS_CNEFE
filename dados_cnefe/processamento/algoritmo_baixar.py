# -*- coding: utf-8 -*-
# Algoritmo de Processing: baixa o CNEFE (municípios ou UF inteira) e grava um GeoPackage de pontos

# Verificação de arquivo existente
import os
# Contagem de linhas por código sem descrição
from collections import Counter

# Classes de Processing do QGIS
from qgis.core import (
    # Classe base dos algoritmos
    QgsProcessingAlgorithm,
    # Exceção que o Processing mostra como erro do algoritmo
    QgsProcessingException,
    # Barra de progresso dividida em etapas
    QgsProcessingMultiStepFeedback,
    # Parâmetro de lista de opções
    QgsProcessingParameterEnum,
    # Parâmetro de texto
    QgsProcessingParameterString,
    # Parâmetro de camada vetorial de saída
    QgsProcessingParameterVectorDestination,
)

# Constantes da fonte de dados
from ..core.constantes import UFS, ESPECIES, NIVEIS_GEOCODIFICACAO, url_zip_uf
# Listagem dos municípios da UF
from ..core.listagem import listar_municipios
# Download com cache e consulta do tamanho no servidor
from ..core.download import baixar_zip, tamanho_remoto, BYTES_POR_MB
# Conversão do zip em GeoPackage e limpeza da saída
from ..core.conversao import converter_zip, apagar_gpkg
# Validações, estimativa de tempo e avisos de legenda (funções puras)
from ..core.validacao import (
    # Entradas do algoritmo
    ler_municipios, codigos_filtro,
    # Estimativa de tempo
    estimar_segundos, formatar_duracao,
    # Códigos sem descrição
    avisos_sem_legenda,
    # Nome do município no nome da camada
    nome_para_camada,
)

# Opção de abrangência: um município
MUNICIPIO = "Município"
# Opção de abrangência: a UF inteira
UF_INTEIRA = "UF inteira"
# Dicionário sigla -> código da UF (ex.: "DF" -> "53")
CODIGO_POR_SIGLA = {sigla: codigo for codigo, sigla, _ in UFS}


# Monta os rótulos "código – descrição" de um dicionário de filtro
def _rotulos(dicionario):
    # Um rótulo por item, na ordem do dicionário
    return [f"{codigo} – {descricao}" for codigo, descricao in dicionario.items()]


# Monta a linha da ajuda que liga índice -> código de um filtro
def _indices_ajuda(dicionario):
    # Ex.: "0 = código 1, 1 = código 2, ..."
    return ", ".join(f"{i} = {codigo}" for i, codigo in enumerate(dicionario))


# Formata um número com 1 casa decimal e vírgula (padrão brasileiro)
def _decimal(numero):
    # Troca o ponto decimal por vírgula
    return f"{numero:.1f}".replace(".", ",")


# Passa para a etapa indicada e zera o progresso PRÓPRIO do feedback de etapas.
# Sem zerar, ele guarda o 100 da etapa anterior e o QgsFeedback ignora o próximo setProgress(100)
# (só emite quando o valor muda), deixando a barra parada no início da última etapa.
def _iniciar_etapa(multi, etapa):
    # Etapa atual da barra única
    multi.setCurrentStep(etapa)
    # Zera o progresso interno da etapa (o geral fica no início da etapa)
    multi.setProgress(0)


# Formata um inteiro com ponto como separador de milhar (ex.: 12.570)
def _inteiro(numero):
    # Formata com vírgula de milhar e troca por ponto
    return f"{numero:,}".replace(",", ".")


# Texto de ajuda exibido ao lado do diálogo, antes de rodar
AJUDA = f"""
<p>Baixa os endereços do CNEFE 2022 (IBGE) de um ou mais municípios da mesma UF, ou da UF
inteira, e grava uma camada única de pontos em GeoPackage, em SIRGAS 2000 (EPSG:4674). Os zips
baixados ficam em cache e não são baixados de novo.</p>
<p><b>Abrangência</b>: escolha "Município" ou "UF inteira". Em "Município", informe um ou mais
códigos IBGE de 7 dígitos separados por vírgula (ex.: 5200100, 5200050), todos da UF escolhida.
Códigos repetidos são ignorados.</p>
<p><b>Tudo ou nada</b>: se algum município falhar ou você cancelar, nenhum resultado é
entregue.</p>
<p><b>Atenção – UF inteira</b>: pode levar dezenas de minutos; acompanhe o log e cancele se
precisar. Maiores UFs (tamanho do zip e estimativa aproximada de conversão, sem contar o download):
SP 1,0 GB (~43 min) · MG 512 MB (~21 min) · BA 380 MB (~16 min) · RJ 322 MB (~13 min) ·
RS 236 MB (~10 min) · PR 231 MB (~10 min). Filtros seletivos tendem a ser mais rápidos.</p>
<p><b>Atenção – saída</b>: o arquivo de saída é substituído por inteiro; não use um GeoPackage
que contenha outras camadas. Use "Salvar em arquivo…" com extensão .gpkg.</p>
<p><b>Filtros</b>: por padrão todos os itens vêm marcados (sem filtro). Em processing.run(),
informe a lista de índices.<br>
Espécies: {_indices_ajuda(ESPECIES)}.<br>
Níveis de geocodificação: {_indices_ajuda(NIVEIS_GEOCODIFICACAO)}.</p>
"""


# Algoritmo "Baixar endereços do CNEFE"
class AlgoritmoBaixarEnderecos(QgsProcessingAlgorithm):
    # Nome interno (id completo: dadoscnefe:baixar_enderecos)
    def name(self):
        # Texto fixo, sem espaços
        return "baixar_enderecos"

    # Nome exibido na Caixa de Ferramentas
    def displayName(self):
        # Nome em português
        return "Baixar endereços do CNEFE"

    # Texto de ajuda exibido no diálogo
    def shortHelpString(self):
        # Texto montado no carregamento do módulo
        return AJUDA

    # Cria uma instância nova (o Processing usa uma por execução)
    def createInstance(self):
        # Nova instância, sem estado compartilhado
        return AlgoritmoBaixarEnderecos()

    # Declara os parâmetros, na ordem do diálogo
    def initAlgorithm(self, config=None):
        # Abrangência: sem valor padrão, para ser sempre escolhida explicitamente
        self.addParameter(QgsProcessingParameterEnum(
            # Nome do parâmetro
            "ABRANGENCIA",
            # Rótulo
            "Abrangência",
            # Opções (o valor é o próprio texto)
            options=[MUNICIPIO, UF_INTEIRA],
            # Sem valor padrão
            defaultValue=None,
            # Valor legível em processing.run()
            usesStaticStrings=True,
        ))
        # UF: pelas siglas, em ordem alfabética (a lista UFS em constantes.py não muda)
        self.addParameter(QgsProcessingParameterEnum(
            # Nome do parâmetro
            "UF",
            # Rótulo
            "UF",
            # Siglas das 27 UFs, ordenadas só aqui na montagem do parâmetro
            options=sorted(sigla for _, sigla, _ in UFS),
            # Sem valor padrão
            defaultValue=None,
            # Valor legível em processing.run() (ex.: 'DF')
            usesStaticStrings=True,
        ))
        # Municípios: códigos IBGE como texto, separados por vírgula (só para abrangência Município)
        self.addParameter(QgsProcessingParameterString(
            # Nome do parâmetro
            "MUNICIPIOS",
            # Rótulo
            "Códigos IBGE dos municípios (7 dígitos, separados por vírgula; só para abrangência Município)",
            # Opcional: em UF inteira fica em branco
            optional=True,
        ))
        # Filtro de espécie: todos marcados por padrão
        self.addParameter(QgsProcessingParameterEnum(
            # Nome do parâmetro
            "ESPECIES",
            # Rótulo
            "Espécies de endereço",
            # Rótulos "código – descrição"
            options=_rotulos(ESPECIES),
            # Permite marcar vários
            allowMultiple=True,
            # Todos os índices marcados
            defaultValue=list(range(len(ESPECIES))),
        ))
        # Filtro de nível de geocodificação: todos marcados por padrão
        self.addParameter(QgsProcessingParameterEnum(
            # Nome do parâmetro
            "NIVEIS",
            # Rótulo
            "Níveis de geocodificação",
            # Rótulos "código – descrição"
            options=_rotulos(NIVEIS_GEOCODIFICACAO),
            # Permite marcar vários
            allowMultiple=True,
            # Todos os índices marcados
            defaultValue=list(range(len(NIVEIS_GEOCODIFICACAO))),
        ))
        # Saída: GeoPackage (o provedor só aceita .gpkg)
        self.addParameter(QgsProcessingParameterVectorDestination(
            # Nome do parâmetro
            "OUTPUT",
            # Rótulo
            "Endereços CNEFE",
        ))

    # Execução do algoritmo (em segundo plano)
    def processAlgorithm(self, parameters, context, feedback):
        # Abrangência escolhida ("Município" ou "UF inteira")
        abrangencia = self.parameterAsEnumString(parameters, "ABRANGENCIA", context)
        # Sigla da UF escolhida
        sigla = self.parameterAsEnumString(parameters, "UF", context)
        # Código da UF (ex.: "53")
        cod_uf = CODIGO_POR_SIGLA[sigla]
        # Texto digitado no campo dos municípios
        texto_municipios = self.parameterAsString(parameters, "MUNICIPIOS", context)
        # Caminho do arquivo de saída (temporário já vem resolvido com a extensão do provedor)
        saida = self.parameterAsOutputLayer(parameters, "OUTPUT", context)

        # Bloco protegido: erros viram QgsProcessingException (ou fim silencioso se cancelado)
        try:
            # Códigos de espécie (None = sem filtro)
            especies = codigos_filtro(self.parameterAsEnums(parameters, "ESPECIES", context), ESPECIES)
            # Códigos de nível (None = sem filtro)
            niveis = codigos_filtro(self.parameterAsEnums(parameters, "NIVEIS", context), NIVEIS_GEOCODIFICACAO)
            # A saída precisa ser um arquivo .gpkg (recusa URIs como "ogr:dbname=...")
            if not saida.lower().endswith(".gpkg"):
                # Explica como escolher a saída
                raise ValueError(f"A saída deve ser um arquivo .gpkg (use 'Salvar em arquivo…'): {saida}")
            # Só a escolha explícita "UF inteira" baixa a UF (nunca inferir)
            if abrangencia == UF_INTEIRA:
                # Sem lista de municípios
                codigos = None
                # Códigos preenchidos são ignorados, com aviso
                if texto_municipios.strip():
                    # Explica que os códigos não são usados
                    feedback.pushWarning(
                        # Mensagem com o texto ignorado
                        f"Abrangência 'UF inteira': os códigos de município '{texto_municipios}' foram ignorados."
                    )
            # Município: lê e valida os códigos antes de qualquer acesso à rede
            else:
                # Lista de códigos validados, sem repetir (vazia = erro)
                codigos = ler_municipios(texto_municipios, cod_uf)

            # Aviso de substituição da saída existente (só aqui, no início)
            if os.path.exists(saida):
                # O GeoPackage é apagado e recriado
                feedback.pushWarning(f"O arquivo de saída já existe e será substituído por inteiro: {saida}")
            # Zips a processar e nome da camada
            alvos, nome_camada = self._alvos(cod_uf, sigla, codigos, feedback)
            # Aviso de tamanho real (soma dos zips) e tempo estimado
            self._avisar_tamanho([url for url, _ in alvos], codigos is None, feedback)
            # Baixa e converte todos na mesma camada (None = cancelado)
            totais = self._converter_todos(alvos, saida, niveis, especies, nome_camada, feedback)
        # Erros de validação e do core
        except (RuntimeError, ValueError) as erro:
            # Se foi cancelamento, encerra sem resultado (o Processing já informa o cancelamento)
            if feedback.isCanceled():
                # Sem resultado
                return {}
            # Erro mostrado pelo Processing, preservando a causa
            raise QgsProcessingException(str(erro)) from erro
        # Cancelado entre fases
        if totais is None:
            # Sem resultado
            return {}

        # Resumo de todos os arquivos
        feedback.pushInfo(
            # Quantidade de arquivos e linhas lidas
            f"Total: {len(alvos)} arquivo(s), {_inteiro(totais['lidos'])} linhas lidas, "
            # Gravadas e sem coordenada
            f"{_inteiro(totais['gravados'])} gravadas, {_inteiro(totais['sem_geometria'])} sem coordenada."
        )
        # Camada vazia com vários arquivos (com um só, o converter_zip já avisou)
        if totais["gravados"] == 0 and len(alvos) > 1:
            # Aviso no log
            feedback.pushWarning("Nenhuma feição atendeu aos filtros; a camada está vazia.")
        # Caminho do GeoPackage gerado (o Processing carrega a camada no fim)
        return {"OUTPUT": saida}

    # Devolve ([(url do zip, descrição)], nome da camada); codigos=None significa UF inteira
    def _alvos(self, cod_uf, sigla, codigos, feedback):
        # UF inteira: um único zip, o da UF
        if codigos is None:
            # URL do zip da UF e nome da camada (ex.: cnefe_53_DF)
            return [(url_zip_uf(cod_uf, sigla), f"UF inteira {sigla}")], f"cnefe_{cod_uf}_{sigla}"
        # Lista os municípios da UF UMA vez, indexados pelo código
        por_codigo = {m["codigo"]: m for m in listar_municipios(cod_uf, sigla, feedback)}
        # Códigos no formato certo, mas sem arquivo no IBGE
        faltando = [c for c in codigos if c not in por_codigo]
        # Confere todos antes do primeiro download
        if faltando:
            # Lista todos os não encontrados de uma vez
            raise RuntimeError(
                # Mensagem com a UF e os códigos
                f"Município(s) não encontrado(s) na listagem do IBGE para a UF {sigla}: {', '.join(faltando)}."
            )
        # URL e descrição de cada município, na ordem digitada
        alvos = [(por_codigo[c]["url"], f"município {c} – {por_codigo[c]['nome']}") for c in codigos]
        # Um município: cnefe_<SIGLA>_<nome do município>
        if len(codigos) == 1:
            # Nome da camada (ex.: cnefe_GO_abadia_de_goias)
            return alvos, f"cnefe_{sigla}_{nome_para_camada(por_codigo[codigos[0]]['nome'])}"
        # Vários municípios: cnefe_<SIGLA>_<n>mun (ex.: cnefe_GO_3mun)
        return alvos, f"cnefe_{sigla}_{len(codigos)}mun"

    # Baixa e converte cada zip na mesma camada; devolve os totais ou None se cancelado
    def _converter_todos(self, alvos, saida, niveis, especies, nome_camada, feedback):
        # Barra única com 2 etapas por arquivo: download e conversão
        multi = QgsProcessingMultiStepFeedback(2 * len(alvos), feedback)
        # Totais somados de todos os arquivos
        totais = {"lidos": 0, "gravados": 0, "sem_geometria": 0, "sem_legenda": Counter()}
        # Marca se esta execução já começou a gravar a saída
        criou_saida = False
        # Bloco protegido: qualquer erro apaga a saída (tudo ou nada)
        try:
            # Percorre os arquivos na ordem
            for i, (url, descricao) in enumerate(alvos):
                # Informa qual arquivo está sendo processado
                multi.pushInfo(f"Arquivo {i + 1} de {len(alvos)}: {descricao}")
                # Cancelado antes deste arquivo
                if multi.isCanceled():
                    # Sai do laço
                    break
                # Etapa de download deste arquivo
                _iniciar_etapa(multi, 2 * i)
                # Baixa o zip (ou usa o cache)
                caminho_zip = baixar_zip(url, multi)
                # Cancelado entre o download e a conversão
                if multi.isCanceled():
                    # Sai do laço
                    break
                # Etapa de conversão deste arquivo
                _iniciar_etapa(multi, 2 * i + 1)
                # A partir daqui a saída é desta execução
                criou_saida = True
                # O 1º cria a camada; os seguintes acrescentam
                resumo = converter_zip(caminho_zip, saida, niveis, especies, nome_camada, multi,
                                       acrescentar=i > 0)
                # Soma os contadores deste arquivo
                for chave in totais:
                    # Acumula
                    totais[chave] += resumo[chave]
        # Qualquer erro: não entregar resultado parcial
        except Exception:
            # Só apaga se esta execução já gravou na saída
            if criou_saida:
                # Remove o GPKG e auxiliares
                apagar_gpkg(saida)
            # Repassa o erro
            raise
        # Cancelado entre fases: também não entrega resultado parcial
        if multi.isCanceled():
            # Só apaga se esta execução já gravou na saída
            if criou_saida:
                # Remove o GPKG e auxiliares
                apagar_gpkg(saida)
            # Sinaliza o cancelamento
            return None
        # Códigos sem descrição: um aviso por código, somando todos os arquivos
        for aviso in avisos_sem_legenda(totais["sem_legenda"]):
            # Aviso no log
            feedback.pushWarning(aviso)
        # Totais de todos os arquivos
        return totais

    # Escreve no log o tamanho real somado dos zips (HEAD) e a estimativa de tempo
    def _avisar_tamanho(self, urls, uf_inteira, feedback):
        # Tamanho em bytes de cada zip (None se o servidor não informou)
        tamanhos = [tamanho_remoto(url, feedback) for url in urls]
        # Só os tamanhos conhecidos
        conhecidos = [t for t in tamanhos if t is not None]
        # Nenhum tamanho conhecido
        if not conhecidos:
            # Segue sem estimativa
            feedback.pushInfo("Tamanho no servidor: desconhecido.")
            # Nada mais a informar
            return
        # Soma dos tamanhos conhecidos
        tamanho = sum(conhecidos)
        # Quantos ficaram sem tamanho
        desconhecidos = len(tamanhos) - len(conhecidos)
        # Observação sobre os desconhecidos (vazia se todos foram informados)
        ressalva = f" (tamanho desconhecido para {desconhecidos} arquivo(s))" if desconhecidos else ""
        # Duração estimada da conversão, em segundos ou minutos (ex.: "~45 s", "~3 min")
        duracao = formatar_duracao(estimar_segundos(tamanho))
        # Texto do aviso
        texto = (
            # Tamanho real somado
            f"Tamanho total no servidor ({len(urls)} zip(s)): {_decimal(tamanho / BYTES_POR_MB)} MB{ressalva}. "
            # Estimativa
            f"Tempo de conversão – estimativa aproximada: {duracao} "
            # Ressalvas
            "(filtros seletivos tendem a ser mais rápidos; não inclui o download)."
        )
        # UF inteira: destaca como aviso
        if uf_inteira:
            # Aviso em destaque no log
            feedback.pushWarning(texto)
        # Município: informação comum
        else:
            # Mensagem comum no log
            feedback.pushInfo(texto)
