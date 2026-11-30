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

# Importa a classe de enums do QGIS e a aplicação (para ícones do tema)
from qgis.core import Qgis, QgsApplication

# Provedor de Processing do plugin
from .processamento.provedor import ProvedorCnefe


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
        # Nome do submenu dentro do menu Complementos
        self.nome_menu = "&Dados CNEFE"

    # Chamado pelo QGIS ao ativar o plugin: monta a interface
    def initGui(self):
        # Cria o provedor de Processing
        self.provedor = ProvedorCnefe()
        # Registra o provedor na Caixa de Ferramentas
        QgsApplication.processingRegistry().addProvider(self.provedor)
        # Usa um ícone nativo do tema do QGIS (sem arquivo de ícone próprio por enquanto)
        icone = QgsApplication.getThemeIcon("/mActionAddOgrLayer.svg")
        # Cria a ação com ícone, texto e a janela principal como pai
        self.acao = QAction(icone, "Dados CNEFE", self.iface.mainWindow())
        # Liga o clique da ação ao método run
        self.acao.triggered.connect(self.run)
        # Adiciona a ação na barra de ferramentas de Complementos
        self.iface.addToolBarIcon(self.acao)
        # Adiciona a ação no menu Complementos, dentro do submenu do plugin
        self.iface.addPluginToMenu(self.nome_menu, self.acao)

    # Chamado pelo QGIS ao desativar o plugin: desfaz o que o initGui fez
    def unload(self):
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
        # Mostra uma mensagem de sucesso na barra de mensagens do QGIS por 5 segundos
        self.iface.messageBar().pushMessage(
            # Título da mensagem
            "Dados CNEFE",
            # Texto da mensagem
            "Plugin funcionando",
            # Nível Success com enum totalmente qualificado (vale em 3.28 e 4.x)
            level=Qgis.MessageLevel.Success,
            # Tempo em segundos até a mensagem sumir
            duration=5,
        )
