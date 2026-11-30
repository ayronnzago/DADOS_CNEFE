# Etapa 4 — Algoritmo de Processing

Data: 30/11/2026 · Status: **ETAPA 4 CONCLUÍDA** — testada no QGIS 3.34.8 (resultados na §15).
Revisão 2 (vários municípios) APROVADA em 30/11/2026, com as 6
decisões minhas da rev. 2 como estão (inclusive a limitação do aviso no 1º município).
`acrescentar=True` testado só no QGIS (T19, T20, T25), sem pytest com o Python do QGIS.
A revisão 1 (um município) foi aprovada e implementada em 30/11/2026, mas nada foi testado no QGIS.
O que muda da revisão 1 para a 2 está na §13.

## 1. Intenção

Expor o core já validado (listagem → download → conversão) como **um único algoritmo de
Processing**, com parâmetros simples, que roda em segundo plano com progresso e cancelamento e
funciona na Caixa de Ferramentas, no Modelador, em lote e via `processing.run()`.

O usuário pode escolher **um ou vários municípios da mesma UF** e recebe **uma camada única**,
ou então a UF inteira. No algoritmo, os municípios entram como códigos IBGE. A escolha por nome
(lista que depende da UF, com caixas de marcar) é da janela própria da etapa 4B, que vai chamar
este mesmo algoritmo. A janela NÃO faz parte desta etapa.

O uso previsto é com todas as informações do CNEFE (todas as espécies e todos os níveis), por isso
o padrão é "sem filtro".

## 2. Objetivos, não objetivos e anti-objetivos

**Objetivos**
- Provedor "Dados CNEFE" registrado no `initGui` e removido no `unload`.
- Algoritmo "Baixar endereços do CNEFE": abrangência, UF, códigos dos municípios, filtros de
  espécie e de nível, saída GPKG.
- Vários municípios da mesma UF numa única camada de um único GPKG.
- Progresso em uma barra só (download + conversão de cada município) e cancelamento em qualquer fase.
- Aviso de tamanho real (soma dos zips) e tempo estimado no log, e tabela das maiores UFs no texto
  de ajuda.

**Não objetivos (fica para outras etapas)**
- Janela própria, escolha de municípios por nome e confirmação com caixa de diálogo (etapa 4B).
- Municípios de UFs diferentes na mesma execução.
- Mudanças no botão atual da barra (continua com a mensagem de teste até a 4B).
- Botão ou algoritmo de limpar cache.
- Saídas numéricas (lidos/gravados) para o Modelador: o resumo fica só no log.
- Nomes oficiais de município via API de localidades.

**Anti-objetivos (o que tornaria a etapa um fracasso mesmo "funcionando")**
- Inferir UF inteira quando a lista de municípios está em branco.
- Gerar saída em formato diferente de GPKG (por exemplo, a "camada temporária" sair em SHP).
- Entregar resultado parcial: se um município falhar ou o usuário cancelar, nada é entregue.
- Travar a interface do QGIS durante download ou conversão (exceto se o plano B for acionado, ver §7).
- Deixar `.part`, GPKG parcial ou `-wal/-shm` para trás após cancelamento ou erro.
- Mudar o comportamento validado de `converter_zip` quando `acrescentar=False`.

## 3. Restrições (do CLAUDE.md)

- Mesmo código para QGIS 3.28+ (Qt5) e 4.x (Qt6); imports Qt via `qgis.PyQt`; enums qualificados;
  `exec()`.
- Sem dependências externas; rede só pela pilha do QGIS (já garantido pelo core).
- Saída em EPSG:4674, sem reprojeção (já garantido por `converter_zip`).
- GDAL: estado das exceções guardado e restaurado em `finally` (padrão já usado em `converter_zip`).
- Código comentado em português, linha a linha.
- Arquivos novos só em `dados_cnefe/`, `docs/planos/`, `tests/`.

## 4. Abordagens consideradas

**Estrutura (revisão 1, mantida)**

| Abordagem | Prós | Contras | Decisão |
|---|---|---|---|
| **Um algoritmo que chama o core** | Simples; reaproveita código validado; 1 chamada em `processing.run()` | — | **Escolhida** |
| Dois algoritmos ("baixar zip" + "converter zip") encadeados | Flexível no Modelador | Spec pede um algoritmo; obriga o usuário a montar a cadeia | Descartada |
| QgsTask em vez de Processing | Controle total da thread | Não funciona no Modelador nem em lote; contraria a Spec | Descartada |
| Duplicar a HEAD dentro do algoritmo | Não mexe no core | Duplica código validado | Descartada (ver §5.4) |

**Juntar vários municípios (revisão 2)**

| Abordagem | Prós | Contras | Decisão |
|---|---|---|---|
| **`converter_zip(..., acrescentar=True)` gravando na mesma camada** | Um passo por município; reaproveita o laço validado; sem arquivos intermediários | Mexe em `conversao.py` (só no ramo novo) | **Escolhida (decisão do usuário)** |
| Converter cada município num GPKG temporário e depois juntar | Não mexe no core | O dobro de escrita em disco; mais lento; mais arquivos para limpar | Descartada |
| Baixar a UF inteira e filtrar pelos códigos | Um download só | Zip da UF é muito maior (SP 1 GB) para poucos municípios | Descartada |

## 5. Desenho

### 5.1 Arquivos

| Arquivo | Situação | Conteúdo |
|---|---|---|
| `dados_cnefe/processamento/__init__.py` | existe (rev. 1) | sem mudança |
| `dados_cnefe/processamento/provedor.py` | existe (rev. 1) | sem mudança |
| `dados_cnefe/processamento/algoritmo_baixar.py` | existe (rev. 1) | **alterar**: parâmetro `MUNICIPIOS`, laço por município, limpeza da saída |
| `dados_cnefe/core/validacao.py` | existe (rev. 1) | **acrescentar** `ler_municipios()` |
| `dados_cnefe/core/conversao.py` | validado | **acrescentar** `acrescentar=False` e `apagar_gpkg()` público (§5.6) |
| `dados_cnefe/core/download.py` | existe (rev. 1) | sem mudança |
| `dados_cnefe/plugin.py` | existe (rev. 1) | sem mudança |
| `tests/test_validacao.py` | existe (rev. 1) | **acrescentar** testes de `ler_municipios()` |

A pasta se chama `processamento/` (decisão do usuário) para não confundir com o módulo `processing`
do QGIS.

### 5.2 Provedor (`provedor.py`) — sem mudança

- Subclasse de `QgsProcessingProvider`.
- `id()` = `"dadoscnefe"` · `name()` = `"Dados CNEFE"` · `icon()` = ícone de tema
  `/mActionAddOgrLayer.svg` (o mesmo do botão).
- `loadAlgorithms()`: adiciona uma instância do algoritmo.
- **GPKG obrigatório** (decisão do usuário):
  - `supportedOutputVectorLayerExtensions()` → `["gpkg"]`
  - `defaultVectorFileExtension(hasGeometry=True)` → `"gpkg"`
  Objetivo: a opção "camada temporária" gera GPKG mesmo que o formato padrão configurado no
  Processing do usuário seja outro (ex.: SHP). Coberto pelos testes T7 e T8 (§9).

### 5.3 Algoritmo (`algoritmo_baixar.py`)

- Subclasse de `QgsProcessingAlgorithm`.
- `name()` = `"baixar_enderecos"` (id completo `dadoscnefe:baixar_enderecos`) ·
  `displayName()` = `"Baixar endereços do CNEFE"` · sem grupo.
- `createInstance()` devolve uma instância nova; o algoritmo não guarda estado entre execuções.

**Parâmetros (nesta ordem)**

| Nome | Tipo | Obrigatório | Padrão | Observação |
|---|---|---|---|---|
| `ABRANGENCIA` | Enum, `usesStaticStrings=True`: `"Município"`, `"UF inteira"` | sim | **nenhum** | Sem padrão: no `processing.run()` quem chama tem de informar |
| `UF` | Enum, `usesStaticStrings=True`: siglas das 27 UFs em **ordem alfabética** (AC, AL, AM, AP, BA…), ordenadas só na montagem do parâmetro; `UFS` em `constantes.py` não muda | sim | nenhum | Valor legível em `processing.run()` (`'UF': 'DF'`); como o valor é a sigla, a ordem de exibição não afeta chamadas nem modelos salvos |
| `MUNICIPIOS` | String | não (opcional) | vazio | **Um ou mais** códigos IBGE de 7 dígitos separados por vírgula, como TEXTO. Ex.: `"5300108"` ou `"5200100, 5200050"` (decisão do usuário) |
| `ESPECIES` | Enum múltiplo, rótulos `"1 – Domicílio particular"` … | sim | **todos** marcados | Valor por índice; código pela ordem das chaves de `ESPECIES` |
| `NIVEIS` | Enum múltiplo, rótulos `"1 – Endereço – coordenada original…"` … | sim | **todos** marcados | Valor por índice; código pela ordem das chaves de `NIVEIS_GEOCODIFICACAO` |
| `OUTPUT` | `QgsProcessingParameterVectorDestination` | sim | temporária | Sempre `.gpkg` (ver §5.2) |

O rótulo de `MUNICIPIOS` no diálogo deixa claro o formato: "Códigos IBGE dos municípios
(7 dígitos, separados por vírgula; só para abrangência Município)".

**Regras de validação** (todas antes de qualquer acesso à rede)

1. Abrangência "Município" — função pura `ler_municipios(texto, cod_uf)` em `core/validacao.py`:
   - Separa o texto por **vírgula** e tira os espaços de cada pedaço.
   - Pedaços vazios (vírgula sobrando, ex.: `"5200100,"`) são **ignorados** (decisão minha).
   - Cada pedaço passa por `validar_municipio` (exatamente 7 dígitos e da UF escolhida). O primeiro
     inválido gera `ValueError` com o valor recebido. Outros separadores, como espaço ou `;`, caem
     nessa regra (ex.: `"5200100 5200050"` → "código inválido").
   - Duplicados são removidos, **mantendo a ordem digitada** (decisão do usuário: remover;
     decisão minha: manter a ordem).
   - Lista final vazia → `ValueError`: "Informe ao menos um código IBGE de 7 dígitos (ou escolha
     'UF inteira')". **Nunca** cair para UF inteira.
2. Abrangência "UF inteira" com `MUNICIPIOS` preenchido → **aviso no log** e os códigos são
   ignorados (decisão minha, aprovada na rev. 1).
3. Filtros (sem mudança): todos marcados → `None` (sem filtro); lista vazia ou índice inválido →
   `ValueError`; índice → código pela ordem das chaves do dicionário.
4. A saída precisa terminar em `.gpkg`. Se não terminar (ex.: URI `ogr:dbname=…` de "Salvar em
   GeoPackage…"), o algoritmo dá um erro claro pedindo "Salvar em arquivo…".

**Fluxo do `processAlgorithm`**

```
ler parâmetros e validar (regras 1–4)          → erro = QgsProcessingException
saida_existia = os.path.exists(saida)
se saida_existia → pushWarning "será substituído por inteiro"   (só aqui, no início)

se UF inteira:
    alvos = [(url_zip_uf(cod_uf, sigla), "UF " + sigla)]
    nome_camada = f"cnefe_{cod_uf}_{sigla}"
se Município:
    lista = listar_municipios(cod_uf, sigla, feedback)          ← UMA vez para a UF
    para cada código: procurar na lista
        → algum não achado = erro com TODOS os não achados, antes de baixar qualquer coisa
    alvos = [(item["url"], f"{codigo} – {nome}") ...]
    nome_camada = f"cnefe_{codigo}" se 1 município, senão f"cnefe_{sigla}_{n}mun"

aviso de tamanho: HEAD de cada alvo, somar (§6)
multi = QgsProcessingMultiStepFeedback(2 * len(alvos), feedback)
criou_saida = False

try:
    para i, (url, rotulo) em enumerate(alvos):
        pushInfo f"Município {i+1} de {n}: {rotulo}"
        se cancelado → parar
        multi.setCurrentStep(2*i);     zip = baixar_zip(url, multi)
        se cancelado → parar
        multi.setCurrentStep(2*i + 1)
        criou_saida = True
        converter_zip(zip, saida, niveis, especies, nome_camada, multi,
                      acrescentar=(i > 0))
        somar lidos/gravados/sem_geometria
except erro (RuntimeError/ValueError):
    se criou_saida → apagar_gpkg(saida)
    se cancelado → return {}   senão → QgsProcessingException
se parou por cancelamento → (se criou_saida → apagar_gpkg(saida)) → return {}

pushInfo resumo total (municípios, lidas, gravadas, sem coordenada)
se total gravado == 0 e mais de 1 arquivo → pushWarning "Nenhuma feição atendeu aos filtros; a camada está vazia."
   (com 1 arquivo, o próprio converter_zip já deu esse aviso)
return {"OUTPUT": saida}
```

- **Tudo ou nada** (decisão do usuário): se algum município falhar ou o usuário cancelar, o GPKG de
  saída é apagado inteiro.
- **Arquivo que já existia antes da execução** (decisão minha): ele só é apagado se a execução
  chegou a começar a primeira conversão (`criou_saida`). Se a falha acontecer antes disso (listagem,
  código não achado, download do 1º município), o arquivo anterior do usuário fica intocado.
- **Códigos verificados antes de baixar** (decisão minha): todos os códigos são procurados na
  listagem antes do primeiro download, para não baixar 2 municípios e falhar no 3º por um erro de
  digitação. A mensagem lista todos os códigos não achados de uma vez.
- **Progresso:** `QgsProcessingMultiStepFeedback` com **2 etapas por município** (download e
  conversão; decisão do usuário), com `isCanceled()` verificado entre cada fase. O core já respeita
  o cancelamento dentro de cada fase. UF inteira = 1 alvo = 2 etapas, como na rev. 1.
- **Nome da camada** (decisão do usuário): 1 município → `cnefe_5300108`; vários →
  `cnefe_GO_3mun` (o `n` conta os municípios depois de remover os duplicados); UF inteira →
  `cnefe_53_DF` (sem mudança).
- **Exceções do core** (`RuntimeError`, `ValueError`): se `feedback.isCanceled()`, encerrar como
  cancelamento (`{}`); senão, relançar como `QgsProcessingException(str(erro))`. Em ambos os casos,
  a saída é apagada antes, se `criou_saida`.

### 5.4 Acréscimo no core (`download.py`) — sem mudança na rev. 2

Função pública `tamanho_remoto(url, feedback=None)` que **apenas chama** `_tamanho_remoto` e devolve
o resultado (bytes ou `None`). `_tamanho_remoto` e o resto do arquivo NÃO mudam (decisão do usuário).

### 5.5 `plugin.py` — sem mudança

- `initGui`: cria o provedor e registra com `QgsApplication.processingRegistry().addProvider(...)`.
- `unload`: `removeProvider(...)` e apagar a referência.
- O botão e o `run()` atuais ficam como estão.

### 5.6 Mudança no core (`conversao.py`)

**Novo parâmetro opcional `acrescentar=False`** (decisão do usuário), no fim da assinatura:
`converter_zip(caminho_zip, caminho_saida, niveis=None, especies=None, nome_camada="cnefe",
feedback=None, acrescentar=False)`.

- **`acrescentar=False`:** o comportamento validado **não muda em nada**. O GPKG existente continua
  sendo apagado, a camada é criada e os campos são copiados.
- **`acrescentar=True`:**
  - O arquivo de saída precisa existir; se não existir, `RuntimeError`.
  - **Não** apaga o arquivo. Abre o GPKG em modo de atualização
    (`gdal.OpenEx(saida, gdal.OF_VECTOR | gdal.OF_UPDATE)`) e pega a camada pelo nome
    (`GetLayerByName(nome_camada)`). Se a camada não existir, `RuntimeError`.
  - Não cria campos nem SRC: usa a definição da camada existente. Todos os CSVs do CNEFE têm as
    mesmas 34 colunas, e o `SetFrom` copia por nome.
  - O laço (filtros, lotes de 100.000, transações, progresso, cancelamento) é **o mesmo**, sem cópia
    do código.
  - Cancelamento ou erro: **apaga o GPKG inteiro**, como já faz hoje. Isso atende à regra "tudo ou
    nada".
- **Aviso de 0 feições:** com `acrescentar=True`, o aviso por arquivo diz "Nenhuma feição deste
  arquivo atendeu aos filtros." O texto "a camada está vazia" seria falso ali. Com `False`, o texto
  atual não muda. O algoritmo dá o aviso de camada vazia uma única vez, no fim, pelo total
  (decisão minha).
  - Limitação aceita: na execução com vários municípios, a 1ª chamada é com `False`. Se o 1º
    município tiver 0 feições, aparece no log "a camada está vazia" mesmo que os seguintes
    acrescentem feições. O resumo final mostra o total correto.
- **Novo `apagar_gpkg(caminho)` público**, que só chama `_apagar_gpkg`, no mesmo padrão de
  `tamanho_remoto` (decisão minha). O algoritmo precisa dele para apagar a saída quando a falha
  acontece fora do `converter_zip` (ex.: download do 2º município).

## 6. Aviso de tamanho e tempo

**No log, a cada execução:**
- Tamanho REAL via HEAD (`tamanho_remoto`) de **cada** zip escolhido, **somado** (decisão do
  usuário): "Tamanho total dos 3 zips no servidor: 42,7 MB".
- Se alguma HEAD falhar: a soma usa só os conhecidos e avisa "(tamanho desconhecido para 1
  arquivo)". Se todas falharem: "Tamanho no servidor: desconhecido" e segue (decisão minha).
- "Tempo de conversão – estimativa aproximada: ~X (filtros seletivos tendem a ser mais rápidos;
  não inclui o download)". O X sai de `formatar_duracao()` (`core/validacao.py`): **em segundos
  abaixo de 1 minuto** ("~1 s", "~45 s"; nunca "~0 s") e **em minutos a partir disso** ("~1 min",
  "~43 min"). Antes, 0,5 MB (≈ 1 s) aparecia como "~1 min".
- Taxa: **2,5 s por MB de zip** (Brasília: 47,6 s para 18,9 MB no core final) — decisão do usuário.
- Para "UF inteira", o aviso é emitido como `pushWarning` (destaca no log); para Município(s),
  `pushInfo`.

**No texto de ajuda (`shortHelpString`)**, visível antes de rodar:
- Explicação dos parâmetros, com o formato de `MUNICIPIOS` (vírgula; mesma UF; duplicados ignorados;
  uma camada única) e a correspondência índice → código dos filtros.
- Aviso: "UF inteira pode levar dezenas de minutos; acompanhe o log e cancele se precisar."
- Aviso: "O arquivo de saída é substituído por inteiro; não use um GeoPackage que contenha outras
  camadas." No log, `pushWarning` quando o arquivo de saída já existia antes da execução.
- Aviso: "Se algum município falhar ou você cancelar, nenhum resultado é entregue."
- Tabela das maiores UFs (tamanho do zip e estimativa a 2,5 s/MB, sem contar o download):
  SP 1,0 GB (~43 min) · MG 512 MB (~21 min) · BA 380 MB (~16 min) · RJ 322 MB (~13 min) ·
  RS 236 MB (~10 min) · PR 231 MB (~10 min).
- Nota: o CLAUDE.md ainda cita "SP ~30 min" (extrapolação antiga). Não será editado sem pedido.

## 7. Plano B — rodar na thread principal

Risco: `baixar_zip` usa `QgsFileDownloader` + `QEventLoop` local e até agora só foi testado na
thread principal (notebook). No Processing ele roda em uma thread de segundo plano.

Se o teste T3 falhar (download não termina, trava ou dá erro de thread):
- Sobrescrever `flags()` acrescentando a flag de "sem threads", compatível com as duas versões:
  - QGIS ≥ 3.36 / 4.x: `Qgis.ProcessingAlgorithmFlag.NoThreading`
  - QGIS 3.28–3.34: `QgsProcessingAlgorithm.Flag.FlagNoThreading`
  - Detectar com `hasattr(Qgis, "ProcessingAlgorithmFlag")`.
- Consequência aceita: a interface fica menos responsiva durante a execução (o progresso e o
  cancelamento continuam funcionando pelo diálogo do Processing).
- Só aplicar se o teste mostrar necessidade. Não antecipar.
- **Resultado (QGIS 3.34.8):** T3 passou em segundo plano; o plano B **não é necessário** e não foi
  aplicado.

## 8. Testes automatizados (pytest, sem QGIS)

Arquivo `tests/test_validacao.py`, cobrindo `core/validacao.py`:
- `validar_municipio` (rev. 1, mantidos): código válido; espaços; formatos inválidos; UF divergente.
- **`ler_municipios` (novos, decisão do usuário):**
  - `"5300108"` com UF `"53"` → `["5300108"]`.
  - `"5200100, 5200050"` com `"52"` → `["5200100", "5200050"]`.
  - Espaços variados (`" 5200100 ,5200050 "`) → limpos.
  - Duplicados (`"5200100, 5200050, 5200100"`) → `["5200100", "5200050"]`, na ordem digitada.
  - Vírgula sobrando (`"5200100,"`, `",5200100"`) → `["5200100"]`.
  - Vazio, só espaços, `None`, só vírgulas (`", ,"`) → `ValueError`.
  - Um código de outra UF no meio (`"5200100, 5300108"` com `"52"`) → `ValueError` citando DF e GO.
  - Formato inválido no meio (`"5200100, 520005"`) → `ValueError`.
  - Separador errado (`"5200100 5200050"`, `"5200100;5200050"`) → `ValueError`.
- `codigos_filtro` e `estimar_segundos` (rev. 1, mantidos).

**`converter_zip(acrescentar=True)` não entra no pytest:** o `.venv` não tem GDAL, e instalar GDAL
no `.venv` seria uma dependência pesada. Ele é testado só no QGIS (T19, T20, T25) — decisão do usuário.

**Ambiente:** `.venv` na raiz, criado só com `uv venv` e `uv pip install pytest` (sem `uv init`).
Ferramenta de desenvolvimento, não dependência do plugin. Rodar da raiz:
`.venv\Scripts\python -m pytest tests -q`.

## 9. Testes no QGIS (feitos pelo usuário, notebook em `prototipos/`)

Nesta etapa, **só no QGIS 3.x (Qt5)**. A rodada completa no QGIS 4.x (Qt6) fica para antes da
publicação. Nos casos de Goiás, os códigos usados são exemplos; confirme na listagem de GO.

| # | Caso | Esperado |
|---|---|---|
| T1 | Plugin ativado | Provedor "Dados CNEFE" aparece na Caixa de Ferramentas |
| T2 | Desativar/reativar plugin | Provedor some e volta, sem erro nem duplicata |
| T3 | 1 município: 5300108 (DF), tudo marcado, pelo diálogo | Download em 2º plano conclui; ~1,32 mi lidas; camada `cnefe_5300108` carregada; interface responsiva |
| T4 | UF inteira DF | Log com tamanho real e estimativa em `pushWarning`; camada `cnefe_53_DF` |
| T5 | Códigos inválidos: UF errada; vazio; 6 dígitos; com letra; separador `;` | Erro claro, sem acesso à rede |
| T6 | Código com 7 dígitos e UF certa, mas inexistente na listagem | Erro "não encontrado na listagem", antes de qualquer download |
| T7 | Formato padrão do Processing trocado para SHP + saída "camada temporária" | Arquivo temporário é **.gpkg** |
| T8 | `processing.run("dadoscnefe:baixar_enderecos", {..., "OUTPUT": "TEMPORARY_OUTPUT"})` | Retorna caminho **.gpkg** |
| T9 | Saída por "Salvar em GeoPackage…" | Funcionou; provavelmente foi "Salvar em arquivo…" (análise na §14). Valor de `OUTPUT` não confirmado (pendência de baixa prioridade) |
| T10 | Cancelar durante o download (1 município) | Para logo; sem `.part` no cache; sem GPKG |
| T11 | Cancelar durante a conversão (1 município) | Para no lote seguinte; sem GPKG/-wal/-shm |
| T12 | Rodar de novo o mesmo município | "Usando arquivo do cache" no log |
| T13 | Filtros: só nível 4 | Camada só com NV_GEO_COORD = 4 (Brasília: 837) |
| T14 | Modelador: algoritmo → "Adicionar campo" | O modelo encadeia e roda |
| T15 | Em lote: 2 linhas, cada uma com 1 município | Dois GPKGs gerados |
| T16 | UF inteira com códigos preenchidos | Aviso no log; baixa a UF |
| T17 | Barra de progresso com 1 município | Uma barra contínua: download na 1ª metade, conversão na 2ª |
| T18 | Saída para um .gpkg que já existe | Um único `pushWarning` de substituição, no início; arquivo recriado |
| **T19** | **2 municípios de GO** (ex.: `"5200100, 5200050"`) | Camada única `cnefe_GO_2mun`; total gravado = soma das execuções individuais de cada um |
| **T20** | **3 municípios de GO** | Camada `cnefe_GO_3mun`; log "Arquivo i de 3: município …"; barra avança em 6 etapas sem voltar |
| **T21** | **Duplicados**: `"5200100, 5200050, 5200100"` | Tratado como 2 municípios: `cnefe_GO_2mun`, sem feições repetidas (mesmo total de T19) |
| **T22** | Mesmo município duas vezes, sozinho: `"5300108, 5300108"` | Tratado como 1: `cnefe_5300108`, mesmo total de T3 |
| **T23** | **Código de outra UF na lista**: `"5200100, 5300108"` com UF = GO | Erro citando DF e GO, sem acesso à rede |
| **T24** | Um código inexistente no meio da lista | Erro antes do 1º download, listando o(s) código(s) não achado(s) |
| **T25** | **Cancelar no 2º município** (durante o download e, em outra rodada, durante a conversão) | Para; **nenhum** GPKG/-wal/-shm na saída; sem `.part` no cache; o zip do 1º continua no cache |
| **T26** | Saída que já existia + falha antes da 1ª conversão (ex.: T24 apontando para um .gpkg existente) | O arquivo anterior **continua intacto** |
| **T27** | Aviso de tamanho com 3 municípios | Log mostra a soma dos 3 zips e a estimativa pelo total |

Se T3 falhar → aplicar o plano B (§7) e repetir T3, T10, T11 e T25.

## 10. Deixado para quem implementar

- Textos exatos das mensagens e da ajuda (em português, seguindo este documento).
- Formato interno de `ler_municipios`, desde que pura e com os testes da §8.
- Como reaproveitar o laço de `converter_zip` nos dois modos sem duplicar código. A regra: com
  `acrescentar=False` o caminho executado tem de ser exatamente o validado.

## 11. Resumo das decisões

**Do usuário:** aviso só no log + tamanho real via HEAD + tabela na ajuda · plano B NoThreading ·
2,5 s/MB como "estimativa aproximada" · GPKG obrigatório inclusive para temporária · UF obrigatória e
conferida · todos os filtros marcados por padrão · pasta `processamento/` · `tamanho_remoto()` público
sem mexer no privado · `QgsProcessingMultiStepFeedback` + `isCanceled()` entre fases · códigos como
texto de 7 dígitos · saída substituída por inteiro, com aviso · lista vazia de filtro = erro; índice
pela ordem das chaves · **rev. 2:** `MUNICIPIOS` com vários códigos separados por vírgula, duplicados
removidos · listagem uma vez por UF · `converter_zip(acrescentar=False)` sem mudar o comportamento
validado · tudo ou nada em cancelamento/erro · aviso de "já existe" só no início · 2 etapas de
progresso por município · tamanho somado · nomes `cnefe_<código>` / `cnefe_<SIGLA>_<n>mun`.

**Minhas (marcadas para conferência):** abrangência sem padrão · códigos ignorados com aviso em UF
inteira · enums de abrangência e UF como texto e filtros por índice · validações puras em
`core/validacao.py` · erro claro para URI "Salvar em GeoPackage…" · aviso como `pushWarning` só em
UF inteira · `{}` no cancelamento · **rev. 2:** pedaços vazios entre vírgulas ignorados · ordem
digitada mantida · todos os códigos conferidos na listagem antes do 1º download · arquivo anterior
só apagado se a 1ª conversão começou · `apagar_gpkg()` público em `conversao.py` · aviso de 0
feições por arquivo com texto próprio no modo acrescentar, e aviso de camada vazia pelo total no
fim · soma parcial quando alguma HEAD falha.

## 12. Ajustes da aprovação da rev. 1 (30/11/2026)

1. Ajuda e log avisam que a saída é substituída por inteiro (`pushWarning` se já existia).
2. `codigos_filtro`: lista vazia → `ValueError`; índice → código pela ordem das chaves do dicionário.
3. Testes no QGIS só no 3.x nesta etapa; 4.x antes da publicação.
4. `.venv` com `uv venv` + `uv pip install pytest`.
5. O usuário autorizou implementar direto após atualizar este documento (sem plano separado).

## 13. Revisão 2 — vários municípios (30/11/2026)

Mudança de requisito pedida pelo usuário: vários municípios da mesma UF → uma camada única.
Itens 1–8 do pedido incorporados em §5.3, §5.6, §6, §8 e §9:
1. `MUNICIPIO` → `MUNICIPIOS` (códigos separados por vírgula; cada um validado; duplicados removidos;
   lista vazia = erro).
2. Listagem uma vez por UF; para cada código: conferir, baixar, converter na mesma camada.
3. `converter_zip(..., acrescentar=False)`; com `True` acrescenta na camada existente.
4. Tudo ou nada: cancelamento/erro apaga o GPKG; aviso de "já existe" só no início.
5. 2 etapas de progresso por município.
6. Tamanho somado de todos os zips.
7. `cnefe_<código>` (1) / `cnefe_<SIGLA>_<n>mun` (vários).
8. pytest de `ler_municipios`; casos T19–T27 no QGIS.

Aprovada em 30/11/2026; implementação autorizada.

Fechamento da implementação (30/11/2026), aprovado pelo usuário:
- Só `abrangencia == "UF inteira"` (valor exato) leva à UF inteira; qualquer outro valor passa por
  `ler_municipios` e dá erro com lista vazia.
- Caso aceito: se o 1º `converter_zip` falhar logo no início (ex.: zip corrompido no cache), o
  arquivo de saída anterior é apagado mesmo assim (coerente com "substituído por inteiro").

## 14. Ajustes pequenos e análise do T9 (30/11/2026)

**Implementado (pedido do usuário):**
1. Parâmetro `UF` em ordem alfabética: `sorted(...)` só na montagem do parâmetro; `UFS` intocada;
   valores continuam sendo as siglas (static strings).
2. Estimativa de tempo: `formatar_duracao(segundos)` em `core/validacao.py`, com pytest
   (segundos abaixo de 1 min; minutos a partir disso).

**Análise do T9 (sem mudança de código)** — fontes: código do QGIS (`qgsprocessingoutputdestinationwidget.cpp`
e `qgsprocessingparameters.cpp`, ramos release-3_28, 3_34, 3_40 e master) e o código deste plugin.
- A ação "Salvar em GeoPackage…" só é adicionada ao menu para `QgsProcessingParameterFeatureSink`
  (`mParameter->type() == QgsProcessingParameterFeatureSink::typeName() && supportsNonFileBasedOutput()`),
  em todos os ramos lidos. O parâmetro `OUTPUT` daqui é `QgsProcessingParameterVectorDestination`,
  então essa opção **não deveria aparecer** no QGIS 3.34.8 instalado.
- Se ela fosse usada, o valor seria um URI `ogr:dbname='C:/x.gpkg' table="nome" (geom)`.
  `parameterAsOutputLayer` devolve o texto como veio, sem interpretar o `ogr:`, e o algoritmo
  recusaria o valor, porque ele não termina em `.gpkg`.
- Conclusão provável: no T9 foi usado "Salvar em arquivo…" com o tipo GeoPackage. Nesse caso:
  - Caminho usado: o arquivo .gpkg escolhido, exatamente como veio.
  - Nome da camada: o algoritmo **sempre** usa o nome dele (`cnefe_<código>`, `cnefe_<SIGLA>_<n>mun`
    ou `cnefe_<cod>_<SIGLA>`). Esse diálogo não pede nome de camada; se algum nome foi digitado,
    ele não é usado.
  - **GeoPackage existente com outras camadas: TODAS são apagadas.** O 1º `converter_zip`
    (`acrescentar=False`) chama `_apagar_gpkg`, que remove o arquivo inteiro e os -wal/-shm/-journal;
    depois um GPKG novo é criado só com a camada do CNEFE. Há duas proteções:
    - pelo diálogo, o seletor de arquivo do Processing pede confirmação ao substituir um arquivo
      existente (pelo código lido, salvo se o parâmetro tiver o metadado `dontconfirmoverwrite`,
      que não é o caso; confirmar no teste);
    - o log mostra o `pushWarning` "será substituído por inteiro" e a ajuda avisa.
    Em `processing.run()` e no modo em lote **não há confirmação nenhuma**.
  - Se o arquivo estiver aberto no QGIS, `_apagar_gpkg` não consegue apagá-lo e a conversão
    falha com "o arquivo pode estar aberto no QGIS". Nesse caso nada é apagado.
- **Pendente (baixa prioridade):** confirmar no log do T9 o valor de `OUTPUT` (seção de parâmetros
  de entrada), para saber qual opção foi realmente usada.

## 15. Resultados dos testes no QGIS 3.34.8 (30/11/2026) — etapa concluída

| Grupo | Testes | Resultado |
|---|---|---|
| Automáticos, via notebook em `prototipos/` | T1, T5, T6, T8, T12, T13, T16, T18, T19–T27 | Passaram |
| T3 pelo diálogo | T3 | Passou: download em segundo plano, interface responsiva, barra contínua. Plano B (NoThreading) **não é necessário** |
| Checklist manual (segundo o usuário) | T2, T4, T7, T10, T11, T14, T15, T17, T20 | Passaram |
| Saída "Salvar em GeoPackage…" | T9 | Funcionou; provavelmente foi "Salvar em arquivo…" (§14). Valor de `OUTPUT` não confirmado: pendência de baixa prioridade |
| Ajustes da §14 | UF em ordem alfabética; estimativa em segundos/minutos | Confirmados no diálogo |

Testes automatizados sem QGIS: `.venv\Scripts\python -m pytest tests -q` → 42 passed.

Ainda não testado: QGIS 4.x (Qt6), previsto para antes da publicação (§12, item 3).

**Ponto em aberto para a etapa 5 (robustez):** em `processing.run()` e no modo em lote, um GPKG
de saída que já existe e contém outras camadas é apagado **sem confirmação** (no diálogo, o
seletor de arquivo pede confirmação e o log avisa).
