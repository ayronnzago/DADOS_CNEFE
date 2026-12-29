# -*- coding: utf-8 -*-
# Erros do GDAL como exceções Python só na thread atual (nunca UseExceptions, que vale para o QGIS inteiro)

# Cria o gerenciador de contexto a partir de uma função
from contextlib import contextmanager

# Bibliotecas do GDAL/OGR que acompanham o QGIS
from osgeo import gdal, ogr, osr


# Diz se o GDAL tem o ExceptionMgr nos três módulos (existe a partir do GDAL 3.7)
def _tem_exception_mgr():
    # O de gdal não cobre ogr nem osr: os três são necessários
    return all(hasattr(modulo, "ExceptionMgr") for modulo in (gdal, ogr, osr))


# Guarda o primeiro erro do GDAL nesta thread e o transforma em exceção quando pedido
class _Erros:
    # Começa sem erro
    def __init__(self):
        # Mensagem do primeiro erro (None = nenhum)
        self._primeiro = None

    # Chamado pelo GDAL a cada mensagem (só no caminho sem ExceptionMgr)
    def receber(self, classe, numero, mensagem):
        # Avisos e mensagens de depuração não contam; só o primeiro erro interessa
        if classe >= gdal.CE_Failure and self._primeiro is None:
            # Guarda a mensagem (uma exceção lançada aqui dentro seria perdida pelo GDAL)
            self._primeiro = mensagem

    # Lança o erro guardado, se houver
    def conferir(self):
        # Com ExceptionMgr nunca há erro guardado: o próprio GDAL já lançou
        if self._primeiro is not None:
            # Mensagem original do GDAL
            raise RuntimeError(self._primeiro)

    # Lança sempre: o erro guardado ou, sem ele, a mensagem recebida
    def falhar(self, mensagem):
        # O erro do GDAL explica melhor a causa
        self.conferir()
        # O GDAL não informou a causa
        raise RuntimeError(mensagem)

    # Devolve o objeto, ou falha se o GDAL devolveu None
    def exigir(self, objeto, mensagem):
        # None = não abriu ou não criou
        if objeto is None:
            # Lança o erro
            self.falhar(mensagem)
        # Objeto válido
        return objeto


# Gerenciador de contexto: dentro dele, erros do GDAL nesta thread interrompem o trabalho.
# Sem ExceptionMgr, quem usa precisa chamar conferir(): o GDAL não interrompe sozinho
# (um zip corrompido, por exemplo, é lido pela metade como se tivesse terminado).
@contextmanager
def erros_por_thread():
    # Objeto usado para conferir os erros
    erros = _Erros()
    # GDAL 3.7 ou mais novo
    if _tem_exception_mgr():
        # Liga as exceções dos três módulos só nesta thread e restaura no fim
        with gdal.ExceptionMgr(), ogr.ExceptionMgr(), osr.ExceptionMgr():
            # Executa o bloco de quem chamou
            yield erros
        # Não passa pelo coletor
        return
    # GDAL anterior: registra o coletor na pilha de tratadores desta thread
    gdal.PushErrorHandler(erros.receber)
    # Bloco protegido para sempre retirar o coletor
    try:
        # Executa o bloco de quem chamou
        yield erros
    # Com sucesso ou erro
    finally:
        # Retira o coletor
        gdal.PopErrorHandler()
