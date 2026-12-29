# Dados CNEFE — plugin para QGIS

> **Plugin NÃO OFICIAL.** Não é produzido nem mantido pelo IBGE. Ele apenas baixa e organiza
> **dados públicos** publicados pelo IBGE.

O **Dados CNEFE** baixa os endereços do **Cadastro Nacional de Endereços para Fins Estatísticos
(CNEFE)** do **Censo Demográfico 2022** e gera uma camada de pontos no QGIS.

- Baixe a **UF inteira** ou escolha **um ou vários municípios da mesma UF pelo nome**. Vários
  municípios são reunidos numa **única camada**.
- Filtre por **espécie de endereço** (domicílio, estabelecimento de ensino, de saúde…) e por
  **nível de geocodificação** (precisão da coordenada).
- A saída é um **GeoPackage** (`.gpkg`) em **SIRGAS 2000 geográfico (EPSG:4674)**, o sistema de
  coordenadas dos dados do IBGE. Não há reprojeção.
- Os arquivos baixados ficam em **cache**: o mesmo município ou a mesma UF não é baixado duas vezes.
- Também funciona como **algoritmo de Processing**: no Modelador, em lote e em scripts Python.

Fonte dos dados: microdados do CNEFE do Censo 2022 (edição de junho de 2024), no
[servidor de arquivos do IBGE](https://ftp.ibge.gov.br/Cadastro_Nacional_de_Enderecos_para_Fins_Estatisticos/Censo_Demografico_2022/Arquivos_CNEFE/CSV/).

## Requisitos

- **QGIS 3.34 ou mais recente da série 3.x.**
- **QGIS 4 ainda não é suportado** nesta versão.
- Conexão com a internet para o primeiro download de cada município ou UF. O plugin usa as
  configurações de proxy do próprio QGIS.
- Nenhuma biblioteca extra precisa ser instalada.

## Instalação

### Pelo Gerenciador de Complementos (depois da publicação no repositório oficial)

1. No QGIS, abra **Complementos > Gerenciar e instalar complementos**.
2. Em **Configurações**, marque **"Mostrar também complementos experimentais"**. O plugin ainda
   está marcado como experimental.
3. Em **Todos**, procure por **Dados CNEFE** e clique em **Instalar complemento**.

### Por arquivo zip

1. Obtenha o zip do plugin. Dentro dele deve haver a pasta `dados_cnefe`.
2. No QGIS, abra **Complementos > Gerenciar e instalar complementos > Instalar a partir do ZIP**.
3. Escolha o arquivo e clique em **Instalar complemento**.

Depois de instalado, o plugin aparece:
- como um **botão** na barra de ferramentas de Complementos;
- no menu **Complementos > Dados CNEFE**;
- na **Caixa de Ferramentas de Processamento**, no grupo **Dados CNEFE**.

## Como usar a janela

Clique no botão **Dados CNEFE** na barra de ferramentas. A janela não bloqueia o QGIS: dá para
continuar usando o mapa enquanto ela está aberta.

1. **Abrangência:** escolha **Município** ou **UF inteira**. Nenhuma das duas vem marcada: a
   escolha é sempre sua.
2. **UF:** escolha a sigla da UF. As siglas estão em ordem alfabética.
3. **Municípios** (só para a abrangência **Município**):
   - A lista de municípios da UF é carregada da internet. Na primeira vez pode levar alguns segundos.
   - Use **Buscar** para filtrar pelo nome. A busca ignora acentos e maiúsculas: "sao" encontra
     "SÃO JOÃO…".
   - Marque um ou mais municípios. **Marcar todos** e **Desmarcar todos** agem só nos municípios
     visíveis na busca.
   - O contador mostra quantos estão marcados.
   - Alguns nomes aparecem sem acento ou abreviados porque é assim que os arquivos estão no servidor
     do IBGE.
4. **Filtros:** em **Espécies de endereço** e **Níveis de geocodificação**, todos os itens vêm
   marcados, ou seja, sem filtro. Desmarque o que não quiser.
5. **Saída:** escolha o arquivo `.gpkg` em **…**. Se faltar a extensão, ela é acrescentada.
   - **Campo vazio = camada temporária**, indicado por **[Salvar em camada temporária]**. O
     arquivo temporário **é apagado ao fechar o QGIS**. Para guardar o resultado, use
     **Exportar > Salvar feições como…** na camada.
6. Clique em **Executar**.
   - A barra de progresso e a linha de status mostram o andamento. **Cancelar** interrompe a
     qualquer momento.
   - Ao terminar, a camada é **adicionada ao mapa**.
   - Para **UF inteira**, a janela mostra o tamanho do arquivo e o tempo estimado e pede
     confirmação antes de começar.

Antes de executar, a janela também protege o arquivo de saída:
- Se ele estiver **carregado no mapa**, ela pergunta se pode remover essas camadas do mapa.
- Se for um GeoPackage existente com **camadas que não foram geradas por este plugin**, ela lista
  quais serão **apagadas** e só continua com a sua confirmação.

O nome da camada gerada é:
- `cnefe_<UF>_<nome do município>` para um município (ex.: `cnefe_DF_brasilia`,
  `cnefe_GO_abadia_de_goias`), com o nome em minúsculas, sem acentos e com `_` no lugar dos espaços;
- `cnefe_<UF>_<n>mun` para vários municípios (ex.: `cnefe_GO_3mun`);
- `cnefe_<código da UF>_<UF>` para a UF inteira (ex.: `cnefe_53_DF`).

## Uso pelo Processing

Algoritmo: **Dados CNEFE > Baixar endereços do CNEFE**, id **`dadoscnefe:baixar_enderecos`**.

Ele está disponível na Caixa de Ferramentas, no Modelador, no modo em lote e em scripts. No
Processing, os municípios são informados pelo **código IBGE de 7 dígitos**.

| Parâmetro | Valor |
|---|---|
| `ABRANGENCIA` | `"Município"` ou `"UF inteira"` (obrigatório, sem valor padrão) |
| `UF` | Sigla da UF, ex.: `"GO"` |
| `MUNICIPIOS` | Um ou mais códigos IBGE de 7 dígitos, separados por vírgula, todos da UF escolhida, ex.: `"5200050, 5200100"`. Códigos repetidos são ignorados. Use só com `ABRANGENCIA = "Município"`. |
| `ESPECIES` | Lista de **índices** das espécies (0 a 7). Padrão: todas. |
| `NIVEIS` | Lista de **índices** dos níveis de geocodificação (0 a 5). Padrão: todos. |
| `OUTPUT` | Caminho do arquivo `.gpkg` ou `"TEMPORARY_OUTPUT"` |

Nos filtros, o índice é o código menos 1: índice 0 = código 1, índice 1 = código 2, e assim por
diante (veja as tabelas abaixo).

Exemplo no Console Python do QGIS, com dois municípios de Goiás, só domicílios particulares
(código 1 → índice 0) e todos os níveis:

```python
import processing

resultado = processing.run("dadoscnefe:baixar_enderecos", {
    "ABRANGENCIA": "Município",
    "UF": "GO",
    "MUNICIPIOS": "5200050, 5200100",
    "ESPECIES": [0],
    "NIVEIS": [0, 1, 2, 3, 4, 5],
    "OUTPUT": "C:/dados/cnefe_go.gpkg",
})
print(resultado["OUTPUT"])
```

Se um município falhar ou a execução for cancelada, **nenhum resultado é entregue**: o arquivo de
saída parcial é apagado.

## Avisos importantes

### O arquivo de saída é substituído por inteiro

O GeoPackage de saída é **apagado e recriado** a cada execução. **Não use um GeoPackage que
contenha outras camadas**: elas serão perdidas.
- **Na janela:** há uma pergunta antes de apagar camadas que não são do CNEFE.
- **No Processing** (Caixa de Ferramentas, lote, Modelador ou `processing.run()`): **não há essa
  pergunta**. O log só avisa que o arquivo existente será substituído.

### Tempo de processamento

O tempo depende do tamanho do arquivo. A conversão leva por volta de **2,5 segundos por MB** do zip,
**sem contar o download**. Filtros seletivos (ex.: só um nível de geocodificação) costumam ser bem
mais rápidos. Estimativas aproximadas para as maiores UFs inteiras:

| UF | Tamanho do zip | Conversão (aprox.) |
|---|---|---|
| SP | 1,0 GB | ~43 min |
| MG | 512 MB | ~21 min |
| BA | 380 MB | ~16 min |
| RJ | 322 MB | ~13 min |
| RS | 236 MB | ~10 min |
| PR | 231 MB | ~10 min |

Um município costuma levar de segundos a poucos minutos. O log mostra o tamanho real do arquivo e
a estimativa antes de começar.

### Cache dos arquivos baixados

Os zips baixados ficam na pasta **`cache_dados_cnefe`**, dentro da pasta do seu perfil do QGIS:
- **Windows:** `%APPDATA%\QGIS\QGIS3\profiles\default\cache_dados_cnefe`
- **Linux:** `~/.local/share/QGIS/QGIS3/profiles/default/cache_dados_cnefe`
- **macOS:** `~/Library/Application Support/QGIS/QGIS3/profiles/default/cache_dados_cnefe`

O caminho exato da pasta do perfil aparece em **Configurações > Perfis de usuário > Abrir pasta do
perfil ativo**. Se você usa um perfil diferente de `default`, troque esse trecho do caminho.

Antes de baixar de novo, o plugin compara o tamanho do arquivo em cache com o do servidor. Sem
internet, ele usa a cópia do cache.

**Para limpar o cache**, feche o QGIS e apague os arquivos `.zip` (e eventuais `.part`) dessa pasta.
Os zips de UFs grandes ocupam bastante espaço (SP passa de 1 GB).

## Campos da janela e do algoritmo

| Campo | Descrição |
|---|---|
| Abrangência | **Município** (um ou vários, da mesma UF) ou **UF inteira** |
| UF | Unidade da Federação |
| Municípios | Na janela, escolhidos pelo nome; no Processing, pelo código IBGE de 7 dígitos |
| Espécies de endereço | Tipos de endereço a manter (tabela abaixo) |
| Níveis de geocodificação | Precisão das coordenadas a manter (tabela abaixo) |
| Saída | Arquivo GeoPackage (`.gpkg`) ou camada temporária |

### Espécie de endereço (coluna `COD_ESPECIE`)

| Código | Espécie |
|---|---|
| 1 | Domicílio particular |
| 2 | Domicílio coletivo |
| 3 | Estabelecimento agropecuário |
| 4 | Estabelecimento de ensino |
| 5 | Estabelecimento de saúde |
| 6 | Estabelecimento de outras finalidades |
| 7 | Edificação em construção ou reforma |
| 8 | Estabelecimento religioso |

### Nível de geocodificação (coluna `NV_GEO_COORD`)

| Código | Onde está o ponto |
|---|---|
| 1 | Endereço – coordenada original do Censo 2022 |
| 2 | Endereço – coordenada modificada (apartamentos no mesmo número) |
| 3 | Endereço – coordenada estimada |
| 4 | Face de quadra |
| 5 | Localidade |
| 6 | Setor censitário |

Nos níveis 4 a 6, o ponto representa a face de quadra, a localidade ou o setor censitário, e não o
endereço exato. Muitos endereços podem cair no mesmo ponto.

### Tipo da edificação (coluna `COD_TIPO_ESPECI`)

| Código | Tipo |
|---|---|
| 101 | Casa |
| 102 | Casa de vila ou em condomínio |
| 103 | Apartamento |
| 104 | Outros |

Esta coluna descreve a edificação dos domicílios. Nas outras espécies de endereço, ela costuma vir vazia.

### Atributos da camada

A camada mantém as colunas do arquivo do IBGE e acrescenta duas colunas com a descrição dos códigos,
cada uma logo depois do seu código:

| Coluna do IBGE | Coluna acrescentada | Exemplo |
|---|---|---|
| `COD_ESPECIE` | `DSC_ESPECIE` | `1` → Domicílio particular |
| `COD_TIPO_ESPECI` | `DSC_TIPO_ESPECI` | `103` → Apartamento |

As colunas originais, com os códigos em número, não mudam. Se o código estiver vazio, a descrição também
fica vazia. Se o código não estiver nas tabelas acima, a descrição fica vazia e o log mostra um aviso.

Outras particularidades:
- **Todas as colunas são texto**, para preservar zeros à esquerda e letras (ex.: CEP e código do
  setor censitário).
- **`LATITUDE` e `LONGITUDE` viram a geometria do ponto** e não ficam como atributos.
- Endereços sem coordenada não entram na camada. O log informa quantos foram.

Algumas descrições desta página são resumidas, como as dos níveis de geocodificação. As definições
completas estão no dicionário oficial do IBGE:
[`Dicionario_CNEFE_Censo_2022.xls`](https://ftp.ibge.gov.br/Cadastro_Nacional_de_Enderecos_para_Fins_Estatisticos/Censo_Demografico_2022/Arquivos_CNEFE/CSV/Dicionario_CNEFE_Censo_2022.xls),
na pasta dos CSVs.

## Licença

Distribuído sob a licença **GNU General Public License, versão 2 ou posterior (GPL-2.0-or-later)**.

## Problemas e sugestões

Encontrou um erro ou tem uma sugestão? Abra uma *issue* em
<https://github.com/ayronnzago/DADOS_CNEFE/issues>. Se possível, informe a versão do QGIS, a
abrangência, a UF e os municípios escolhidos e a mensagem do log.
