# -*- coding: utf-8 -*-
# Provedor de Processing "Dados CNEFE": agrupa os algoritmos do plugin na Caixa de Ferramentas

# Classe de ícone do Qt, via qgis.PyQt (Qt5 e Qt6)
from qgis.PyQt.QtGui import QIcon
# Classe base de provedor
from qgis.core import QgsProcessingProvider

# Caminho do ícone próprio do plugin
from .. import CAMINHO_ICONE

# Único algoritmo do provedor
from .algoritmo_baixar import AlgoritmoBaixarEnderecos


# Provedor registrado pelo plugin no initGui
class ProvedorCnefe(QgsProcessingProvider):
    # Identificador interno (prefixo do id dos algoritmos: "dadoscnefe:...")
    def id(self):
        # Texto fixo, sem espaços
        return "dadoscnefe"

    # Nome exibido na Caixa de Ferramentas
    def name(self):
        # Nome de exibição do plugin
        return "Dados CNEFE"

    # Ícone do provedor (o mesmo do botão do plugin)
    def icon(self):
        # Ícone próprio do plugin, carregado pelo caminho do arquivo
        return QIcon(CAMINHO_ICONE)

    # Chamado pelo QGIS para carregar os algoritmos
    def loadAlgorithms(self):
        # Adiciona o algoritmo de download e conversão
        self.addAlgorithm(AlgoritmoBaixarEnderecos())

    # Formatos vetoriais aceitos na saída: só GeoPackage
    def supportedOutputVectorLayerExtensions(self):
        # Lista com a única extensão aceita
        return ["gpkg"]

    # Extensão padrão (vale também para "camada temporária"), ignorando a configuração do usuário
    def defaultVectorFileExtension(self, hasGeometry=True):
        # Sempre GeoPackage
        return "gpkg"
