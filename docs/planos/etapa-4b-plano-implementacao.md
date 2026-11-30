# Etapa 4B — Janela própria: plano de implementação

> **Execução:** implementar tarefa por tarefa nesta sessão (superpowers:executing-plans).
> Sem subagentes de implementação (regra do CLAUDE.md). Passos com caixas `- [ ]`.
> **Sem commit em nenhuma tarefa:** commit só quando o usuário pedir.
> **Paradas para teste no QGIS (pedido do usuário):** depois da Tarefa 3 (janela + lista de
> municípios) e depois da Tarefa 4 (execução). Em cada parada, listar o que testar e esperar o
> retorno antes de seguir.

**Objetivo:** uma janela não modal, aberta pelo botão da barra, que escolhe municípios por nome e
executa `dadoscnefe:baixar_enderecos` em segundo plano.

**Arquitetura:** um `QDialog` montado em código Python (`dados_cnefe/janela/janela_cnefe.py`). A rede
(listagem, HEAD) roda em `QgsTask.fromFunction`. A execução roda em `QgsProcessingAlgRunnerTask`, com
um feedback que só emite sinais; os sinais são ligados a slots da janela, na thread principal. O core e
o algoritmo não mudam, exceto dois acréscimos pequenos.

**Tecnologia:** PyQGIS (3.28+ / 4.x), `qgis.PyQt`, `qgis.gui.QgsFileWidget`, pytest no `.venv` (só
para funções puras).

**Desenho:** [etapa-4b-janela.md](etapa-4b-janela.md). Ler junto; em conflito, vale o desenho.

## Restrições globais

- Compatível com QGIS 3.28+ (Qt5) e 4.x (Qt6) no mesmo código.
- Qt só via `qgis.PyQt`; enums totalmente qualificados (ex.: `Qt.ItemDataRole.UserRole`,
  `Qt.CheckState.Checked`, `QMessageBox.StandardButton.No`); `exec()`, nunca `exec_()`.
- Só API pública do QGIS/Qt; zero dependências externas.
- Código comentado em português, linha a linha.
- Widgets só são tocados na thread principal.
- O usuário nunca vê código de município.
- Arquivos novos só em `dados_cnefe/`, `docs/planos/`, `tests/`.
- Testes pytest: `.venv\Scripts\python -m pytest tests -q` (da raiz).

## Foco da revisão

Situações que o desenho implica e que são as mais prováveis de dar problema. Cada uma tem teste na
tarefa indicada:
1. **Saída = arquivo de uma camada que já está aberta no mapa** (rodar de novo com o mesmo arquivo).
   Esperado: pergunta para remover as camadas do mapa; se o arquivo continuar preso, erro com
   sugestão de outro nome, janela destravada → Tarefa 5, J30/J31 (e J23 na Tarefa 4).
2. **Trocar de UF rápido** enquanto a listagem anterior ainda carrega. Esperado: a lista final é a da
   última UF → Tarefa 3, J6.
3. **Recarregar o plugin** no meio da listagem ou do download. Esperado: sem erro Python, nada
   preenchido depois → Tarefa 6, J25/J27.
4. **Clique duplo em Executar.** Esperado: uma única execução (botão travado no 1º clique) →
   Tarefa 4, J28.
5. **Texto na busca ao trocar de UF.** Esperado: a nova lista já aparece filtrada pelo texto atual →
   Tarefa 3, J29.

---

### Tarefa 1: acréscimos no core

**Arquivos:**
- Modificar: `dados_cnefe/core/validacao.py` (fim do arquivo)
- Modificar: `dados_cnefe/core/listagem.py` (depois de `_chave_sem_acento`)
- Teste: `tests/test_validacao.py`

**Interfaces:**
- Produz: `camadas_a_apagar(nomes: list[str]) -> list[str]`; `chave_sem_acento(nome: str) -> str`.

- [ ] **Passo 1: escrever os testes que falham** em `tests/test_validacao.py` (acrescentar
  `camadas_a_apagar` ao import):

```python
@pytest.mark.parametrize("nomes, esperado", [
    ([], []),
    (["cnefe_5300108"], []),
    (["cnefe_GO_3mun", "rios", "lotes"], ["rios", "lotes"]),
    (["CNEFE_x"], ["CNEFE_x"]),
    (["cnefe"], ["cnefe"]),
])
def test_camadas_a_apagar(nomes, esperado):
    assert camadas_a_apagar(nomes) == esperado
```

- [ ] **Passo 2: rodar e ver falhar.** `.venv\Scripts\python -m pytest tests -q` → `ImportError`
  com `camadas_a_apagar`.
- [ ] **Passo 3: implementar** `camadas_a_apagar(nomes)` em `validacao.py`: nomes que não começam
  com `"cnefe_"`, na ordem recebida.
- [ ] **Passo 4: implementar** `chave_sem_acento(nome)` em `listagem.py`: só devolve
  `_chave_sem_acento(nome)`. `_chave_sem_acento` não muda.
- [ ] **Passo 5: rodar.** pytest → 47 passed (42 + 5). `py_compile` nos dois arquivos sem erro.

---

### Tarefa 2: janela estática, botão e estados

**Arquivos:**
- Criar: `dados_cnefe/janela/__init__.py` (só comentário de cabeçalho)
- Criar: `dados_cnefe/janela/janela_cnefe.py`
- Modificar: `dados_cnefe/plugin.py` (`__init__`, `run`, `unload`)

**Interfaces:**
- Consome: `UFS`, `ESPECIES`, `NIVEIS_GEOCODIFICACAO` (`core/constantes.py`); `MUNICIPIO`,
  `UF_INTEIRA` (`processamento/algoritmo_baixar.py`).
- Produz: `class JanelaCnefe(QDialog)` com `__init__(self, parent=None)` e
  `encerrar(self) -> None` (nesta tarefa só fecha; completado na Tarefa 6);
  `_atualizar_estado(self) -> None` (recalcula o que fica ativo; chamado por toda mudança de campo).
  No `plugin.py`: atributo `self.janela = None`.

- [ ] **Passo 1: montar o layout da §5.2 do desenho** em `JanelaCnefe.__init__`:
  - `QRadioButton` "Município" / "UF inteira" num `QButtonGroup`, nenhum marcado.
  - `QComboBox` de UF: 1º item "Escolha a UF" (sem dado), depois `sorted(sigla for _, sigla, _ in UFS)`.
  - Grupo "Municípios": `QLineEdit` de busca, botões "Marcar todos"/"Desmarcar todos", `QLabel`
    contador, `QListWidget`, `QLabel` de mensagem da lista e botão "Tentar de novo" (escondido).
  - Grupos "Espécies de endereço" e "Níveis de geocodificação": um `QCheckBox` por item, rótulo
    `f"{codigo} – {descricao}"`, todos marcados; guardar as listas `self._caixas_especies` e
    `self._caixas_niveis` na ordem das chaves dos dicionários.
  - `QgsFileWidget` com `setStorageMode(QgsFileWidget.StorageMode.SaveFile)`,
    `setFilter("GeoPackage (*.gpkg)")` e `lineEdit().setPlaceholderText("[Salvar em camada temporária]")`.
  - `QLabel` de status, `QProgressBar` (0–100), botões Executar, Cancelar (desativado), Fechar.
  - `setWindowTitle("Dados CNEFE")`; `setModal(False)`.
- [ ] **Passo 2: implementar `_atualizar_estado()`** com as regras da §5.3:
  Executar ativo só com abrangência marcada, UF escolhida, (UF inteira ou ≥ 1 município marcado),
  ≥ 1 espécie e ≥ 1 nível, e nenhuma execução em andamento. Com UF inteira, desativa busca, lista e
  botões de marcação. Ligar `toggled`/`currentIndexChanged`/`stateChanged` dos campos a ele.
- [ ] **Passo 3: `plugin.py`:** `run()` cria `JanelaCnefe(self.iface.mainWindow())` na 1ª vez e
  depois `show()`, `raise_()`, `activateWindow()`. `unload()` chama `self.janela.encerrar()` (se
  existir), zera a referência, e só então remove botão e provedor. Remover a mensagem
  "Plugin funcionando".
- [ ] **Passo 4: verificar.** `py_compile` nos arquivos sem erro; pytest continua 47 passed.
  No QGIS (usuário): J1, J2, J3, J10 (parte visual), J11.

---

### Tarefa 3: lista de municípios (tarefa em segundo plano, cache, busca, marcação)

**Arquivos:**
- Modificar: `dados_cnefe/janela/janela_cnefe.py`

**Interfaces:**
- Consome: `listar_municipios(cod_uf, sigla, feedback=None) -> list[dict]` (`codigo`, `nome`, `url`);
  `chave_sem_acento(nome)` (Tarefa 1).
- Produz: `self._cache_municipios: dict[str, list[dict]]` (sigla → lista);
  `self._tarefa_listagem: QgsTask | None`; `_codigos_marcados(self) -> list[str]` (códigos dos itens
  marcados, na ordem da lista).

- [ ] **Passo 1: carregar ao escolher UF/abrangência Município:** se a sigla está em
  `self._cache_municipios`, preencher; senão, mostrar "Carregando municípios de {sigla}…", criar
  `QgsTask.fromFunction(descricao, funcao, cod_uf, sigla, on_finished=self._ao_listar)` (a função
  recebe a tarefa como 1º argumento e chama `listar_municipios(cod_uf, sigla)`), guardar em
  `self._tarefa_listagem`, guardar a sigla pedida e adicionar ao `QgsApplication.taskManager()`.
- [ ] **Passo 2: `_ao_listar(self, excecao, resultado=None)`** (roda na thread principal): zera
  `self._tarefa_listagem`. Com exceção: mostra a mensagem e o botão "Tentar de novo". Com resultado:
  guarda no cache e **só preenche se a sigla pedida for a escolhida agora**.
- [ ] **Passo 3: preencher a lista:** um `QListWidgetItem` por município, texto = `nome`,
  `setData(Qt.ItemDataRole.UserRole, codigo)`, marcável, desmarcado. Trocar de UF limpa marcações.
  Depois de preencher, **reaplica o filtro da busca atual** (foco da revisão 5).
- [ ] **Passo 4: busca:** `textChanged` esconde (`setHidden`) itens cujo
  `chave_sem_acento(nome)` não contém `chave_sem_acento(texto)`.
- [ ] **Passo 5: marcar/desmarcar todos** só nos itens não escondidos; contador
  "N de M marcados" atualizado em `itemChanged`; `itemChanged` também chama `_atualizar_estado()`.
- [ ] **Passo 6: "Tentar de novo"** repete o Passo 1 para a UF escolhida.
- [ ] **Passo 7: verificar.** `py_compile` sem erro.
- [ ] **PARADA 1 (pedido do usuário):** listar para o usuário os testes no QGIS da janela e da lista
  (J1–J11, J29; J10/J11 só a parte de estados, Executar ainda não faz nada) e esperar o retorno.

---

### Tarefa 4: execução, progresso, cancelamento e fim

**Arquivos:**
- Modificar: `dados_cnefe/janela/janela_cnefe.py`

**Interfaces:**
- Consome: `_codigos_marcados()` (Tarefa 3); algoritmo `dadoscnefe:baixar_enderecos` e seus
  parâmetros (desenho §6.5).
- Produz:
  - `class FeedbackJanela(QgsProcessingFeedback)` no mesmo arquivo, com
    `mensagem = pyqtSignal(str)` e `erro = pyqtSignal(str)`. Sobrescreve `pushInfo(info)` e
    `pushWarning(warning)` (emitem `mensagem` e chamam a base) e
    `reportError(error, fatalError=False)` (emite `erro` e chama a base). **Não toca em widgets.**
    O progresso usa o sinal próprio do QGIS `progressChanged(float)`; `setProgress` não é virtual
    em C++ e não deve ser sobrescrito.
  - Na janela: `_executar(self) -> None` (cria e inicia a tarefa) e slots
    `@pyqtSlot(str) _ao_mensagem`, `@pyqtSlot(float) _ao_progresso`, `@pyqtSlot(str) _ao_erro`,
    `_ao_terminar(self, sucesso: bool, resultados: dict)`.
  - Atributos `self._tarefa`, `self._contexto`, `self._feedback` (vivos até o fim de `_ao_terminar`).
  - `self._executando: bool`.

- [ ] **Passo 1: montar parâmetros** (§6.5): `ABRANGENCIA` = `MUNICIPIO`/`UF_INTEIRA`; `UF` = sigla;
  `MUNICIPIOS` = `",".join(self._codigos_marcados())` (vazio em UF inteira); `ESPECIES`/`NIVEIS` =
  índices das caixas marcadas; `OUTPUT` = caminho com `.gpkg` garantido por
  `QgsFileUtils.ensureFileNameHasExtension(caminho, ["gpkg"])`, ou `QgsProcessing.TEMPORARY_OUTPUT`
  se vazio.
- [ ] **Passo 2: `_executar`:** marca `self._executando = True` e chama `_atualizar_estado()` **antes
  de qualquer outra coisa** (foco da revisão 4). Cria `QgsProcessingContext` com
  `setProject(QgsProject.instance())`, `FeedbackJanela()`, liga `mensagem`→`_ao_mensagem`,
  `erro`→`_ao_erro`, `progressChanged`→`_ao_progresso`. Pega o algoritmo por
  `QgsApplication.processingRegistry().algorithmById(...)`, cria
  `QgsProcessingAlgRunnerTask(alg, parametros, contexto, feedback)`, liga `executed`→`_ao_terminar`,
  guarda os três atributos e adiciona ao `taskManager()`.
- [ ] **Passo 3: slots:** `_ao_mensagem` põe o texto no status; `_ao_progresso` atualiza a barra;
  `_ao_erro` guarda a última mensagem de erro.
- [ ] **Passo 4: Cancelar:** `self._feedback.cancel()` e status "Cancelando…".
- [ ] **Passo 5: `_ao_terminar(sucesso, resultados)`:**
  - Sucesso: caminho = `resultados["OUTPUT"]`; nome = `name()` da 1ª subcamada de
    `QgsProviderRegistry.instance().querySublayers(caminho)`; `QgsVectorLayer(caminho, nome, "ogr")`;
    se válida, `QgsProject.instance().addMapLayer`; status `"Concluído: {n} feições"` com
    `featureCount()` formatado com ponto de milhar. Se a saída era temporária: `pushMessage` na barra
    do QGIS, nível `Qgis.MessageLevel.Warning`, `duration=0`, com o texto da §6.4.
  - Cancelado (`self._feedback.isCanceled()`): status "Cancelado".
  - Falha: `QMessageBox.critical` com a última mensagem de erro ou "A execução falhou. Veja o log
    de mensagens do QGIS.".
  - Sempre: desliga os sinais do feedback, zera `_tarefa`/`_contexto`/`_feedback`,
    `self._executando = False`, `_atualizar_estado()`.
- [ ] **Passo 6: verificar.** `py_compile` sem erro. Nesta tarefa o botão Executar chama `_executar`
  direto (as confirmações entram na Tarefa 5).
- [ ] **PARADA 2 (pedido do usuário):** listar os testes no QGIS da execução (J14, J15, J16 com
  `x.GPKG`, J19, J22, J23, J24, J28), avisando que UF inteira ainda roda **sem** confirmação e que a
  saída para arquivo já carregado no mapa ainda não é tratada; esperar o retorno.

---

### Tarefa 5: confirmações (arquivo no mapa, arquivo existente e UF inteira)

**Arquivos:**
- Modificar: `dados_cnefe/janela/janela_cnefe.py`

**Interfaces:**
- Consome: `camadas_a_apagar` (Tarefa 1); `tamanho_remoto(url, feedback=None)`, `url_zip_uf`,
  `estimar_segundos`, `formatar_duracao`, `BYTES_POR_MB` (core); `_executar` e `_ao_terminar`
  (Tarefa 4).
- Produz: `_ao_clicar_executar(self)` (ligado ao botão Executar no lugar de `_executar`);
  `_camadas_do_arquivo(self, caminho: str) -> list[QgsMapLayer]`;
  `self._tarefa_tamanho: QgsTask | None`; `self._saida_existia: bool`.

- [ ] **Passo 1: `_ao_clicar_executar`:** trava a janela (`_executando = True`,
  `_atualizar_estado()`), completa `.gpkg`, guarda `self._saida_existia = os.path.exists(caminho)`
  e segue a ordem da §6.1 do desenho. Qualquer "Não" destrava e para.
- [ ] **Passo 2: arquivo carregado no mapa (§6.3a):** `_camadas_do_arquivo(caminho)` percorre
  `QgsProject.instance().mapLayers().values()` e devolve as camadas cujo
  `QgsProviderRegistry.instance().decodeUri(camada.providerType(), camada.source()).get("path")`
  é o mesmo arquivo (`os.path.normcase(os.path.abspath(...))` nos dois lados). Lista não vazia →
  `QMessageBox.question` Sim/Não, padrão `No`, com os nomes das camadas. Sim →
  `QgsProject.instance().removeMapLayers([c.id() for c in camadas])`.
- [ ] **Passo 3: arquivo ainda preso (§6.3a):** no ramo de falha de `_ao_terminar` (não cancelada),
  se `self._saida_existia` e o arquivo **continua existindo**, a caixa de erro mostra: "O arquivo X
  continua em uso e não pôde ser substituído. Escolha outro nome de arquivo ou tente de novo em alguns
  segundos." seguido da mensagem do algoritmo.
- [ ] **Passo 4: arquivo existente (§6.3):** se o caminho existe, lê nomes por `querySublayers`;
  nenhuma subcamada legível → pergunta com o texto "Não foi possível ler as camadas…";
  `camadas_a_apagar(nomes)` não vazio → `QMessageBox.warning` Sim/Não com padrão
  `QMessageBox.StandardButton.No`, listando as camadas que serão APAGADAS.
- [ ] **Passo 5: UF inteira (§6.2):** status "Consultando tamanho do arquivo…"; `QgsTask.fromFunction`
  chamando `tamanho_remoto(url_zip_uf(cod_uf, sigla))`, guardada em `self._tarefa_tamanho`, com
  callback que monta a pergunta (tamanho em MB com vírgula, `formatar_duracao(estimar_segundos(t))`,
  "desconhecido" se `None`, e o aviso de temporária se o campo estiver vazio). "Sim" → `_executar()`.
- [ ] **Passo 6: Município:** sem pergunta extra → `_executar()`.
- [ ] **Passo 7: verificar.** `py_compile` sem erro. No QGIS: J12, J13, J17, J18, J30, J31.

---

### Tarefa 6: fechamento da janela, unload e saída do QGIS

**Arquivos:**
- Modificar: `dados_cnefe/janela/janela_cnefe.py`
- Modificar: `dados_cnefe/plugin.py`

**Interfaces:**
- Consome: `self._tarefa_listagem`, `self._tarefa_tamanho` (Tarefas 3 e 5), `self._feedback`
  (Tarefa 4).
- Produz: `encerrar(self) -> None` completo; `closeEvent(self, evento)`.

- [ ] **Passo 1: `closeEvent`:** com execução em andamento, pergunta "Cancelar a execução em
  andamento?". Sim → `self._feedback.cancel()` e `evento.accept()` (a janela só se esconde; a instância
  continua no plugin). Não → `evento.ignore()`. Sem execução → `accept()`.
- [ ] **Passo 2: `encerrar()`:** nesta ordem: `cancel()` em `_tarefa_listagem` e `_tarefa_tamanho`
  (se existirem); `self._feedback.cancel()` (se existir); desliga os sinais do feedback e o
  `executed` da tarefa da janela; marca a janela como encerrada (os callbacks de listagem/tamanho
  passam a não fazer nada); `close()` e `deleteLater()`.
- [ ] **Passo 3: `plugin.py`:** no `initGui`, liga `QgsApplication.instance().aboutToQuit` a um
  método do plugin que chama `self.janela.encerrar()` se houver janela; no `unload`, desliga essa
  conexão antes de encerrar a janela.
- [ ] **Passo 4: verificar.** `py_compile` sem erro. No QGIS: J20, J21, J25, J26, J27.

---

### Tarefa 7: revisão e fechamento

- [ ] **Passo 1:** chamar o agente `simplificador-python` nos arquivos alterados (regra global).
- [ ] **Passo 2:** pytest → 47 passed; `py_compile` em todos os `.py` alterados.
- [ ] **Passo 3:** registrar no desenho o status da implementação.
- [ ] **Passo 4:** relatório verification-before-completion: (a) o que foi verificado, com comando
  e resultado; (b) o que precisa de teste no QGIS (J1–J29).
