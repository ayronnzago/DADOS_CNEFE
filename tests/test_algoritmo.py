# -*- coding: utf-8 -*-
# Testes de processamento/algoritmo_baixar.py (precisam do QGIS: rodar com "bash tests/rodar.sh")

# Criação dos zips de teste
import zipfile

# Framework de testes
import pytest

# O Python do sistema não tem QGIS: pula o arquivo inteiro
pytest.importorskip("qgis.core")

# Leitura do nome da camada gerada
from osgeo import gdal
# Feedback real do Processing
from qgis.core import QgsProcessingFeedback
# Módulo testado
from dados_cnefe.processamento import algoritmo_baixar


# Feedback que guarda os avisos
class FeedbackAvisos(QgsProcessingFeedback):
    # Começa sem avisos
    def __init__(self):
        # Inicializa a classe do QGIS, sem escrever no log
        super().__init__(False)
        # Avisos recebidos
        self.avisos = []

    # Chamado a cada aviso
    def pushWarning(self, aviso):
        # Guarda o texto
        self.avisos.append(aviso)


# Cria um zip com um endereço para cada tipo recebido
def criar_zip(destino, tipos):
    # Cabeçalho e linhas
    linhas = ["COD_ESPECIE;COD_TIPO_ESPECI;LATITUDE;LONGITUDE"] + [f"1;{tipo};-15.5;-48.5" for tipo in tipos]
    # Cria o zip
    with zipfile.ZipFile(destino, "w") as arquivo:
        # Grava o CSV
        arquivo.writestr("dados.csv", "\n".join(linhas) + "\n")


# Código desconhecido em dois municípios: um único aviso, com a soma das linhas
def test_um_aviso_por_codigo(tmp_path, monkeypatch):
    # Primeiro município: duas linhas com 105
    criar_zip(tmp_path / "a.zip", ["105", "101", "105"])
    # Segundo município: mais uma
    criar_zip(tmp_path / "b.zip", ["105", "103"])
    # Sem rede: a "url" já é o nome do arquivo local
    monkeypatch.setattr(algoritmo_baixar, "baixar_zip", lambda url, feedback: str(tmp_path / url))
    # Guarda os avisos
    feedback = FeedbackAvisos()
    # Converte os dois na mesma camada, sem filtros
    totais = algoritmo_baixar.AlgoritmoBaixarEnderecos()._converter_todos(
        [("a.zip", "A"), ("b.zip", "B")], str(tmp_path / "x.gpkg"), None, None, "cnefe_XX_2mun", feedback)
    # Tudo gravado
    assert totais["gravados"] == 5
    # Um aviso só
    assert feedback.avisos == ["Código 105 de COD_TIPO_ESPECI sem descrição conhecida: legenda vazia em 3 linha(s)."]


# Nome da camada: um município usa UF e nome; vários e UF inteira mantêm o formato antigo
@pytest.mark.parametrize("uf, codigos, esperado", [
    # Um município
    (("53", "DF"), ["5300108"], "cnefe_DF_brasilia"),
    # Com espaços
    (("52", "GO"), ["5200050"], "cnefe_GO_abadia_de_goias"),
    # Com o apóstrofo gravado como hífen
    (("15", "PA"), ["1505551"], "cnefe_PA_pau_darco"),
    # Vários municípios
    (("52", "GO"), ["5200050", "5200100"], "cnefe_GO_2mun"),
    # UF inteira
    (("53", "DF"), None, "cnefe_53_DF"),
])
def test_nome_da_camada_gerada(uf, codigos, esperado, tmp_path, monkeypatch):
    # Nomes como o IBGE publica
    nomes = {"5300108": "BRASILIA", "5200050": "ABADIA DE GOIAS", "5200100": "ABADIÂNIA", "1505551": "PAU D-ARCO"}
    # Listagem sem rede
    monkeypatch.setattr(algoritmo_baixar, "listar_municipios", lambda cod_uf, sigla, feedback: [
        {"codigo": codigo, "nome": nome, "url": codigo} for codigo, nome in nomes.items()])
    # Um zip pequeno serve para todos
    criar_zip(tmp_path / "a.zip", ["101"])
    # Download sem rede
    monkeypatch.setattr(algoritmo_baixar, "baixar_zip", lambda url, feedback: str(tmp_path / "a.zip"))
    # Algoritmo testado
    algoritmo = algoritmo_baixar.AlgoritmoBaixarEnderecos()
    # Feedback da execução
    feedback = FeedbackAvisos()
    # Arquivos e nome da camada
    alvos, nome_camada = algoritmo._alvos(*uf, codigos, feedback)
    # Gera o GeoPackage
    algoritmo._converter_todos(alvos, str(tmp_path / "x.gpkg"), None, None, nome_camada, feedback)
    # Abre o resultado
    dados = gdal.OpenEx(str(tmp_path / "x.gpkg"), gdal.OF_VECTOR)
    # Uma única camada, com o nome esperado
    assert [dados.GetLayer(i).GetName() for i in range(dados.GetLayerCount())] == [esperado]
