# Etapa 4B — Janela própria do plugin

Data: 30/11/2026 · Status: **IMPLEMENTADO em 30/11/2026, aguardando testes no QGIS** (ver §11).
Desenho aprovado em 30/11/2026, com as decisões minhas como estão e os 3 requisitos técnicos da §10.

## 1. Intenção

Dar ao usuário comum uma janela própria, aberta pelo botão atual da barra, para baixar o CNEFE
escolhendo os municípios **pelo nome**. A janela só monta os parâmetros e executa o algoritmo
`dadoscnefe:baixar_enderecos` da etapa 4. Ela **não duplica** a lógica do core: download, conversão,
validação e "tudo ou nada" continuam no algoritmo.

## 2. Objetivos, não objetivos e anti-objetivos

**Objetivos**
- O botão da barra abre a janela, no lugar da mensagem "Plugin funcionando".
- Campos: abrangência; UF; lista de municípios por nome com caixas de marcar, busca e
  marcar/desmarcar todos; filtros de espécie e nível; arquivo de saída.
- Execução em segundo plano com barra de progresso e botão Cancelar; camada carregada no mapa no fim.
- Confirmação para UF inteira, com tamanho real e tempo estimado.
- Proteção contra apagar camadas de outro GeoPackage (resolve, pela janela, parte do ponto em aberto
  da etapa 4, §15).

**Não objetivos**
- Lembrar as escolhas entre sessões do QGIS.
- Municípios de UFs diferentes numa mesma execução.
- Nomes oficiais de município via API de localidades (os nomes vêm dos arquivos do IBGE, às vezes sem
  acento, ex.: ABADIA DE GOIAS).
- Mudar o algoritmo de Processing ou o core (exceto o pequeno acréscimo da §5.6).
- Proteção contra sobrescrita em `processing.run()` e no modo em lote (continua para a etapa 5).

**Anti-objetivos (o que tornaria a etapa um fracasso mesmo "funcionando")**
- Travar a interface do QGIS ao trocar de UF, consultar tamanho ou executar.
- O usuário ver código de município.
- Inferir UF inteira (ex.: nenhum município marcado virar UF inteira).
- Apagar camadas de um GeoPackage que não são do CNEFE sem o usuário confirmar.
- Entregar camada temporária sem o usuário saber que ela some ao fechar o QGIS.
- Reimplementar na janela algo que o algoritmo ou o core já fazem.

## 3. Restrições (do CLAUDE.md e do pedido)

- QGIS 3.28+ (Qt5) e 4.x (Qt6) no mesmo código; Qt só via `qgis.PyQt`; enums totalmente qualificados;
  `exec()`; sem `.qrc`.
- **Só API pública do QGIS/Qt.**
- Tarefas longas e acesso à rede fora da thread principal.
- Código comentado em português, linha a linha.
- Arquivos novos só em `dados_cnefe/`, `docs/planos/`, `tests/`.

## 4. Abordagens consideradas

**Como montar a janela**

| Abordagem | Prós | Contras | Decisão |
|---|---|---|---|
| **Widgets criados em código Python** (`QDialog`) | Um arquivo; enums qualificados no próprio código (Qt5/Qt6 iguais); comentário linha a linha | Layout só muda editando código | **Escolhida** |
| Layout no Qt Designer (`.ui` + `uic.loadUiType`) | Edição visual | Dois arquivos; XML sem comentário linha a linha; enums no `.ui` são ponto conhecido de diferença Qt5/Qt6 | Descartada |
| Diálogo do Processing com widgets personalizados | Mesma tela para algoritmo e botão | Depende de classes pouco documentadas e instáveis; fere "só API pública" | Descartada |

**Decisões do usuário sobre o comportamento (já tomadas)**

| Tema | Decisão |
|---|---|
| Durante a execução | Janela **fica aberta e não modal**, campos travados, barra + Cancelar; fechar no meio pergunta se quer cancelar |
| Listagem de municípios | Em `QgsTask`, com cache em memória por UF |
| Tamanho para a confirmação de UF inteira | HEAD em segundo plano |
| Execução do algoritmo | `QgsProcessingAlgRunnerTask` |
| Algoritmo na Caixa de Ferramentas | **Continua visível** (o modo em lote pela interface depende dela) |
| Saída | Campo vazio = GPKG temporário, com avisos (§6.4) |
| Código do município | **Nunca exibido**; só o nome; código guardado dentro do item |

## 5. Desenho

### 5.1 Arquivos

| Arquivo | Situação | Conteúdo |
|---|---|---|
| `dados_cnefe/janela/__init__.py` | novo | vazio (comentário de cabeçalho) |
| `dados_cnefe/janela/janela_cnefe.py` | novo | a janela (`QDialog`) e as tarefas em segundo plano |
| `dados_cnefe/plugin.py` | alteração | `run()` abre/traz a janela para a frente; `unload()` encerra a janela |
| `dados_cnefe/core/listagem.py` | acréscimo | `chave_sem_acento()` pública, que só chama `_chave_sem_acento` |
| `dados_cnefe/core/validacao.py` | acréscimo | `camadas_a_apagar(nomes)` (função pura, §6.3) |
| `tests/test_validacao.py` | acréscimo | testes de `camadas_a_apagar` |

Nenhuma mudança em `algoritmo_baixar.py`, `provedor.py`, `conversao.py`, `download.py`.

### 5.2 Layout

```
┌ Dados CNEFE ───────────────────────────────────────────────┐
│ Abrangência:  ( ) Município   ( ) UF inteira               │
│ UF:           [ Escolha a UF        ▼]  (AC, AL, AM, ...)  │
│ ┌ Municípios ───────────────────────────────────────────┐  │
│ │ Buscar: [ são                              ]          │  │
│ │ [Marcar todos]  [Desmarcar todos]     3 de 246 marcados│ │
│ │ ┌──────────────────────────────────────────────────┐ │  │
│ │ │ [x] SÃO DOMINGOS                                  │ │  │
│ │ │ [ ] SÃO FRANCISCO DE GOIÁS                        │ │  │
│ │ │ [x] SÃO JOÃO D'ALIANÇA                            │ │  │
│ │ │ ...                                               │ │  │
│ │ └──────────────────────────────────────────────────┘ │  │
│ └───────────────────────────────────────────────────────┘  │
│ ┌ Espécies de endereço ──┐ ┌ Níveis de geocodificação ───┐ │
│ │ [x] 1 – Domicílio part.│ │ [x] 1 – Endereço – original │ │
│ │ [x] 2 – Domicílio col. │ │ [x] 2 – Endereço – modific. │ │
│ │ ... (8)                │ │ ... (6)                     │ │
│ └────────────────────────┘ └─────────────────────────────┘ │
│ Saída: [ [Salvar em camada temporária]           ] [...]   │
│ ─────────────────────────────────────────────────────────  │
│ Baixando 5200100_ABADIÂNIA.zip... (última mensagem do log) │
│ [██████████████░░░░░░░░░░░░░░░░░]  45 %                    │
│                              [Executar] [Cancelar] [Fechar]│
└────────────────────────────────────────────────────────────┘
```

- **Abrangência:** dois botões de opção, **nenhum marcado ao abrir** (decisão minha: segue a regra
  "abrangência explícita"; Executar fica desativado até escolher).
- **UF:** caixa de seleção com as 27 siglas em ordem alfabética (`sorted` sobre `UFS`, como no
  algoritmo) e um item inicial vazio "Escolha a UF".
- **Municípios:** `QListWidget` com itens marcáveis. Texto = nome (como vem do IBGE, decodificado).
  Código guardado no próprio item (`Qt.ItemDataRole.UserRole`). Ordem alfabética ignorando acentos
  (já vem assim de `listar_municipios`).
- **Filtros:** dois grupos de caixas de marcar, todas marcadas ao abrir. Rótulos
  `"código – descrição"`, os mesmos do algoritmo (o código do filtro não é código de município).
- **Saída:** `QgsFileWidget` em modo "salvar arquivo", filtro "GeoPackage (*.gpkg)". Quando vazio,
  mostra `[Salvar em camada temporária]` (texto de espera dentro do campo; decisão do usuário).
- **Status:** uma linha com a última mensagem do algoritmo e a barra de progresso.
- **Botões:** Executar, Cancelar (só ativo durante a execução), Fechar.

### 5.3 Estados da janela

| Estado | O que está ativo |
|---|---|
| Inicial | Abrangência, UF, filtros, saída, Fechar. Lista vazia com o texto "Escolha a UF" |
| Carregando municípios | Lista mostra "Carregando municípios de GO…"; o resto continua usável |
| Falha na listagem | Lista mostra a mensagem de erro + botão "Tentar de novo" (decisão minha) |
| Pronto | Executar ativo se: abrangência escolhida, UF escolhida, (UF inteira **ou** ≥ 1 município marcado), ≥ 1 espécie e ≥ 1 nível (decisão minha) |
| Consultando tamanho (UF inteira) | Campos travados; status "Consultando tamanho do arquivo…" |
| Executando | Campos e Executar travados; Cancelar ativo; barra e status atualizando |
| Concluído | Volta ao "Pronto"; status "Concluído: N feições" (decisão minha: a janela continua aberta para outra execução) |

- **UF inteira:** lista, busca e botões de marcação ficam **desativados** (decisão minha).
- **Trocar de UF** limpa as marcações (os municípios são de outra UF; decisão minha).
- **Trocar de abrangência** não apaga as marcações.

### 5.4 Lista de municípios: carregamento sem travar

- Ao escolher a UF com abrangência "Município" (ou ao mudar para "Município" com UF já escolhida):
  1. Se a UF está no **cache em memória** (dicionário sigla → lista, válido enquanto o plugin estiver
     carregado), preenche na hora.
  2. Senão, cria uma `QgsTask.fromFunction(...)` que chama `listar_municipios(cod_uf, sigla)` e a
     adiciona ao `QgsApplication.taskManager()`. A janela guarda a referência da tarefa (evita coleta
     de lixo).
  3. No fim da tarefa (callback na thread principal): guarda no cache; **só preenche a lista se a UF
     da tarefa ainda for a UF escolhida** (o usuário pode ter trocado de UF no meio; resultados velhos
     são descartados).
- UF inteira não dispara a listagem.
- `listar_municipios` usa `QgsBlockingNetworkRequest`, que foi feito para rodar fora da thread
  principal e respeita o proxy.

### 5.5 Busca e marcação

- **Busca:** a cada tecla, esconde os itens cujo nome não contém o texto. Comparação **sem acento e
  sem diferenciar maiúsculas** (`chave_sem_acento` nos dois lados; decisão minha).
- **Marcar todos / Desmarcar todos:** agem **só nos itens visíveis** (decisão minha: buscar "SÃO" e
  marcar todos marca só os "São …"). Itens escondidos mantêm a marcação.
- **Contador:** "N de M marcados" (M = total da UF, não só os visíveis).

### 5.6 Acréscimo no core

- `listagem.py`: `chave_sem_acento(nome)` pública, que só chama `_chave_sem_acento` (mesmo padrão
  de `tamanho_remoto`/`apagar_gpkg`). `_chave_sem_acento` não muda.
- `validacao.py`: `camadas_a_apagar(nomes)` → lista dos nomes que **não** começam com `"cnefe_"`,
  na ordem recebida. Pura, testada com pytest.

## 6. Execução

### 6.1 Ao clicar Executar (ordem das verificações)

1. **Saída:** se o campo não estiver vazio e não terminar em `.gpkg`, acrescentar `.gpkg`
   (`QgsFileUtils.ensureFileNameHasExtension`, decisão minha).
2. **Arquivo carregado no mapa** (§6.3a): pergunta se pode remover as camadas do mapa; "Não" →
   volta ao estado Pronto.
3. **Arquivo existente** (§6.3): pode pedir confirmação; "Não" → volta ao estado Pronto.
4. **UF inteira** (§6.2): consulta tamanho e pede confirmação; "Não" → volta ao estado Pronto.
5. Monta os parâmetros (§6.5) e inicia a execução (§6.6).

### 6.3a Arquivo de saída carregado no mapa (pedido do usuário)

- Só quando o campo tem um caminho e o arquivo existe.
- Procura no projeto (`QgsProject.instance().mapLayers()`) as camadas cuja fonte é esse arquivo:
  caminho obtido por `QgsProviderRegistry.instance().decodeUri(camada.providerType(),
  camada.source())["path"]`, comparado com o caminho de saída depois de normalizar os dois
  (`os.path.normcase(os.path.abspath(...))`).
- Se houver: `QMessageBox` Sim/Não, padrão "Não": "O arquivo X está em uso por estas camadas do
  mapa: a, b. Para substituí-lo, elas precisam ser removidas do mapa. Remover e continuar?".
  Sim → `QgsProject.instance().removeMapLayers(ids)` e segue para §6.3. Não → volta ao estado Pronto.
- **Arquivo ainda preso:** o QGIS pode segurar o arquivo alguns segundos depois de remover a camada
  (já observado na etapa 3), ou outro programa pode estar usando o arquivo. Nesse caso o algoritmo
  falha com "o arquivo pode estar aberto no QGIS". A janela detecta assim: a execução falhou (não foi
  cancelada), o arquivo de saída existia antes e **continua existindo** depois. Então mostra o erro
  com a sugestão: "O arquivo X continua em uso e não pôde ser substituído. Escolha outro nome de
  arquivo ou tente de novo em alguns segundos." (decisão minha: não depender do texto da mensagem
  de erro).

### 6.2 Confirmação de UF inteira

- Trava os campos, cria uma `QgsTask.fromFunction(...)` que chama `tamanho_remoto(url_zip_uf(...))`.
- No fim, `QMessageBox` com Sim/Não:
  - "UF inteira: GO. Zip de 120,4 MB. Tempo de conversão – estimativa aproximada: ~5 min
    (não inclui o download; filtros seletivos tendem a ser mais rápidos). Continuar?"
  - Tempo por `formatar_duracao(estimar_segundos(tamanho))` (funções da etapa 4).
  - Se o tamanho for desconhecido: "Tamanho do arquivo no servidor: desconhecido."
  - **Se a saída for temporária** (decisão do usuário): acrescenta "A saída é uma camada temporária:
    o arquivo será apagado ao fechar o QGIS."

### 6.3 Arquivo de saída que já existe (decisão do usuário)

- Só quando o campo tem um caminho e o arquivo existe.
- Lê os nomes das camadas pela API do QGIS: `QgsProviderRegistry.instance().querySublayers(caminho)`
  → `name()` de cada uma (decisão minha: API pública, sem mexer no estado de exceções do GDAL).
- `camadas_a_apagar(nomes)`:
  - Lista vazia → segue sem perguntar (o seletor de arquivo já pede confirmação de substituição, e o
    algoritmo avisa no log).
  - Lista com nomes → `QMessageBox` de aviso com Sim/Não, **"Não" como padrão**: "O arquivo X já
    existe e será substituído por inteiro. Estas camadas serão APAGADAS: a, b, c. Continuar?"
- Arquivo existe mas não dá para ler as camadas (corrompido ou não é GPKG) → mesma pergunta com
  "Não foi possível ler as camadas do arquivo; ele será substituído por inteiro." (decisão minha).

### 6.4 Saída temporária (decisão do usuário)

- Campo vazio → `OUTPUT = "TEMPORARY_OUTPUT"` (`QgsProcessing.TEMPORARY_OUTPUT`); o provedor garante
  `.gpkg`.
- Aviso no campo vazio: `[Salvar em camada temporária]`.
- Aviso na confirmação de UF inteira (§6.2).
- Ao terminar: mensagem na barra do QGIS (nível aviso, sem sumir sozinha): "A camada cnefe_… está
  num arquivo temporário e será apagada ao fechar o QGIS. Para guardar: Exportar > Salvar feições
  como…".

### 6.5 Parâmetros enviados ao algoritmo

| Parâmetro | Valor |
|---|---|
| `ABRANGENCIA` | `"Município"` ou `"UF inteira"` (o texto das opções do algoritmo) |
| `UF` | sigla |
| `MUNICIPIOS` | códigos dos itens marcados, juntados com `","` (vazio em UF inteira) |
| `ESPECIES` / `NIVEIS` | índices das caixas marcadas, na ordem das chaves de `ESPECIES` / `NIVEIS_GEOCODIFICACAO` |
| `OUTPUT` | caminho escolhido ou `TEMPORARY_OUTPUT` |

A janela não valida códigos nem filtros por conta própria: os valores vêm de listas fechadas, e o
algoritmo valida tudo de novo. Os textos `"Município"`/`"UF inteira"` são importados das constantes
`MUNICIPIO`/`UF_INTEIRA` de `algoritmo_baixar.py` (não repetir as strings), e os filtros vêm de
`ESPECIES`/`NIVEIS_GEOCODIFICACAO` em `constantes.py`.

### 6.6 Execução, progresso e cancelamento

- Algoritmo: `QgsApplication.processingRegistry().algorithmById("dadoscnefe:baixar_enderecos")`.
- Contexto: `QgsProcessingContext()` com `setProject(QgsProject.instance())`.
- **Feedback e threads (requisito do usuário, §10.1):** o feedback é chamado **na thread do
  algoritmo** e **nunca toca em widgets**. Ele é uma subclasse de `QgsProcessingFeedback` com sinais
  próprios (`pyqtSignal` importado de `qgis.PyQt.QtCore`), por exemplo `mensagem = pyqtSignal(str)`
  e `progresso = pyqtSignal(float)`. As sobrescritas de `pushInfo`/`pushWarning`/`reportError` e
  `setProgress` **só emitem o sinal** e chamam a implementação da classe base.
  - Os sinais são ligados a **métodos da janela** decorados com `@pyqtSlot(...)`. A janela vive na
    thread principal, então a conexão automática vira conexão em fila e o método roda na thread
    principal. É lá, e só lá, que a barra, a linha de status e a mensagem de erro são atualizadas.
  - Não ligar os sinais a funções soltas ou `lambda`: assim o código rodaria na thread de quem emite.
  - O feedback é criado na thread principal, antes de iniciar a tarefa.
- `QgsProcessingAlgRunnerTask(alg, parametros, contexto, feedback)` adicionada ao
  `taskManager()`.
- **Referências vivas (requisito do usuário, §10.2):** a tarefa, o contexto e o feedback ficam como
  **atributos da janela** (`self._tarefa`, `self._contexto`, `self._feedback`) do início até o fim da
  execução (o sinal `executed` já tratado). Só depois são zerados. O mesmo vale para a `QgsTask` da
  listagem e a da consulta de tamanho (`self._tarefa_listagem`, `self._tarefa_tamanho`).
- Barra: sinal de progresso do feedback → método da janela → `QProgressBar`.
- **Cancelar:** `feedback.cancel()`. Status "Cancelando…"; ao terminar, "Cancelado". O algoritmo já
  apaga a saída parcial.
- **Fim (`executed(sucesso, resultados)`):**
  - Sucesso: abre `resultados["OUTPUT"]` como `QgsVectorLayer` (provedor `ogr`); o nome é o da camada
    dentro do GPKG, lido por `querySublayers` (decisão minha: `cnefe_…`). Adiciona ao projeto. Status
    "Concluído: N feições" (`featureCount()`). Se temporária, aviso da §6.4.
  - Falha não cancelada: `QMessageBox` de erro com a última mensagem de erro recebida pelo feedback
    (`reportError`, também encaminhado pelo sinal) ou um texto genérico.
  - Em todos os casos: destrava a janela.

### 6.7 Fechar a janela e desativar o plugin

- **Uma janela por vez:** o plugin guarda a instância; clicar no botão com ela aberta só a traz para
  a frente (decisão minha).
- **Fechar durante a execução** (decisão do usuário): pergunta "Cancelar a execução em andamento?".
  Sim → `feedback.cancel()` e esconde a janela (a instância continua viva para receber o fim da
  tarefa). Não → a janela continua aberta.
- **Fechar sem execução:** esconde a janela; as escolhas ficam até o plugin ser desativado.
- **Desativar/recarregar o plugin (`unload`) e fechar o QGIS** (requisito do usuário, §10.3): um
  método de encerramento da janela **cancela antes** a execução (`feedback.cancel()`), a tarefa de
  listagem e a de tamanho (`cancel()` das `QgsTask`), desliga os sinais do feedback da janela e só
  então fecha e libera a janela.
  - `unload()` chama esse método antes de remover o botão e o provedor.
  - Fechar o QGIS: o plugin liga `QgsApplication.instance().aboutToQuit` ao mesmo método, e
    desliga essa conexão no `unload` (decisão minha).
  - Ver testes J20, J25 e J26.

### 6.8 `plugin.py`

- `run()`: cria a janela na primeira vez (pai = janela principal do QGIS), depois `show()`,
  `raise_()`, `activateWindow()`.
- `unload()`: chama o encerramento da janela (§6.7) antes de remover botão e provedor.

## 7. Testes

### 7.1 pytest (sem QGIS)

`tests/test_validacao.py`, `camadas_a_apagar`:
- `[]` → `[]`.
- `["cnefe_5300108"]` → `[]`.
- `["cnefe_GO_3mun", "rios", "lotes"]` → `["rios", "lotes"]` (ordem mantida).
- `["CNEFE_x"]` → `["CNEFE_x"]` (prefixo com minúsculas exatas; decisão minha, pois os nomes gerados
  pelo algoritmo são sempre minúsculos).
- `["cnefe"]` (sem o `_`) → `["cnefe"]`.

### 7.2 No QGIS 3.x (notebook/manual, pelo usuário)

| # | Caso | Esperado |
|---|---|---|
| J1 | Clicar no botão da barra | Janela abre; não aparece mais "Plugin funcionando" |
| J2 | Clicar de novo com a janela aberta | Mesma janela vem para a frente |
| J3 | Abrangência e UF não escolhidas | Executar desativado |
| J4 | Município + GO | "Carregando…", depois 246 nomes em ordem alfabética, **sem código**; QGIS não trava |
| J5 | GO → DF → GO | Volta para GO na hora (cache); marcações de GO limpas ao trocar |
| J6 | Trocar de UF rápido várias vezes | Lista final é da última UF escolhida |
| J7 | Sem internet ao escolher UF | Mensagem de erro + "Tentar de novo"; com a internet de volta, carrega |
| J8 | Busca "sao" e "SÃO" | Mesmos resultados (ignora acento e maiúsculas) |
| J9 | Buscar "são", Marcar todos, limpar busca | Só os "São …" marcados; contador correto |
| J10 | UF inteira | Lista, busca e botões de marcação desativados; Executar ativo |
| J11 | Desmarcar todas as espécies | Executar desativado |
| J12 | UF inteira DF | Pergunta com tamanho e tempo; "Não" não executa; "Sim" executa |
| J13 | UF inteira com saída temporária | Pergunta inclui o aviso de temporário |
| J14 | 2 municípios de GO, saída em arquivo novo | Barra avança, status muda; camada `cnefe_GO_2mun` carregada; "Concluído: N feições" |
| J15 | Saída vazia (temporária) | Campo mostra `[Salvar em camada temporária]`; no fim, camada carregada + aviso na barra do QGIS |
| J16 | Saída com caminho sem extensão | Vira `.gpkg` |
| J17 | Saída = GPKG existente com camada "rios" | Aviso lista "rios" como APAGADA; "Não" (padrão) não executa |
| J18 | Saída = GPKG existente só com `cnefe_…` | Executa sem a pergunta extra |
| J19 | Cancelar durante download e durante conversão | Status "Cancelado"; nenhuma camada carregada; sem arquivo de saída |
| J20 | Desativar o plugin durante a execução | Sem erro Python; execução cancelada |
| J21 | Fechar a janela durante a execução | Pergunta; "Não" mantém; "Sim" cancela e esconde |
| J22 | Interface durante uma execução longa | Mapa e menus do QGIS usáveis (janela não modal) |
| J23 | Erro no algoritmo (ex.: arquivo de saída aberto no QGIS) | Caixa de erro com a mensagem; janela destravada |
| J24 | Algoritmo pela Caixa de Ferramentas e em lote | Continua funcionando como na etapa 4 |
| J25 | **Recarregar o plugin no meio de um download** (Plugin Reloader) | Sem erro Python nem travamento; download cancelado; sem `.part` no cache; sem arquivo de saída; plugin volta a funcionar |
| J26 | Fechar o QGIS no meio de um download | QGIS fecha sem erro Python; sem `.part` no cache |
| J27 | Recarregar o plugin enquanto a lista de municípios carrega | Sem erro Python; nenhuma janela "fantasma" preenchida depois |
| J28 | Clique duplo rápido em Executar | Uma única execução (botão travado no 1º clique) |
| J29 | Texto na busca e troca de UF | A lista da nova UF já aparece filtrada pelo texto atual |
| J30 | Rodar de novo para o mesmo arquivo, com a camada resultante ainda no mapa | Pergunta listando a camada; "Não" não executa; "Sim" remove do mapa e executa (ou cai em J31) |
| J31 | Arquivo de saída aberto em outro programa (ou ainda preso pelo QGIS) | Erro com a sugestão de escolher outro nome; janela destravada; arquivo original intacto |

A rodada no QGIS 4.x (Qt6) fica para antes da publicação, como na etapa 4.

## 8. Deixado para quem implementar

- Espaçamentos, tamanhos e textos exatos (em português, seguindo este documento).
- Como organizar a classe da janela em métodos curtos (um por responsabilidade).
- Detalhes da assinatura de `QgsTask.fromFunction` e do callback `on_finished` na API Python.

## 9. Resumo das decisões

**Do usuário:** janela aberta e não modal durante a execução; fechar no meio pergunta se cancela ·
listagem em `QgsTask` com cache por UF · HEAD em segundo plano · `QgsProcessingAlgRunnerTask` ·
algoritmo continua na Caixa de Ferramentas · campo vazio = temporária, com aviso no campo, na barra do
QGIS ao terminar e na confirmação de UF inteira · aviso das camadas não `cnefe_` que serão APAGADAS,
só continuando com confirmação · sem nome de arquivo sugerido · só o nome do município, com o código
guardado no item · widgets em código Python.

**Minhas (marcadas para conferência):** abrangência sem opção marcada ao abrir · busca sem acento e
sem diferenciar maiúsculas, via `chave_sem_acento` pública · marcar/desmarcar só nos visíveis ·
contador "N de M" · UF inteira desativa a lista · trocar de UF limpa marcações · falha na listagem com
"Tentar de novo" · regras do botão Executar · janela continua aberta depois de concluir · escolhas não
lembradas entre sessões · uma janela por vez · `unload` cancela tudo · nome da camada = nome dentro
do GPKG · `.gpkg` acrescentado se faltar · camadas lidas por `querySublayers` · arquivo ilegível
também pede confirmação · prefixo `cnefe_` exato (minúsculas) · feedback que encaminha as mensagens
para a linha de status · rótulos dos filtros com código (são códigos de filtro, não de município) ·
`aboutToQuit` ligado ao encerramento da janela.

## 10. Requisitos técnicos da aprovação (30/11/2026)

1. **Thread:** o feedback roda na thread do algoritmo e não toca em widgets. Ele emite sinais Qt
   (`pyqtSignal` via `qgis.PyQt`) ligados a métodos `@pyqtSlot` da janela. Isso vale para mensagens
   e progresso (§6.6).
2. **Referências:** tarefa, contexto e feedback ficam como atributos da janela durante toda a
   execução. O mesmo vale para as `QgsTask` de listagem e de tamanho (§6.6).
3. **Encerramento:** `unload` e fechamento do QGIS cancelam a listagem e a execução antes de
   destruir a janela. Testes J25 (recarregar o plugin no meio de um download), J26 e J27 (§6.7, §7.2).

## 11. Implementação (30/11/2026)

Plano seguido: [etapa-4b-plano-implementacao.md](etapa-4b-plano-implementacao.md). Sem commit.

**Desvios do desenho (decisões tomadas durante a implementação):**
- Nomes das camadas de um GPKG (§6.3 e nome da camada carregada) lidos com `ogr.Open` e
  fechamento explícito, em vez de `querySublayers`: o pool de conexões OGR do QGIS pode deixar o
  arquivo preso justamente antes de o algoritmo precisar apagá-lo.
- Tarefas de listagem guardadas num dicionário sigla → tarefa (não um atributo único), para que trocar
  de UF no meio de uma listagem não deixe a tarefa anterior sem referência. O callback recebe a sigla
  por `functools.partial`; tarefa cancelada pelo QGIS libera a UF para "Tentar de novo".
- Contexto e feedback da execução ficam vivos até a próxima execução ou o encerramento (não são
  zerados no fim): a tarefa C++ guarda referência ao contexto.
- `encerrar()` cancela e espera a execução por até 15 s (`waitForFinished`); se não terminar,
  mantém tarefa/contexto/feedback numa lista do módulo. Custo: a interface pode parar até 15 s ao
  desativar o plugin ou fechar o QGIS no meio de uma conversão grande.
- Consulta de tamanho identificada por número: Cancelar ou fechar durante a consulta descarta a
  resposta que ainda vai chegar.
- O aviso de saída temporária usa `qgis.utils.iface.messageBar()` (a janela não recebe `iface`).

**Correção: barra de progresso parada antes de 100% (30/11/2026).**
- **Causa:** `QgsFeedback.setProgress()` ignora um valor repetido (só emite `progressChanged` quando
  o valor muda), e o `QgsProcessingMultiStepFeedback` não zera o próprio progresso ao trocar de etapa
  (`setCurrentStep`). Depois de um download real (que termina em `setProgress(100)`), o
  `setProgress(100)` final de uma conversão pequena (sem lotes intermediários) era ignorado, e a barra
  parava no início da última etapa (50% com 1 município; (2n−1)/2n com n). Reproduzido com o Python
  do QGIS 3.34.8: último valor 50,0 antes, 100,0 depois.
- **Correção:** em `algoritmo_baixar.py`, toda troca de etapa passa por `_iniciar_etapa(multi, etapa)`,
  que chama `setCurrentStep(etapa)` e depois `setProgress(0)`. Na janela, a barra vai a 100% ao
  concluir com sucesso e volta a 0% ao cancelar ou dar erro.
- **Aviso:** NÃO remover `_iniciar_etapa` nem trocá-la por `setCurrentStep` direto. Parece
  redundante, mas sem o `setProgress(0)` o bug volta.

**Verificado sem QGIS:** pytest 47 passed; `py_compile` em todos os arquivos alterados.
**Pendente:** testes J1–J31 no QGIS 3.x (as paradas 1 e 2 foram liberadas sem resultados relatados).
