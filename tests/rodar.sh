#!/usr/bin/env bash
# Roda os testes com o Python do QGIS 3 e do QGIS 4
# Uso: bash tests/rodar.sh [3] [4]   (sem argumentos: as duas séries)
# QGIS3_DIR e QGIS4_DIR escolhem a pasta de instalação; sem elas, usa a mais nova em Program Files

# Para se uma variável não definida for usada
set -u
# Raiz do repositório (pasta acima de tests/), no formato C:/...
RAIZ="$(cygpath -m "$(cd "$(dirname "${BASH_SOURCE[0]:-}")/.." && pwd)")"
# Python do sistema, de onde vem o pytest (o do QGIS não tem)
PYTHON="${PYTHON:-python}"
# Pasta onde o pytest está instalado
PASTA_PYTEST="$("$PYTHON" -c 'import os, pytest; print(os.path.dirname(os.path.dirname(pytest.__file__)))')" || {
    # Explica o que falta e para
    echo "pytest não encontrado. Instale com: $PYTHON -m pip install pytest" >&2
    exit 1
}
# Não gravar __pycache__ no repositório
export PYTHONDONTWRITEBYTECODE=1

# Escreve a pasta do QGIS da série pedida (3 ou 4)
achar_qgis() {
    # Nome da variável de ambiente da série
    local variavel="QGIS$1_DIR"
    # A variável, se definida, tem prioridade
    if [ -n "${!variavel:-}" ]; then
        # Aceita C:\... ou /c/...
        cygpath -u "${!variavel}"
        return
    fi
    # Só pastas com python-qgis.bat (descarta instalações incompletas); a versão mais nova fica por último
    ls -d "/c/Program Files/QGIS $1."*/bin/python-qgis.bat 2>/dev/null | sort -V | tail -n 1 | sed 's|/bin/python-qgis.bat$||'
}

# Roda os testes no QGIS da série pedida
rodar() {
    # Pasta do QGIS e texto da saída
    local pasta saida codigo
    # Procura a instalação
    pasta="$(achar_qgis "$1")"
    # Não achou: é erro, para não parecer que os testes passaram
    if [ ! -f "$pasta/bin/python-qgis.bat" ]; then
        # Explica como indicar a pasta
        echo "== QGIS $1: não encontrado. Defina QGIS$1_DIR com a pasta de instalação." >&2
        return 1
    fi
    # Entra em bin/ porque o .bat falha se for chamado por um caminho com espaços
    saida="$(cd "$pasta/bin" && ./python-qgis.bat -W ignore - "$(cygpath -m "$RAIZ")" "$(cygpath -m "$PASTA_PYTEST")" 2>&1 <<'EOF'
# Módulos da biblioteca padrão
import os, sys
# Caminhos recebidos do script
raiz, pasta_pytest = sys.argv[1:3]
# Roda a partir da raiz do repositório
os.chdir(raiz)
# O plugin vem primeiro na busca de módulos
sys.path.insert(0, raiz)
# O pytest vem por último, para não encobrir as bibliotecas do QGIS
sys.path.append(pasta_pytest)
# Versões em uso
from osgeo import gdal
from qgis.core import Qgis
# Mostra as versões
print("QGIS", Qgis.QGIS_VERSION_INT, "| GDAL", gdal.__version__, flush=True)
# Confere se o plugin inteiro importa nesta versão
import dados_cnefe.plugin
# Roda os testes sem gravar .pytest_cache
import pytest
sys.exit(pytest.main(["-q", "-p", "no:cacheprovider", "tests"]))
EOF
)"
    # Guarda o código de saída do Python
    codigo=$?
    # Mostra o resultado de uma vez, sem misturar as versões
    printf '== %s\n%s\n' "$pasta" "$saida"
    # Devolve o resultado
    return "$codigo"
}

# Séries pedidas, ou as duas
[ "$#" -gt 0 ] || set -- 3 4
# Processos em andamento
processos=()
# Inicia uma execução por série, ao mesmo tempo
for serie in "$@"; do
    # Roda em segundo plano
    rodar "$serie" &
    # Guarda o processo
    processos+=("$!")
done
# Resultado final: 0 só se todas passarem
resultado=0
# Espera cada execução
for processo in "${processos[@]}"; do
    # Qualquer falha marca o resultado
    wait "$processo" || resultado=1
done
# Devolve o resultado final
exit "$resultado"
