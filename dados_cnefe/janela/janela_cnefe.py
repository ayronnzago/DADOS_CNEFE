# -*- coding: utf-8 -*-
# Janela própria do plugin: escolhe municípios por nome e executa o algoritmo de Processing

# Caminhos de arquivo
import os
# Fixa argumentos de um callback (número da consulta de tamanho)
from functools import partial

# Leitura dos nomes de camadas de um GeoPackage, com fechamento explícito
from osgeo import ogr

# Enums do Qt, sinais e slots (via qgis.PyQt, compatível com Qt5 e Qt6)
from qgis.PyQt.QtCore import Qt, pyqtSignal, pyqtSlot
# Componentes de interface do Qt
from qgis.PyQt.QtWidgets import (
    # Grupo de botões de opção mutuamente exclusivos
    QButtonGroup,
    # Caixa de marcar
    QCheckBox,
    # Caixa de seleção (lista suspensa)
    QComboBox,
    # Janela de diálogo
    QDialog,
    # Grupo com título e moldura
    QGroupBox,
    # Layout horizontal
    QHBoxLayout,
    # Texto fixo
    QLabel,
    # Campo de texto de uma linha
    QLineEdit,
    # Lista de itens
    QListWidget,
    # Item da lista
    QListWidgetItem,
    # Caixas de mensagem e de pergunta
    QMessageBox,
    # Barra de progresso
    QProgressBar,
    # Botão
    QPushButton,
    # Botão de opção
    QRadioButton,
    # Layout vertical
    QVBoxLayout,
)
# Classes do QGIS
from qgis.core import (
    # Enums gerais (nível de mensagem)
    Qgis,
    # Aplicação (gerenciador de tarefas e registro do Processing)
    QgsApplication,
    # Utilidades de nome de arquivo (garantir extensão)
    QgsFileUtils,
    # Constantes do Processing (saída temporária)
    QgsProcessing,
    # Tarefa que executa um algoritmo de Processing em segundo plano
    QgsProcessingAlgRunnerTask,
    # Contexto de execução do Processing
    QgsProcessingContext,
    # Feedback (progresso, mensagens, cancelamento) do Processing
    QgsProcessingFeedback,
    # Projeto aberto
    QgsProject,
    # Registro de provedores (subcamadas de um arquivo)
    QgsProviderRegistry,
    # Tarefa em segundo plano
    QgsTask,
    # Camada vetorial
    QgsVectorLayer,
)
# Campo de arquivo do QGIS (com botão "...")
from qgis.gui import QgsFileWidget
# Interface do QGIS (barra de mensagens)
from qgis.utils import iface
# Classe de ícone do Qt, via qgis.PyQt (Qt5 e Qt6)
from qgis.PyQt.QtGui import QIcon

# Caminho do ícone próprio do plugin
from .. import CAMINHO_ICONE

# Lista das UFs, códigos dos filtros e URL do zip da UF
from ..core.constantes import UFS, ESPECIES, NIVEIS_GEOCODIFICACAO, url_zip_uf
# Listagem dos municípios da UF e chave de comparação sem acento
from ..core.listagem import listar_municipios, chave_sem_acento
# Tamanho do zip no servidor (HEAD)
from ..core.download import tamanho_remoto, BYTES_POR_MB
# Estimativa de tempo e camadas que seriam apagadas (funções puras)
from ..core.validacao import estimar_segundos, formatar_duracao, camadas_a_apagar
# Textos das opções de abrangência e códigos das UFs, do algoritmo (não repetir)
from ..processamento.algoritmo_baixar import MUNICIPIO, UF_INTEIRA, CODIGO_POR_SIGLA

# Texto do primeiro item da caixa de UF (sem UF escolhida)
ESCOLHA_UF = "Escolha a UF"
# Texto mostrado dentro do campo de saída quando está vazio
TEXTO_TEMPORARIA = "[Salvar em camada temporária]"
# Identificador do algoritmo executado pela janela
ID_ALGORITMO = "dadoscnefe:baixar_enderecos"
# Tempo máximo (ms) de espera pelo fim de uma execução cancelada ao encerrar a janela
ESPERA_ENCERRAR_MS = 15000
# Execuções que não terminaram a tempo no encerramento (tarefa, contexto, feedback mantidos vivos)
_EXECUCOES_PENDENTES = []


# Feedback que roda NA THREAD DO ALGORITMO: nunca toca em widgets, só emite sinais
class FeedbackJanela(QgsProcessingFeedback):
    # Mensagem do log (informação ou aviso)
    mensagem = pyqtSignal(str)
    # Mensagem de erro
    erro = pyqtSignal(str)

    # Mensagem informativa do algoritmo
    def pushInfo(self, info):
        # Avisa a janela (entregue na thread principal)
        self.mensagem.emit(info)
        # Mantém o comportamento padrão (log do QGIS)
        super().pushInfo(info)

    # Aviso do algoritmo
    def pushWarning(self, warning):
        # Avisa a janela (entregue na thread principal)
        self.mensagem.emit(warning)
        # Mantém o comportamento padrão (log do QGIS)
        super().pushWarning(warning)

    # Erro do algoritmo
    def reportError(self, error, fatalError=False):
        # Avisa a janela (entregue na thread principal)
        self.erro.emit(error)
        # Mantém o comportamento padrão (log do QGIS)
        super().reportError(error, fatalError)


# Roda NA THREAD DA TAREFA: lista os municípios sem tocar em widgets
def _listar_em_segundo_plano(tarefa, cod_uf, sigla):
    # Tenta listar os municípios da UF pela rede
    try:
        # Lista de {"codigo", "nome", "url"} ordenada por nome
        return {"lista": listar_municipios(cod_uf, sigla), "erro": None}
    # Qualquer falha (rede, servidor) volta como texto para a janela
    except Exception as erro:
        # A janela mostra o erro e o botão "Tentar de novo"
        return {"lista": None, "erro": str(erro)}


# Roda NA THREAD DA TAREFA: tamanho do zip em bytes, ou None se não der para saber
def _tamanho_em_segundo_plano(tarefa, url):
    # Tenta consultar o servidor
    try:
        # HEAD pela pilha de rede do QGIS
        return tamanho_remoto(url)
    # Qualquer falha: tamanho desconhecido
    except Exception:
        # A pergunta mostra "desconhecido"
        return None


# Nomes das camadas de um GeoPackage, ou None se não der para ler
def _nomes_camadas(caminho):
    # Tenta abrir só para leitura (funciona com exceções do OGR ligadas ou não)
    try:
        # Abre o arquivo (None se falhar com exceções desligadas)
        dados = ogr.Open(caminho.replace("\\", "/"))
    # Falha com exceções ligadas por outro código
    except Exception:
        # Não foi possível ler
        return None
    # Não abriu
    if dados is None:
        # Não foi possível ler
        return None
    # Nomes de todas as camadas
    nomes = [dados.GetLayer(i).GetName() for i in range(dados.GetLayerCount())]
    # Fecha o arquivo já (não deixar o GPKG preso)
    dados = None
    # Devolve os nomes
    return nomes


# Janela não modal do plugin
class JanelaCnefe(QDialog):
    # Monta a janela e liga os sinais dos campos
    def __init__(self, parent=None):
        # Inicializa o QDialog com a janela pai
        super().__init__(parent)
        # Título da janela
        self.setWindowTitle("Dados CNEFE")
        # Ícone da janela (o mesmo do botão do plugin)
        self.setWindowIcon(QIcon(CAMINHO_ICONE))
        # Não modal: o QGIS continua usável com a janela aberta
        self.setModal(False)
        # Indica se há uma execução em andamento
        self._executando = False
        # Indica que a janela foi encerrada (callbacks atrasados não fazem nada)
        self._encerrada = False
        # Municípios já carregados, por sigla (vale enquanto o plugin estiver carregado)
        self._cache_municipios = {}
        # Tarefas de listagem em andamento, por sigla (referências vivas até terminarem)
        self._tarefas_listagem = {}
        # Sigla da UF cujos municípios estão na lista agora (None = lista vazia)
        self._sigla_exibida = None
        # Tarefa, contexto e feedback da execução (vivos até a próxima execução ou o encerramento)
        self._tarefa = None
        # Contexto do Processing da execução
        self._contexto = None
        # Feedback da execução
        self._feedback = None
        # Última mensagem de erro recebida do algoritmo
        self._ultimo_erro = ""
        # A execução atual usa saída temporária
        self._saida_temporaria = False
        # Caminho de saída da execução atual ("" = temporária)
        self._caminho_atual = ""
        # O arquivo de saída já existia antes da execução atual
        self._saida_existia = False
        # Tarefa da consulta de tamanho (UF inteira), viva até terminar
        self._tarefa_tamanho = None
        # Número da consulta de tamanho atual (descarta respostas antigas)
        self._consulta_numero = 0
        # Layout principal, vertical
        layout = QVBoxLayout(self)
        # Linha da abrangência
        layout.addLayout(self._criar_abrangencia())
        # Linha da UF
        layout.addLayout(self._criar_uf())
        # Grupo dos municípios
        layout.addWidget(self._criar_municipios())
        # Grupos dos filtros, lado a lado
        layout.addLayout(self._criar_filtros())
        # Linha da saída
        layout.addLayout(self._criar_saida())
        # Status, barra e botões
        layout.addLayout(self._criar_rodape())
        # Calcula o estado inicial dos controles
        self._atualizar_estado()

    # Cria os botões de opção da abrangência (nenhum marcado ao abrir)
    def _criar_abrangencia(self):
        # Linha horizontal
        linha = QHBoxLayout()
        # Rótulo
        linha.addWidget(QLabel("Abrangência:"))
        # Opção "Município"
        self._radio_municipio = QRadioButton(MUNICIPIO)
        # Opção "UF inteira"
        self._radio_uf = QRadioButton(UF_INTEIRA)
        # Grupo para que só uma fique marcada
        self._grupo_abrangencia = QButtonGroup(self)
        # Percorre as duas opções
        for radio in (self._radio_municipio, self._radio_uf):
            # Inclui no grupo
            self._grupo_abrangencia.addButton(radio)
            # Inclui na linha
            linha.addWidget(radio)
            # Toda mudança recalcula o estado da janela
            radio.toggled.connect(self._atualizar_estado)
        # Ao escolher "Município", carrega a lista da UF (se preciso)
        self._radio_municipio.toggled.connect(self._carregar_municipios)
        # Empurra as opções para a esquerda
        linha.addStretch()
        # Devolve a linha montada
        return linha

    # Cria a caixa de UF com as siglas em ordem alfabética
    def _criar_uf(self):
        # Linha horizontal
        linha = QHBoxLayout()
        # Rótulo
        linha.addWidget(QLabel("UF:"))
        # Caixa de seleção
        self._combo_uf = QComboBox()
        # Primeiro item: nenhuma UF escolhida
        self._combo_uf.addItem(ESCOLHA_UF)
        # Siglas em ordem alfabética (a lista UFS não muda)
        self._combo_uf.addItems(sorted(sigla for _, sigla, _ in UFS))
        # Trocar de UF limpa a lista e carrega a nova (antes de recalcular o estado)
        self._combo_uf.currentIndexChanged.connect(self._ao_mudar_uf)
        # Toda mudança recalcula o estado da janela
        self._combo_uf.currentIndexChanged.connect(self._atualizar_estado)
        # Inclui na linha
        linha.addWidget(self._combo_uf)
        # Empurra para a esquerda
        linha.addStretch()
        # Devolve a linha montada
        return linha

    # Cria o grupo dos municípios: busca, marcar/desmarcar, contador, lista e mensagem
    def _criar_municipios(self):
        # Grupo com título
        grupo = QGroupBox("Municípios")
        # Layout vertical do grupo
        layout = QVBoxLayout(grupo)
        # Campo de busca
        self._busca = QLineEdit()
        # Texto de ajuda dentro do campo
        self._busca.setPlaceholderText("Buscar município")
        # Cada tecla refaz o filtro da lista
        self._busca.textChanged.connect(self._filtrar)
        # Inclui no grupo
        layout.addWidget(self._busca)
        # Linha dos botões de marcação e do contador
        linha = QHBoxLayout()
        # Botão "Marcar todos"
        self._botao_marcar = QPushButton("Marcar todos")
        # Botão "Desmarcar todos"
        self._botao_desmarcar = QPushButton("Desmarcar todos")
        # Marcar todos age só nos itens visíveis
        self._botao_marcar.clicked.connect(lambda: self._marcar_visiveis(Qt.CheckState.Checked))
        # Desmarcar todos age só nos itens visíveis
        self._botao_desmarcar.clicked.connect(lambda: self._marcar_visiveis(Qt.CheckState.Unchecked))
        # Contador "N de M marcados"
        self._contador = QLabel("")
        # Inclui o botão de marcar
        linha.addWidget(self._botao_marcar)
        # Inclui o botão de desmarcar
        linha.addWidget(self._botao_desmarcar)
        # Espaço até o contador
        linha.addStretch()
        # Inclui o contador
        linha.addWidget(self._contador)
        # Inclui a linha no grupo
        layout.addLayout(linha)
        # Lista dos municípios
        self._lista = QListWidget()
        # Marcar ou desmarcar um item atualiza contador e estado
        self._lista.itemChanged.connect(self._ao_mudar_item)
        # Inclui no grupo
        layout.addWidget(self._lista)
        # Mensagem da lista (escolha a UF, carregando, erro)
        self._mensagem_lista = QLabel(ESCOLHA_UF)
        # Inclui no grupo
        layout.addWidget(self._mensagem_lista)
        # Botão para repetir a listagem depois de uma falha
        self._botao_tentar = QPushButton("Tentar de novo")
        # Só aparece depois de uma falha
        self._botao_tentar.setVisible(False)
        # Repete a listagem da UF escolhida
        self._botao_tentar.clicked.connect(self._carregar_municipios)
        # Inclui no grupo
        layout.addWidget(self._botao_tentar)
        # Devolve o grupo montado
        return grupo

    # Cria um grupo de caixas de marcar (todas marcadas) para um dicionário de filtro
    def _criar_grupo_filtro(self, titulo, dicionario):
        # Grupo com título
        grupo = QGroupBox(titulo)
        # Layout vertical do grupo
        layout = QVBoxLayout(grupo)
        # Caixas na ordem das chaves do dicionário
        caixas = []
        # Percorre os códigos do filtro
        for codigo, descricao in dicionario.items():
            # Caixa com o rótulo "código – descrição"
            caixa = QCheckBox(f"{codigo} – {descricao}")
            # Todas marcadas ao abrir (sem filtro)
            caixa.setChecked(True)
            # Toda mudança recalcula o estado da janela
            caixa.toggled.connect(self._atualizar_estado)
            # Inclui no grupo
            layout.addWidget(caixa)
            # Guarda na lista
            caixas.append(caixa)
        # Devolve o grupo e as caixas
        return grupo, caixas

    # Cria os dois grupos de filtros lado a lado
    def _criar_filtros(self):
        # Linha horizontal
        linha = QHBoxLayout()
        # Grupo das espécies
        grupo_especies, self._caixas_especies = self._criar_grupo_filtro("Espécies de endereço", ESPECIES)
        # Grupo dos níveis
        grupo_niveis, self._caixas_niveis = self._criar_grupo_filtro(
            # Título do grupo
            "Níveis de geocodificação",
            # Dicionário dos níveis
            NIVEIS_GEOCODIFICACAO,
        )
        # Inclui o grupo das espécies
        linha.addWidget(grupo_especies)
        # Inclui o grupo dos níveis
        linha.addWidget(grupo_niveis)
        # Devolve a linha montada
        return linha

    # Cria o campo do arquivo de saída (.gpkg; vazio = camada temporária)
    def _criar_saida(self):
        # Linha horizontal
        linha = QHBoxLayout()
        # Rótulo
        linha.addWidget(QLabel("Saída:"))
        # Campo de arquivo do QGIS
        self._saida = QgsFileWidget()
        # Modo "salvar arquivo" (pede confirmação ao escolher arquivo existente)
        self._saida.setStorageMode(QgsFileWidget.StorageMode.SaveFile)
        # Só GeoPackage
        self._saida.setFilter("GeoPackage (*.gpkg)")
        # Texto mostrado quando o campo está vazio
        self._saida.lineEdit().setPlaceholderText(TEXTO_TEMPORARIA)
        # Inclui na linha
        linha.addWidget(self._saida)
        # Devolve a linha montada
        return linha

    # Cria o rodapé: status, barra de progresso e botões
    def _criar_rodape(self):
        # Layout vertical
        layout = QVBoxLayout()
        # Linha de status (última mensagem)
        self._status = QLabel("")
        # Inclui o status
        layout.addWidget(self._status)
        # Barra de progresso de 0 a 100
        self._barra = QProgressBar()
        # Intervalo da barra
        self._barra.setRange(0, 100)
        # Começa zerada
        self._barra.setValue(0)
        # Inclui a barra
        layout.addWidget(self._barra)
        # Linha dos botões
        linha = QHBoxLayout()
        # Empurra os botões para a direita
        linha.addStretch()
        # Botão Executar
        self._botao_executar = QPushButton("Executar")
        # Botão Cancelar
        self._botao_cancelar = QPushButton("Cancelar")
        # Botão Fechar
        self._botao_fechar = QPushButton("Fechar")
        # Executar inicia a execução
        self._botao_executar.clicked.connect(self._ao_clicar_executar)
        # Cancelar pede o cancelamento da execução
        self._botao_cancelar.clicked.connect(self._cancelar)
        # Fechar fecha (esconde) a janela
        self._botao_fechar.clicked.connect(self.close)
        # Percorre os três botões
        for botao in (self._botao_executar, self._botao_cancelar, self._botao_fechar):
            # Inclui na linha
            linha.addWidget(botao)
        # Inclui a linha dos botões
        layout.addLayout(linha)
        # Devolve o rodapé montado
        return layout

    # Sigla da UF escolhida, ou None se nenhuma
    def _sigla(self):
        # O índice 0 é "Escolha a UF"
        if self._combo_uf.currentIndex() <= 0:
            # Nenhuma UF escolhida
            return None
        # Texto do item é a sigla
        return self._combo_uf.currentText()

    # Códigos IBGE dos municípios marcados, na ordem da lista
    def _codigos_marcados(self):
        # Lista de códigos
        codigos = []
        # Percorre os itens da lista
        for i in range(self._lista.count()):
            # Item atual
            item = self._lista.item(i)
            # Só os marcados
            if item.checkState() == Qt.CheckState.Checked:
                # Código guardado dentro do item
                codigos.append(item.data(Qt.ItemDataRole.UserRole))
        # Devolve os códigos
        return codigos

    # Recalcula o que fica ativo, conforme as escolhas e a execução em andamento
    def _atualizar_estado(self, *args):
        # Campos livres só quando nada está em execução
        livre = not self._executando
        # Abrangência "UF inteira" escolhida
        uf_inteira = self._radio_uf.isChecked()
        # Abrangência "Município" escolhida
        municipio = self._radio_municipio.isChecked()
        # Campos gerais
        gerais = [self._radio_municipio, self._radio_uf, self._combo_uf, self._saida]
        # Percorre os campos gerais e os filtros
        for widget in gerais + self._caixas_especies + self._caixas_niveis:
            # Ativo só sem execução
            widget.setEnabled(livre)
        # Controles da lista só valem para abrangência Município
        lista_ativa = livre and not uf_inteira
        # Percorre os controles da lista
        for widget in (self._busca, self._botao_marcar, self._botao_desmarcar, self._lista, self._botao_tentar):
            # Ativo conforme a abrangência
            widget.setEnabled(lista_ativa)
        # Há escolha suficiente de municípios (UF inteira não precisa)
        tem_alvo = uf_inteira or (municipio and len(self._codigos_marcados()) > 0)
        # Ao menos uma espécie marcada
        tem_especie = any(caixa.isChecked() for caixa in self._caixas_especies)
        # Ao menos um nível marcado
        tem_nivel = any(caixa.isChecked() for caixa in self._caixas_niveis)
        # Executar só com tudo escolhido e sem execução em andamento
        self._botao_executar.setEnabled(livre and self._sigla() is not None and tem_alvo and tem_especie and tem_nivel)
        # Cancelar só durante a execução
        self._botao_cancelar.setEnabled(self._executando)

    # Troca de UF: as marcações eram de outra UF, então a lista é limpa
    def _ao_mudar_uf(self, *args):
        # Esvazia a lista (texto conforme haja UF escolhida)
        self._limpar_lista(ESCOLHA_UF if self._sigla() is None else "")
        # Carrega a lista da nova UF, se a abrangência for Município
        self._carregar_municipios()

    # Esvazia a lista e mostra uma mensagem no lugar
    def _limpar_lista(self, mensagem):
        # Remove todos os itens
        self._lista.clear()
        # Nenhuma UF exibida
        self._sigla_exibida = None
        # Mensagem no lugar da lista
        self._mensagem_lista.setText(mensagem)
        # Esconde o "Tentar de novo"
        self._botao_tentar.setVisible(False)
        # Atualiza o contador
        self._atualizar_contador()

    # Carrega a lista da UF escolhida: do cache ou por uma tarefa em segundo plano
    def _carregar_municipios(self, *args):
        # Sigla escolhida
        sigla = self._sigla()
        # Sem UF, sem Município marcado ou lista já exibida: nada a fazer
        if sigla is None or not self._radio_municipio.isChecked() or sigla == self._sigla_exibida:
            # Sai sem mudar a lista
            return
        # Já carregada antes: preenche na hora
        if sigla in self._cache_municipios:
            # Preenche a partir do cache
            self._preencher_lista(sigla)
            # Nada mais a fazer
            return
        # Avisa que está carregando
        self._mensagem_lista.setText(f"Carregando municípios de {sigla}…")
        # Esconde o "Tentar de novo"
        self._botao_tentar.setVisible(False)
        # Já há uma tarefa para esta UF: espera por ela
        if sigla in self._tarefas_listagem:
            # Não cria outra
            return
        # Cria a tarefa em segundo plano que lista os municípios
        tarefa = QgsTask.fromFunction(
            # Descrição exibida no gerenciador de tarefas do QGIS
            f"Dados CNEFE: listar municípios de {sigla}",
            # Função executada fora da thread principal
            _listar_em_segundo_plano,
            # Código da UF
            CODIGO_POR_SIGLA[sigla],
            # Sigla da UF
            sigla,
            # Chamado na thread principal quando a tarefa termina, já sabendo a UF
            on_finished=partial(self._ao_listar, sigla),
        )
        # Guarda a referência até a tarefa terminar
        self._tarefas_listagem[sigla] = tarefa
        # Entrega ao gerenciador de tarefas do QGIS
        QgsApplication.taskManager().addTask(tarefa)

    # Fim da tarefa de listagem (thread principal)
    def _ao_listar(self, sigla, excecao, resultado=None):
        # Janela já encerrada: ignora
        if self._encerrada:
            # Nada a fazer
            return
        # A tarefa terminou (com ou sem sucesso): libera a referência, permitindo "Tentar de novo"
        self._tarefas_listagem.pop(sigla, None)
        # Tarefa cancelada ou com falha fora da função (sem resultado)
        if resultado is None:
            # Só mostra se ainda for a UF escolhida
            if sigla == self._sigla():
                # Mensagem de erro e "Tentar de novo"
                self._mostrar_erro_lista(sigla, str(excecao) if excecao else "a tarefa foi cancelada")
            # Nada mais a fazer
            return
        # Falha na listagem
        if resultado["erro"] is not None:
            # Só mostra se ainda for a UF escolhida
            if sigla == self._sigla():
                # Mensagem de erro e "Tentar de novo"
                self._mostrar_erro_lista(sigla, resultado["erro"])
            # Nada mais a fazer
            return
        # Guarda no cache
        self._cache_municipios[sigla] = resultado["lista"]
        # Resultado velho (o usuário trocou de UF): só fica no cache
        if sigla != self._sigla():
            # Não mexe na lista
            return
        # Preenche se a abrangência ainda for Município
        self._carregar_municipios()

    # Mostra a falha da listagem no lugar da lista
    def _mostrar_erro_lista(self, sigla, mensagem):
        # Texto do erro
        self._mensagem_lista.setText(f"Não foi possível carregar os municípios de {sigla}: {mensagem}")
        # Mostra o "Tentar de novo"
        self._botao_tentar.setVisible(True)

    # Preenche a lista com os municípios da UF (só nomes; código guardado no item)
    def _preencher_lista(self, sigla):
        # Evita milhares de sinais itemChanged durante o preenchimento
        self._lista.blockSignals(True)
        # Remove os itens anteriores
        self._lista.clear()
        # Percorre os municípios (já em ordem alfabética, ignorando acentos)
        for municipio in self._cache_municipios[sigla]:
            # Item com o nome do município
            item = QListWidgetItem(municipio["nome"])
            # Código IBGE guardado dentro do item (nunca exibido)
            item.setData(Qt.ItemDataRole.UserRole, municipio["codigo"])
            # Item marcável
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            # Começa desmarcado
            item.setCheckState(Qt.CheckState.Unchecked)
            # Inclui na lista
            self._lista.addItem(item)
        # Volta a emitir sinais
        self._lista.blockSignals(False)
        # Guarda a UF exibida
        self._sigla_exibida = sigla
        # Sem mensagem no lugar da lista
        self._mensagem_lista.setText("")
        # Esconde o "Tentar de novo"
        self._botao_tentar.setVisible(False)
        # Aplica a busca que já estiver digitada
        self._filtrar()
        # Atualiza contador e estado
        self._ao_mudar_item()

    # Esconde os itens cujo nome não contém o texto da busca (sem acento, sem maiúsculas)
    def _filtrar(self, *args):
        # Texto da busca normalizado
        termo = chave_sem_acento(self._busca.text())
        # Percorre os itens da lista
        for i in range(self._lista.count()):
            # Item atual
            item = self._lista.item(i)
            # Esconde se o nome não contém o termo
            item.setHidden(termo not in chave_sem_acento(item.text()))

    # Marca ou desmarca só os itens visíveis
    def _marcar_visiveis(self, estado):
        # Evita um sinal itemChanged por item
        self._lista.blockSignals(True)
        # Percorre os itens da lista
        for i in range(self._lista.count()):
            # Item atual
            item = self._lista.item(i)
            # Só os não escondidos pela busca
            if not item.isHidden():
                # Aplica o estado pedido
                item.setCheckState(estado)
        # Volta a emitir sinais
        self._lista.blockSignals(False)
        # Atualiza contador e estado
        self._ao_mudar_item()

    # Um item foi marcado ou desmarcado
    def _ao_mudar_item(self, *args):
        # Atualiza o contador
        self._atualizar_contador()
        # Recalcula o que fica ativo
        self._atualizar_estado()

    # Mostra "N de M marcados" (vazio se não há lista)
    def _atualizar_contador(self):
        # Total de municípios da UF
        total = self._lista.count()
        # Texto do contador
        self._contador.setText(f"{len(self._codigos_marcados())} de {total} marcados" if total else "")

    # Caminho de saída com ".gpkg" garantido, ou "" se o campo estiver vazio (temporária)
    def _caminho_saida(self):
        # Texto do campo, sem espaços em volta
        caminho = self._saida.filePath().strip()
        # Campo vazio: saída temporária
        if not caminho:
            # Sem caminho
            return ""
        # Acrescenta ".gpkg" se faltar (aceita ".GPKG")
        caminho = QgsFileUtils.ensureFileNameHasExtension(caminho, ["gpkg"])
        # Mostra no campo o caminho que será usado
        self._saida.setFilePath(caminho)
        # Devolve o caminho
        return caminho

    # Monta os parâmetros do algoritmo a partir dos campos
    def _parametros(self, caminho):
        # Abrangência "UF inteira" escolhida
        uf_inteira = self._radio_uf.isChecked()
        # Dicionário de parâmetros do algoritmo
        return {
            # Texto da opção, igual ao do algoritmo
            "ABRANGENCIA": UF_INTEIRA if uf_inteira else MUNICIPIO,
            # Sigla da UF
            "UF": self._sigla(),
            # Códigos dos municípios marcados (vazio em UF inteira)
            "MUNICIPIOS": "" if uf_inteira else ",".join(self._codigos_marcados()),
            # Índices das espécies marcadas, na ordem das chaves de ESPECIES
            "ESPECIES": [i for i, caixa in enumerate(self._caixas_especies) if caixa.isChecked()],
            # Índices dos níveis marcados, na ordem das chaves de NIVEIS_GEOCODIFICACAO
            "NIVEIS": [i for i, caixa in enumerate(self._caixas_niveis) if caixa.isChecked()],
            # Arquivo escolhido ou saída temporária
            "OUTPUT": caminho or QgsProcessing.TEMPORARY_OUTPUT,
        }

    # Clique em Executar: trava, faz as confirmações da §6.1 e executa
    def _ao_clicar_executar(self, *args):
        # Trava a janela antes de tudo (evita execução dupla)
        self._executando = True
        # Aplica a trava nos controles
        self._atualizar_estado()
        # Caminho de saída ("" = temporária)
        caminho = self._caminho_saida()
        # Guarda se a saída é temporária (para os avisos)
        self._saida_temporaria = not caminho
        # Guarda o caminho desta execução
        self._caminho_atual = caminho
        # Guarda se o arquivo de saída já existia antes da execução
        self._saida_existia = bool(caminho) and os.path.exists(caminho)
        # Arquivo carregado no mapa: precisa sair do mapa antes
        if self._saida_existia and not self._liberar_arquivo(caminho):
            # O usuário não quis remover as camadas
            self._destravar()
            # Nada mais a fazer
            return
        # Arquivo existente com camadas de fora do CNEFE: confirmar
        if self._saida_existia and not self._confirmar_substituicao(caminho):
            # O usuário não quis substituir
            self._destravar()
            # Nada mais a fazer
            return
        # UF inteira: consulta o tamanho e pergunta antes
        if self._radio_uf.isChecked():
            # A execução começa na resposta da pergunta
            self._consultar_tamanho()
            # Nada mais a fazer agora
            return
        # Município: executa direto
        self._executar(caminho)

    # Destrava a janela sem executar
    def _destravar(self):
        # Sem execução em andamento
        self._executando = False
        # Limpa o status
        self._status.setText("")
        # Recalcula os controles
        self._atualizar_estado()

    # Pergunta Sim/Não, com "Não" como padrão; devolve True se Sim
    def _perguntar(self, texto):
        # Botões Sim e Não
        botoes = QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        # Mostra a pergunta e espera a resposta
        resposta = QMessageBox.question(self, "Dados CNEFE", texto, botoes, QMessageBox.StandardButton.No)
        # Sim?
        return resposta == QMessageBox.StandardButton.Yes

    # Camadas do projeto cuja fonte é o arquivo indicado
    def _camadas_do_arquivo(self, caminho):
        # Caminho normalizado para comparar (maiúsculas e barras no Windows)
        alvo = os.path.normcase(os.path.abspath(caminho))
        # Camadas encontradas
        camadas = []
        # Percorre as camadas do projeto
        for camada in QgsProject.instance().mapLayers().values():
            # Partes da fonte da camada (o arquivo fica em "path")
            partes = QgsProviderRegistry.instance().decodeUri(camada.providerType(), camada.source())
            # Arquivo da camada (vazio para camadas que não vêm de arquivo)
            origem = partes.get("path") or ""
            # Mesmo arquivo da saída
            if origem and os.path.normcase(os.path.abspath(origem)) == alvo:
                # Guarda a camada
                camadas.append(camada)
        # Devolve as camadas
        return camadas

    # Se o arquivo estiver carregado no mapa, pergunta e remove as camadas; True = pode seguir
    def _liberar_arquivo(self, caminho):
        # Camadas que usam o arquivo
        camadas = self._camadas_do_arquivo(caminho)
        # Nenhuma: pode seguir
        if not camadas:
            # Segue
            return True
        # Nomes das camadas para a pergunta
        nomes = ", ".join(camada.name() for camada in camadas)
        # Pergunta se pode remover do mapa
        if not self._perguntar(
            # Texto da pergunta
            f"O arquivo {caminho} está em uso por estas camadas do mapa: {nomes}.\n\n"
            # Consequência
            "Para substituí-lo, elas precisam ser removidas do mapa. Remover e continuar?"
        ):
            # Não pode seguir
            return False
        # Remove as camadas do projeto
        QgsProject.instance().removeMapLayers([camada.id() for camada in camadas])
        # Pode seguir
        return True

    # Se o arquivo existente tem camadas de fora do CNEFE, pergunta; True = pode seguir
    def _confirmar_substituicao(self, caminho):
        # Nomes das camadas do arquivo (None = não foi possível ler)
        nomes = _nomes_camadas(caminho)
        # Não deu para ler o arquivo
        if nomes is None:
            # Pergunta mesmo assim
            return self._perguntar(
                # Texto da pergunta
                f"Não foi possível ler as camadas do arquivo {caminho}; ele será substituído por inteiro. Continuar?"
            )
        # Camadas que não são do CNEFE
        apagar = camadas_a_apagar(nomes)
        # Só camadas do CNEFE: segue sem perguntar
        if not apagar:
            # Segue
            return True
        # Pergunta listando o que será apagado
        return self._perguntar(
            # Texto da pergunta
            f"O arquivo {caminho} já existe e será substituído por inteiro.\n\n"
            # Camadas perdidas
            f"Estas camadas serão APAGADAS: {', '.join(apagar)}.\n\nContinuar?"
        )

    # Consulta o tamanho do zip da UF em segundo plano (a pergunta vem no fim)
    def _consultar_tamanho(self):
        # Nova consulta: invalida respostas de consultas anteriores
        self._consulta_numero += 1
        # Sigla da UF
        sigla = self._sigla()
        # Informa o usuário
        self._status.setText("Consultando tamanho do arquivo…")
        # Tarefa que faz a HEAD fora da thread principal
        self._tarefa_tamanho = QgsTask.fromFunction(
            # Descrição exibida no gerenciador de tarefas do QGIS
            f"Dados CNEFE: tamanho do zip de {sigla}",
            # Função executada fora da thread principal
            _tamanho_em_segundo_plano,
            # URL do zip da UF
            url_zip_uf(CODIGO_POR_SIGLA[sigla], sigla),
            # Chamado na thread principal, com o número desta consulta
            on_finished=partial(self._ao_obter_tamanho, self._consulta_numero, sigla),
        )
        # Entrega ao gerenciador de tarefas do QGIS
        QgsApplication.taskManager().addTask(self._tarefa_tamanho)

    # Fim da consulta de tamanho: pergunta se executa a UF inteira
    def _ao_obter_tamanho(self, numero, sigla, excecao, tamanho=None):
        # Janela encerrada ou consulta descartada (Cancelar/fechar): ignora
        if self._encerrada or numero != self._consulta_numero:
            # Nada a fazer
            return
        # A consulta terminou: libera a referência
        self._tarefa_tamanho = None
        # Texto do tamanho
        if tamanho is None:
            # Servidor não informou
            texto_tamanho = "Tamanho do arquivo no servidor: desconhecido."
        # Tamanho conhecido
        else:
            # Tamanho do zip em MB, com vírgula decimal
            megabytes = f"{tamanho / BYTES_POR_MB:.1f}".replace(".", ",")
            # MB com vírgula e estimativa de tempo
            texto_tamanho = (
                # Tamanho do zip
                f"Zip de {megabytes} MB. "
                # Estimativa
                f"Tempo de conversão – estimativa aproximada: {formatar_duracao(estimar_segundos(tamanho))} "
                # Ressalvas
                "(não inclui o download; filtros seletivos tendem a ser mais rápidos)."
            )
        # Aviso de saída temporária (vazio se for arquivo)
        aviso = (
            # Texto do aviso
            "\n\nA saída é uma camada temporária: o arquivo será apagado ao fechar o QGIS."
            # Só com saída temporária
            if self._saida_temporaria else ""
        )
        # Pergunta
        if self._perguntar(f"UF inteira: {sigla}.\n\n{texto_tamanho}{aviso}\n\nContinuar?"):
            # Executa
            self._executar(self._caminho_atual)
        # O usuário desistiu
        else:
            # Destrava
            self._destravar()

    # Inicia o algoritmo em segundo plano (a janela já está travada)
    def _executar(self, caminho):
        # Limpa o erro da execução anterior
        self._ultimo_erro = ""
        # Zera a barra
        self._barra.setValue(0)
        # Status inicial
        self._status.setText("Iniciando…")
        # Algoritmo registrado pelo provedor do plugin
        algoritmo = QgsApplication.processingRegistry().algorithmById(ID_ALGORITMO)
        # Provedor não registrado (não deveria acontecer)
        if algoritmo is None:
            # Explica e destrava
            self._falhar(f"Algoritmo {ID_ALGORITMO} não encontrado.")
            # Nada mais a fazer
            return
        # Contexto novo, ligado ao projeto aberto
        self._contexto = QgsProcessingContext()
        # Projeto onde a execução acontece
        self._contexto.setProject(QgsProject.instance())
        # Feedback novo (criado na thread principal)
        self._feedback = FeedbackJanela()
        # Mensagens do log → linha de status (slot roda na thread principal)
        self._feedback.mensagem.connect(self._ao_mensagem)
        # Erros → guardados para a caixa de erro
        self._feedback.erro.connect(self._ao_erro)
        # Progresso (sinal do próprio QgsFeedback) → barra
        self._feedback.progressChanged.connect(self._ao_progresso)
        # Tarefa que executa o algoritmo fora da thread principal
        self._tarefa = QgsProcessingAlgRunnerTask(algoritmo, self._parametros(caminho), self._contexto, self._feedback)
        # Fim da execução (emitido na thread principal)
        self._tarefa.executed.connect(self._ao_terminar)
        # Entrega ao gerenciador de tarefas do QGIS
        QgsApplication.taskManager().addTask(self._tarefa)

    # Recebe uma mensagem do log (thread principal)
    @pyqtSlot(str)
    def _ao_mensagem(self, texto):
        # Mostra a última mensagem na linha de status
        self._status.setText(texto)

    # Recebe o progresso de 0 a 100 (thread principal)
    @pyqtSlot(float)
    def _ao_progresso(self, valor):
        # Atualiza a barra
        self._barra.setValue(int(valor))

    # Recebe uma mensagem de erro (thread principal)
    @pyqtSlot(str)
    def _ao_erro(self, texto):
        # Guarda para mostrar no fim
        self._ultimo_erro = texto

    # Pede o cancelamento: da consulta de tamanho ou da execução em andamento
    def _cancelar(self, *args):
        # Ainda consultando o tamanho (o algoritmo não começou)
        if self._executando and self._tarefa is None:
            # Descarta a resposta que ainda vai chegar
            self._consulta_numero += 1
            # Destrava sem executar
            self._destravar()
            # Nada mais a fazer
            return
        # Execução em andamento
        if self._executando and self._feedback is not None:
            # Sinaliza o cancelamento ao algoritmo
            self._feedback.cancel()
            # Informa o usuário
            self._status.setText("Cancelando…")

    # Fim da execução (thread principal)
    def _ao_terminar(self, sucesso, resultados):
        # A tarefa terminou: libera a referência ao objeto Python da tarefa
        self._tarefa = None
        # Janela já encerrada: nada a mostrar
        if self._encerrada:
            # Nada a fazer
            return
        # Cancelamento primeiro (o algoritmo devolve {} com sucesso ao ser cancelado)
        if self._feedback is not None and self._feedback.isCanceled():
            # Informa o cancelamento
            self._status.setText("Cancelado")
            # Zera a barra
            self._barra.setValue(0)
        # Sucesso com resultado
        elif sucesso and resultados.get("OUTPUT"):
            # Concluído com sucesso: barra cheia (requisito)
            self._barra.setValue(100)
            # Abre a camada no mapa
            self._carregar_camada(resultados["OUTPUT"])
        # Falha
        else:
            # Mensagem do algoritmo (ou genérica)
            mensagem = self._ultimo_erro or "A execução falhou. Veja o log de mensagens do QGIS."
            # O arquivo existia e continua lá: provavelmente está preso por outro programa ou pelo QGIS
            if self._saida_existia and os.path.exists(self._caminho_atual):
                # Sugestão antes da mensagem do algoritmo
                mensagem = (
                    # Explicação
                    f"O arquivo {self._caminho_atual} continua em uso e não pôde ser substituído. "
                    # Sugestão
                    "Escolha outro nome de arquivo ou tente de novo em alguns segundos.\n\n"
                    # Mensagem original
                    + mensagem
                )
            # Mostra o erro e destrava
            self._falhar(mensagem)
            # _falhar já destravou
            return
        # Destrava a janela
        self._executando = False
        # Recalcula os controles
        self._atualizar_estado()

    # Abre o GeoPackage gerado como camada do projeto
    def _carregar_camada(self, caminho):
        # Camadas do arquivo (o GPKG do algoritmo tem uma só)
        nomes = _nomes_camadas(caminho)
        # Nome da camada dentro do GPKG (ex.: cnefe_GO_2mun), ou o nome do arquivo
        nome = nomes[0] if nomes else os.path.splitext(os.path.basename(caminho))[0]
        # Camada vetorial pelo provedor OGR
        camada = QgsVectorLayer(caminho, nome, "ogr")
        # Não abriu
        if not camada.isValid():
            # Informa sem travar a janela
            QMessageBox.critical(self, "Dados CNEFE", f"O arquivo foi gerado, mas não abriu como camada: {caminho}")
            # Status
            self._status.setText("Concluído, mas a camada não abriu")
            # Nada mais a fazer
            return
        # Adiciona ao projeto (aparece no mapa)
        QgsProject.instance().addMapLayer(camada)
        # Quantidade de feições com ponto de milhar
        total = f"{camada.featureCount():,}".replace(",", ".")
        # Status final
        self._status.setText(f"Concluído: {total} feições")
        # Saída temporária: avisa na barra do QGIS (sem sumir sozinha)
        if self._saida_temporaria:
            # Mensagem de aviso
            iface.messageBar().pushMessage(
                # Título
                "Dados CNEFE",
                # Texto do aviso
                f"A camada {nome} está num arquivo temporário e será apagada ao fechar o QGIS. "
                # Sugestão
                "Para guardar: Exportar > Salvar feições como…",
                # Nível de aviso
                level=Qgis.MessageLevel.Warning,
                # 0 = não some sozinha
                duration=0,
            )

    # Mostra um erro e destrava a janela
    def _falhar(self, mensagem):
        # Status
        self._status.setText("Falhou")
        # Barra volta ao estado inicial (requisito)
        self._barra.setValue(0)
        # Destrava a janela
        self._executando = False
        # Recalcula os controles
        self._atualizar_estado()
        # Caixa de erro
        QMessageBox.critical(self, "Dados CNEFE", mensagem)

    # Fechar a janela: durante a execução, pergunta se cancela
    def closeEvent(self, evento):
        # Sem execução (ou janela já encerrada): fecha normalmente
        if self._encerrada or not self._executando:
            # Aceita o fechamento (a janela só se esconde; o plugin guarda a instância)
            evento.accept()
            # Nada mais a fazer
            return
        # Pergunta antes de cancelar
        if self._perguntar("Cancelar a execução em andamento?"):
            # Cancela (consulta de tamanho ou algoritmo)
            self._cancelar()
            # Fecha (esconde) a janela
            evento.accept()
        # O usuário quer continuar
        else:
            # Mantém a janela aberta
            evento.ignore()

    # Encerra a janela (unload do plugin e saída do QGIS): cancela tudo antes de destruir
    def encerrar(self):
        # Callbacks atrasados passam a não fazer nada
        self._encerrada = True
        # Descarta a resposta de uma consulta de tamanho em andamento
        self._consulta_numero += 1
        # Percorre as tarefas de listagem e a de tamanho que ainda existam
        for tarefa in list(self._tarefas_listagem.values()) + [self._tarefa_tamanho]:
            # Pode haver posições vazias
            if tarefa is not None:
                # A tarefa pode já ter sido destruída pelo gerenciador do QGIS
                try:
                    # Pede o cancelamento
                    tarefa.cancel()
                # Objeto C++ já destruído: nada a cancelar
                except RuntimeError:
                    # Ignora
                    pass
        # Execução do algoritmo em andamento
        if self._tarefa is not None and self._feedback is not None:
            # Pede o cancelamento ao algoritmo
            self._feedback.cancel()
            # A tarefa pode ter acabado de ser destruída
            try:
                # Espera o algoritmo parar (download para logo; conversão, no lote seguinte)
                terminou = self._tarefa.waitForFinished(ESPERA_ENCERRAR_MS)
            # Objeto C++ já destruído: terminou
            except RuntimeError:
                # Considera encerrada
                terminou = True
            # Não terminou a tempo
            if not terminou:
                # Mantém vivos os objetos que a tarefa ainda usa
                _EXECUCOES_PENDENTES.append((self._tarefa, self._contexto, self._feedback))
        # Desliga os sinais do feedback desta janela
        self._desligar_feedback()
        # Fecha a janela
        self.close()
        # Agenda a destruição do objeto Qt
        self.deleteLater()

    # Desliga os sinais do feedback ligados à janela
    def _desligar_feedback(self):
        # Sem feedback, nada a desligar
        if self._feedback is None:
            # Nada a fazer
            return
        # Pares (sinal, slot) ligados em _executar
        ligacoes = [
            # Mensagens
            (self._feedback.mensagem, self._ao_mensagem),
            # Erros
            (self._feedback.erro, self._ao_erro),
            # Progresso
            (self._feedback.progressChanged, self._ao_progresso),
        ]
        # Percorre as ligações
        for sinal, slot in ligacoes:
            # Pode já estar desligada
            try:
                # Desliga
                sinal.disconnect(slot)
            # Já desligada
            except (TypeError, RuntimeError):
                # Ignora
                pass
