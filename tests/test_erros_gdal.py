# -*- coding: utf-8 -*-
# Testes de core/erros_gdal.py (precisam do GDAL: rodar com "bash tests/rodar.sh")

# Leitura do estado das exceções em outra thread
import threading

# Framework de testes
import pytest

# O Python do sistema não tem GDAL: pula o arquivo inteiro
pytest.importorskip("osgeo")

# Módulos do GDAL
from osgeo import gdal, ogr, osr
# Módulo testado
from dados_cnefe.core import erros_gdal


# Roda cada teste nos dois caminhos: com ExceptionMgr e com o coletor (GDAL anterior ao 3.7)
@pytest.fixture(params=["exception_mgr", "coletor"])
def caminho(request, monkeypatch):
    # Caminho do coletor: simula a falta do ExceptionMgr
    if request.param == "coletor":
        # Troca a detecção
        monkeypatch.setattr(erros_gdal, "_tem_exception_mgr", lambda: False)
    # Devolve o nome do caminho
    return request.param


# Estado das exceções dos três módulos nesta thread
def estado():
    # 0 = desligadas, 1 = ligadas
    return (gdal.GetUseExceptions(), ogr.GetUseExceptions(), osr.GetUseExceptions())


# Estado das exceções visto por outra thread
def estado_em_outra_thread():
    # Recebe o resultado da thread
    resultado = []
    # Thread que só lê o estado
    thread = threading.Thread(target=lambda: resultado.append(estado()))
    # Inicia
    thread.start()
    # Espera terminar
    thread.join()
    # Devolve o estado lido
    return resultado[0]


# Provoca um erro real do GDAL: criar um GeoPackage numa pasta que não existe
def provocar_erro(pasta):
    # Devolve None ou lança exceção, conforme o caminho
    return ogr.GetDriverByName("GPKG").CreateDataSource(str(pasta / "nao_existe" / "x.gpkg"))


# Um erro do GDAL vira RuntimeError com a mensagem original
def test_erro_do_gdal_interrompe(caminho, tmp_path):
    # Espera a mensagem do SQLite
    with pytest.raises(RuntimeError, match="unable to open database file"):
        # Dentro do gerenciador
        with erros_gdal.erros_por_thread() as erros:
            # Provoca o erro
            provocar_erro(tmp_path)
            # No caminho do coletor, o erro aparece aqui
            erros.conferir()


# Um aviso do GDAL não interrompe
def test_aviso_nao_interrompe(caminho):
    # Dentro do gerenciador
    with erros_gdal.erros_por_thread() as erros:
        # Emite só um aviso
        gdal.Error(gdal.CE_Warning, 1, "aviso de teste")
        # Não deve lançar nada
        erros.conferir()


# exigir devolve o objeto, ou lança a mensagem se for None
def test_exigir_recusa_none(caminho):
    # Dentro do gerenciador
    with erros_gdal.erros_por_thread() as erros:
        # Objeto válido volta igual
        assert erros.exigir("x", "não abriu") == "x"
        # None vira erro
        with pytest.raises(RuntimeError, match="não abriu"):
            # Sem erro coletado, usa a mensagem recebida
            erros.exigir(None, "não abriu")


# falhar sempre lança: a mensagem recebida, se o GDAL não informou nada
def test_falhar_usa_a_mensagem_recebida(caminho):
    # Espera a mensagem recebida
    with pytest.raises(RuntimeError, match="recusou"):
        # Dentro do gerenciador
        with erros_gdal.erros_por_thread() as erros:
            # Nenhum erro coletado
            erros.falhar("recusou")


# O estado das exceções não vaza para outra thread nem fica depois
def test_nao_vaza_para_outra_thread(caminho):
    # Dentro do gerenciador
    with erros_gdal.erros_por_thread():
        # As outras threads continuam sem exceções
        assert estado_em_outra_thread() == (0, 0, 0)
    # Esta thread volta ao estado anterior
    assert estado() == (0, 0, 0)


# O erro de um uso não passa para o seguinte
def test_erro_nao_passa_para_o_proximo_uso(caminho, tmp_path):
    # Primeiro uso, com erro
    with pytest.raises(RuntimeError):
        # Dentro do gerenciador
        with erros_gdal.erros_por_thread() as erros:
            # Provoca o erro
            provocar_erro(tmp_path)
            # Lança
            erros.conferir()
    # Segundo uso, sem erro
    with erros_gdal.erros_por_thread() as erros:
        # Não deve lançar nada
        erros.conferir()
