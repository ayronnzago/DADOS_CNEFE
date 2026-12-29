# -*- coding: utf-8 -*-
# Testes de core/conversao.py com arquivos pequenos criados na hora
# (precisam do GDAL: rodar com "bash tests/rodar.sh")

# Bytes aleatórios com semente fixa (zip corrompido)
import random
# Gatilho no GeoPackage, para o SQLite recusar uma feição de verdade
import sqlite3
# Leitura do estado das exceções em outra thread
import threading
# Criação do zip de teste
import zipfile

# Framework de testes
import pytest

# O Python do sistema não tem GDAL: pula o arquivo inteiro
pytest.importorskip("osgeo")

# Módulos do GDAL
from osgeo import gdal, ogr, osr
# Módulos testados
from dados_cnefe.core import conversao, erros_gdal

# Linhas de cada CSV de teste
LINHAS = 20000


# Roda cada teste nos dois caminhos: com ExceptionMgr e com o coletor (GDAL anterior ao 3.7)
@pytest.fixture(params=["exception_mgr", "coletor"])
def caminho(request, monkeypatch):
    # Caminho do coletor: simula a falta do ExceptionMgr
    if request.param == "coletor":
        # Troca a detecção
        monkeypatch.setattr(erros_gdal, "_tem_exception_mgr", lambda: False)
    # Devolve o nome do caminho
    return request.param


# Zip bom, com um CSV no formato do CNEFE (só as colunas usadas aqui)
@pytest.fixture
def zip_bom(tmp_path):
    # Coordenadas repetíveis
    sorteio = random.Random(1)
    # Cabeçalho do CSV
    linhas = ["COD_UNICO_ENDERECO;COD_ESPECIE;NV_GEO_COORD;LATITUDE;LONGITUDE"]
    # Linhas de dados
    for i in range(LINHAS):
        # Espécies de 1 a 8, níveis de 1 a 6 e um código com zeros à esquerda
        linhas.append(f"{i:08d};{i % 8 + 1};{i % 6 + 1};{-15 - sorteio.random():.6f};{-48 - sorteio.random():.6f}")
    # Caminho do zip
    destino = tmp_path / "bom.zip"
    # Cria o zip compactado
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as arquivo:
        # Grava o CSV
        arquivo.writestr("dados.csv", "\n".join(linhas) + "\n")
    # Devolve o caminho em texto
    return str(destino)


# Mesmo zip com o meio estragado: o índice abre, mas a leitura falha no caminho
@pytest.fixture
def zip_ruim(zip_bom, tmp_path):
    # Bytes do zip bom
    with open(zip_bom, "rb") as arquivo:
        # Cópia que pode ser alterada
        dados = bytearray(arquivo.read())
    # Posição do meio
    meio = len(dados) // 2
    # Troca 4.000 bytes por lixo
    dados[meio:meio + 4000] = random.Random(2).randbytes(4000)
    # Caminho do zip estragado
    destino = tmp_path / "ruim.zip"
    # Grava
    destino.write_bytes(dados)
    # Devolve o caminho em texto
    return str(destino)


# Caminho do GeoPackage de saída, numa pasta só dele
@pytest.fixture
def saida(tmp_path):
    # Pasta vazia
    (tmp_path / "saida").mkdir()
    # Caminho em texto
    return str(tmp_path / "saida" / "x.gpkg")


# Arquivos que sobraram na pasta de saída (inclui -wal, -shm e -journal)
def sobras(tmp_path):
    # Nomes em ordem
    return sorted(p.name for p in (tmp_path / "saida").iterdir())


# Estado das exceções dos três módulos nesta thread
def estado():
    # 0 = desligadas, 1 = ligadas
    return (gdal.GetUseExceptions(), ogr.GetUseExceptions(), osr.GetUseExceptions())


# Feedback mínimo, sem QGIS
class FeedbackFalso:
    # cancelar=True pede o cancelamento no primeiro progresso
    def __init__(self, cancelar=False):
        # Guarda o pedido
        self.cancelar = cancelar
        # Ainda não cancelado
        self.cancelado = False
        # Estados das exceções vistos por outra thread durante a conversão
        self.estados = []

    # Usado pela conversão para saber se deve parar
    def isCanceled(self):
        # Situação atual
        return self.cancelado

    # Chamado a cada lote
    def setProgress(self, valor):
        # Lê o estado das exceções em outra thread
        thread = threading.Thread(target=lambda: self.estados.append(estado()))
        # Inicia
        thread.start()
        # Espera
        thread.join()
        # Cancela, se pedido
        self.cancelado = self.cancelar


# Conversão normal: todas as feições, SIRGAS 2000 e colunas em texto
def test_converte_tudo(caminho, zip_bom, saida):
    # Converte sem filtro
    resumo = conversao.converter_zip(zip_bom, saida)
    # Nada se perde
    assert (resumo["lidos"], resumo["gravados"], resumo["sem_geometria"]) == (LINHAS, LINHAS, 0)
    # Abre o resultado
    dados = gdal.OpenEx(saida, gdal.OF_VECTOR)
    # Camada gerada
    camada = dados.GetLayer(0)
    # Quantidade gravada no arquivo
    assert camada.GetFeatureCount() == LINHAS
    # Sistema de coordenadas
    assert camada.GetSpatialRef().GetAuthorityCode(None) == "4674"
    # Definição das colunas
    definicao = camada.GetLayerDefn()
    # Colunas e tipos
    colunas = [(definicao.GetFieldDefn(i).GetName(), definicao.GetFieldDefn(i).GetType())
               for i in range(definicao.GetFieldCount())]
    # LATITUDE e LONGITUDE viram geometria; o resto é texto
    assert colunas == [(nome, ogr.OFTString) for nome in ("COD_UNICO_ENDERECO", "COD_ESPECIE", "NV_GEO_COORD")]
    # Zeros à esquerda preservados
    assert camada.GetNextFeature().GetField(0) == "00000000"


# Modo acrescentar: a segunda conversão soma na mesma camada
def test_acrescentar_soma(caminho, zip_bom, saida):
    # Cria a camada
    conversao.converter_zip(zip_bom, saida)
    # Acrescenta
    conversao.converter_zip(zip_bom, saida, acrescentar=True)
    # Abre o resultado
    dados = gdal.OpenEx(saida, gdal.OF_VECTOR)
    # Soma das duas
    assert dados.GetLayer(0).GetFeatureCount() == 2 * LINHAS


# Zip corrompido: erro claro e nenhum arquivo parcial
def test_zip_corrompido_nao_deixa_arquivo(caminho, zip_ruim, saida, tmp_path):
    # Espera a mensagem da conversão
    with pytest.raises(RuntimeError, match="Falha na conversão de .*decompression failed"):
        # Converte
        conversao.converter_zip(zip_ruim, saida)
    # Nada sobra
    assert sobras(tmp_path) == []


# Erro no segundo arquivo: o GeoPackage inteiro é apagado (tudo ou nada)
def test_erro_ao_acrescentar_apaga_tudo(caminho, zip_bom, zip_ruim, saida, tmp_path):
    # O primeiro dá certo
    conversao.converter_zip(zip_bom, saida)
    # O segundo falha
    with pytest.raises(RuntimeError, match="Falha na conversão de "):
        # Acrescenta o zip estragado
        conversao.converter_zip(zip_ruim, saida, acrescentar=True)
    # Nada sobra
    assert sobras(tmp_path) == []


# Pasta de saída inexistente: erro claro
def test_saida_em_pasta_inexistente(caminho, zip_bom, tmp_path):
    # Espera a mensagem da conversão
    with pytest.raises(RuntimeError, match="Falha na conversão de "):
        # Converte para uma pasta que não existe
        conversao.converter_zip(zip_bom, str(tmp_path / "nao_existe" / "x.gpkg"))


# Cancelar no meio: sem arquivo e com o estado das exceções restaurado
def test_cancelar_limpa_e_restaura(caminho, zip_bom, saida, tmp_path, monkeypatch):
    # Lotes pequenos, para o cancelamento ser visto no meio
    monkeypatch.setattr(conversao, "TAMANHO_LOTE", 1000)
    # Espera o cancelamento
    with pytest.raises(RuntimeError, match="cancelada"):
        # Cancela no primeiro lote
        conversao.converter_zip(zip_bom, saida, feedback=FeedbackFalso(cancelar=True))
    # Nada sobra
    assert sobras(tmp_path) == []
    # Estado igual ao de antes
    assert estado() == (0, 0, 0)


# Durante a conversão, as outras threads (o resto do QGIS) continuam sem exceções
def test_nao_vaza_durante_a_conversao(caminho, zip_bom, saida, monkeypatch):
    # Lotes pequenos, para medir várias vezes
    monkeypatch.setattr(conversao, "TAMANHO_LOTE", 1000)
    # Feedback que lê o estado em outra thread
    feedback = FeedbackFalso()
    # Converte
    conversao.converter_zip(zip_bom, saida, feedback=feedback)
    # Mediu no meio da conversão
    assert len(feedback.estados) > 10
    # Sempre desligadas
    assert set(feedback.estados) == {(0, 0, 0)}


# Exceções globais ligadas por outro plugin: funciona e não as desliga
def test_preserva_excecoes_globais_de_outro_plugin(caminho, zip_bom, saida):
    # Módulos afetados
    modulos = (gdal, ogr, osr)
    # Bloco protegido para não afetar os outros testes
    try:
        # Simula o outro plugin
        for modulo in modulos:
            # Liga globalmente (só aqui, no teste)
            modulo.UseExceptions()
        # Converte
        assert conversao.converter_zip(zip_bom, saida)["gravados"] == LINHAS
        # Continuam ligadas
        assert estado() == (1, 1, 1)
    # Sempre
    finally:
        # Volta ao normal
        for modulo in modulos:
            # Desliga
            modulo.DontUseExceptions()


# Uma falha não atrapalha a conversão seguinte
def test_converte_depois_de_falhar(caminho, zip_bom, zip_ruim, saida):
    # A primeira falha
    with pytest.raises(RuntimeError):
        # Zip estragado
        conversao.converter_zip(zip_ruim, saida)
    # A segunda grava tudo
    assert conversao.converter_zip(zip_bom, saida)["gravados"] == LINHAS


# Recusa real do SQLite numa única feição, no meio do segundo arquivo
def test_feicao_recusada_pelo_sqlite(caminho, zip_bom, saida, tmp_path):
    # Cria a camada
    conversao.converter_zip(zip_bom, saida)
    # Abre o GeoPackage direto no SQLite
    banco = sqlite3.connect(saida)
    # Gatilho que recusa um único endereço
    banco.execute("CREATE TRIGGER recusa BEFORE INSERT ON cnefe WHEN NEW.COD_UNICO_ENDERECO = '00012345' "
                  "BEGIN SELECT RAISE(ABORT, 'recusada no teste'); END")
    # Grava
    banco.commit()
    # Fecha
    banco.close()
    # Espera a causa original
    with pytest.raises(RuntimeError, match="Falha na conversão de .*recusada no teste"):
        # Acrescenta até chegar na feição recusada
        conversao.converter_zip(zip_bom, saida, acrescentar=True)
    # Nada sobra
    assert sobras(tmp_path) == []


# Código de retorno de CreateFeature diferente de 0, sem nenhuma mensagem do GDAL
def test_retorno_de_create_feature(caminho, zip_bom, saida, tmp_path, monkeypatch):
    # Simula a recusa silenciosa (6 = OGRERR_FAILURE)
    monkeypatch.setattr(ogr.Layer, "CreateFeature", lambda *args: ogr.OGRERR_FAILURE)
    # Espera a mensagem da conversão
    with pytest.raises(RuntimeError, match="Falha na conversão de .*feição"):
        # Converte
        conversao.converter_zip(zip_bom, saida)
    # Nada sobra
    assert sobras(tmp_path) == []


# Código de retorno de CommitTransaction diferente de 0: no fim de um lote e na última gravação
@pytest.mark.parametrize("lote", [1000, 100000])
def test_retorno_de_commit_transaction(caminho, lote, zip_bom, saida, tmp_path, monkeypatch):
    # Com 1000 falha no primeiro lote; com 100000 só existe a gravação final
    monkeypatch.setattr(conversao, "TAMANHO_LOTE", lote)
    # A criação e a abertura podem devolver classes diferentes, conforme a versão do GDAL
    for classe in (gdal.Dataset, ogr.DataSource):
        # Simula a falha silenciosa ao gravar
        monkeypatch.setattr(classe, "CommitTransaction", lambda *args: ogr.OGRERR_FAILURE)
    # Espera a mensagem da conversão
    with pytest.raises(RuntimeError, match="Falha na conversão de .*lote"):
        # Converte
        conversao.converter_zip(zip_bom, saida)
    # Nada sobra
    assert sobras(tmp_path) == []


# Exceção lançada pelo próprio GDAL ao gravar: o traceback não pode manter o arquivo aberto
def test_excecao_no_commit_nao_deixa_arquivo(caminho, zip_bom, saida, tmp_path, monkeypatch):
    # Como nas funções do GDAL, "dados" fica preso no traceback da exceção
    def falhar(dados):
        # Mensagem típica do SQLite
        raise RuntimeError("database or disk is full")
    # A criação e a abertura podem devolver classes diferentes, conforme a versão do GDAL
    for classe in (gdal.Dataset, ogr.DataSource):
        # Simula o disco cheio
        monkeypatch.setattr(classe, "CommitTransaction", falhar)
    # Espera a causa original
    with pytest.raises(RuntimeError, match="Falha na conversão de .*disk is full"):
        # Converte
        conversao.converter_zip(zip_bom, saida)
    # Nada sobra
    assert sobras(tmp_path) == []
