# -*- coding: utf-8 -*-
# Classe principal do plugin "Dados CNEFE"

# Tenta importar QAction do local usado no Qt5 (QtWidgets)
try:
    # No Qt5 o QAction fica em QtWidgets
    from qgis.PyQt.QtWidgets import QAction
# Se não existir ali, estamos no Qt6
except ImportError:
    # No Qt6 o QAction foi movido para QtGui
    from qgis.PyQt.QtGui import QAction

# Classe de ícone do Qt, via qgis.PyQt (Qt5 e Qt6)
from qgis.PyQt.QtGui import QIcon
# Importa a aplicação do QGIS (registro do Processing e saída do QGIS)
from qgis.core import QgsApplication

# Caminho do ícone próprio do plugin
from . import CAMINHO_ICONE

# Provedor de Processing do plugin
from .processamento.provedor import ProvedorCnefe
# Janela própria do plugin
from .janela.janela_cnefe import JanelaCnefe


# Classe que o QGIS instancia através do classFactory
class DadosCnefePlugin:
    # Construtor: recebe a interface do QGIS
    def __init__(self, iface):
        # Guarda a interface do QGIS para uso nos outros métodos
        self.iface = iface
        # Referência à ação; só é criada no initGui
        self.acao = None
        # Referência ao provedor de Processing; só é criado no initGui
        self.provedor = None
        # Referência à janela; só é criada no primeiro clique do botão
        self.janela = None
        # Nome do submenu dentro do menu Complementos
        self.nome_menu = "&Dados CNEFE"

    # Chamado pelo QGIS ao ativar o plugin: monta a interface
    def initGui(self):
        # Cria o provedor de Processing
        self.provedor = ProvedorCnefe()
        # Registra o provedor na Caixa de Ferramentas
        QgsApplication.processingRegistry().addProvider(self.provedor)
        # Ícone próprio do plugin, carregado pelo caminho do arquivo
        icone = QIcon(CAMINHO_ICONE)
        # Cria a ação com ícone, texto e a janela principal como pai
        self.acao = QAction(icone, "Dados CNEFE", self.iface.mainWindow())
        # Liga o clique da ação ao método run
        self.acao.triggered.connect(self.run)
        # Adiciona a ação na barra de ferramentas de Complementos
        self.iface.addToolBarIcon(self.acao)
        # Adiciona a ação no menu Complementos, dentro do submenu do plugin
        self.iface.addPluginToMenu(self.nome_menu, self.acao)
        # Ao fechar o QGIS, encerra a janela (cancela listagem e execução)
        QgsApplication.instance().aboutToQuit.connect(self._encerrar_janela)

    # Cancela o que estiver em andamento e destrói a janela, se existir
    def _encerrar_janela(self):
        # Só se a janela foi criada
        if self.janela is not None:
            # Cancela tarefas e fecha a janela
            self.janela.encerrar()
            # Apaga a referência
            self.janela = None

    # Chamado pelo QGIS ao desativar o plugin: desfaz o que o initGui fez
    def unload(self):
        # Desliga a ligação com a saída do QGIS
        try:
            # Remove a conexão feita no initGui
            QgsApplication.instance().aboutToQuit.disconnect(self._encerrar_janela)
        # Já desligada
        except (TypeError, RuntimeError):
            # Ignora
            pass
        # Encerra a janela antes de remover o resto (cancela listagem e execução)
        self._encerrar_janela()
        # Só remove o provedor se ele foi registrado
        if self.provedor is not None:
            # Tira o provedor da Caixa de Ferramentas
            QgsApplication.processingRegistry().removeProvider(self.provedor)
            # Apaga a referência
            self.provedor = None
        # Só tenta remover se a ação foi criada
        if self.acao is not None:
            # Remove a ação do menu Complementos
            self.iface.removePluginMenu(self.nome_menu, self.acao)
            # Remove a ação da barra de ferramentas de Complementos
            self.iface.removeToolBarIcon(self.acao)
            # Agenda a destruição do objeto Qt da ação
            self.acao.deleteLater()
            # Apaga a referência para não manter o objeto vivo
            self.acao = None

    # Executado quando o usuário clica no botão ou no item de menu
    def run(self):
        # Cria a janela só no primeiro clique (uma janela por vez)
        if self.janela is None:
            # Janela principal do QGIS como pai
            self.janela = JanelaCnefe(self.iface.mainWindow())
        # Mostra a janela (não modal)
        self.janela.show()
        # Traz para a frente das outras janelas
        self.janela.raise_()
        # Dá o foco do teclado à janela
        self.janela.activateWindow()
