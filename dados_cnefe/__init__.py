# -*- coding: utf-8 -*-
# Ponto de entrada do plugin "Dados CNEFE" carregado pelo QGIS


# Função que o QGIS chama para criar a instância do plugin
def classFactory(iface):
    # Importa a classe principal só aqui, quando o QGIS realmente carrega o plugin
    from .plugin import DadosCnefePlugin
    # Cria e devolve a instância do plugin, entregando a interface do QGIS
    return DadosCnefePlugin(iface)
