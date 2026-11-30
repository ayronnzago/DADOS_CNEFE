# -*- coding: utf-8 -*-
# Provedor de Processing "Dados CNEFE": agrupa os algoritmos do plugin na Caixa de Ferramentas

# Aplicação (ícones do tema) e classe base de provedor
from qgis.core import QgsApplication, QgsProcessingProvider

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
        # Ícone nativo do tema do QGIS
        return QgsApplication.getThemeIcon("/mActionAddOgrLayer.svg")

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
