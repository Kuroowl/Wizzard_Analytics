# 🧙‍♂️ Wizard Analytics

O **Wizard Analytics** é uma ferramenta em Python (Dash + Plotly) para extração, processamento e visualização de dados de arquivos brutos em formatos `TXT` e `CSV`.

## 🚀 Funcionalidades

* **Leitura inteligente:** arquivos `TXT`/`CSV` com detecção automática de encoding, delimitador, separador decimal e cabeçalho. O que foi ajustado na leitura aparece como aviso no rodapé (⚠).
* **Tela de projetos:** é a página inicial. Lista os projetos com o modificado por último no topo; dá para buscar (ignora acentos), criar, copiar, renomear e excluir. **Copiar** cria "<título> (cópia)" com todos os arquivos do projeto (dados, análises, imagens, a árvore e os vínculos) e as mesmas abas abertas; o que está na Lixeira do projeto não vai. Um projeto excluído fica 15 dias na Lixeira, que fica no pé da barra da esquerda, logo acima do espaço do perfil (por enquanto mostra o usuário do computador; o menu ⋮ ganha função com o login). O ícone antes do nome e os botões de cada linha (baixar, renomear, mandar para a Lixeira) vêm de `src/gui/assets/icones/system_icon/`; com o mouse em cima, os botões ganham o mesmo destaque verde da barra de ferramentas do editor. No alto da tela de projetos fica o logo do Wizard (`wizard-logo.png`) ao lado do nome. Dentro de um projeto, o logo no canto esquerdo (`wizard-logo.svg`) vira uma casinha com o mouse em cima e volta para a lista.
* **Projeto:** os arquivos ficam num projeto, que é **salvo sozinho** a cada ação (o "✓ Salvo" fica no alto, à direita). Recarregar a página ou reiniciar o servidor volta ao mesmo ponto: abas, gráfico, cortes, análises e estilos.
* **Arquivos do projeto:** a barra estreita da esquerda abre a árvore de arquivos, no mesmo tom escuro da barra de ferramentas. Entre a árvore e o painel do arquivo há uma divisória fina: o botão do meio abre (›) e recolhe (‹) a árvore, como o botão da barra; com a árvore aberta, arrastar a divisória muda a largura dela (180 a 520 px), e o navegador lembra a largura. O que sai de um arquivo aparece **debaixo dele**, ligado por linhas-guia (a seta ao lado do nome recolhe): o arquivo de uma análise feita pelo Add to file fica **vinculado** a ela (ícone de arquivo verde e a linha-guia verde) — um Recalcular no arquivo mãe o atualiza, e ⚠ avisa quando a análise está desatualizada lá; o nome da análise vale nos dois. Enquanto vinculado, os dados da análise não podem ser cortados nem sobrescritos nele (o mago explica); a corrente partida desvincula e ele vira independente. Excluir um arquivo leva junto o que está debaixo dele, e restaurar traz de volta. A aba é só a visualização: o **✕** fecha a aba e o arquivo continua na árvore; clicar nele abre de novo, como estava. Na árvore: o lápis renomeia e a lixeira manda para a **Lixeira**, de onde dá para restaurar por 15 dias. Um arquivo com nome repetido entra numerado ("ensaio (2).csv").
* **Salvar gráfico** (botão da toolbar, liga/desliga, com gráfico aberto): o painel da direita pede o nome, o formato (PNG ou JPG) e o tamanho da imagem — para imprimir (largura e altura em cm + DPI) ou em pixels —, com atalhos de proporção (16:10, 4:3, 1:1) e uma moldura que mostra a proporção final, que não depende do tamanho do gráfico na tela. **Gerar imagem** abre a **prévia** por cima da tela, no tamanho final; **Gravar no projeto** a guarda como 🖼 debaixo do arquivo na árvore e fecha a prévia (Descartar, ✕ ou Esc fecham sem gravar). A resolução fica gravada no arquivo, para Word/LaTeX. É uma foto: não muda se os dados mudarem. Clicar numa 🖼 mostra a imagem por cima da tela (não é arquivo de dados), com o tamanho real, **Abrir em nova guia** e **Baixar**; Esc fecha.
* **Exportar dados** (botão da toolbar, liga/desliga): o painel da direita lista os arquivos do projeto, na ordem da árvore, para marcar (Todos/Nenhum; o da aba já vem marcado); a versão — **modificado** (como está no app: cortes, contas, nomes) e/ou **original** (o arquivo como foi enviado, byte a byte) —; e o formato: CSV, CSV para Excel em português (`;` e vírgula decimal) ou TXT tabulado. Imagens saem como estão. Um arquivo baixa direto; vários, num `.zip` (originais na pasta `originais/`).
* **Baixar o projeto inteiro:** na tela de projetos, ⬇ em cada linha baixa um `.zip` com a árvore de arquivos: uma pasta por arquivo, com os dados modificados, o original e o que está debaixo dele (análises, imagens).
* **Vários arquivos ao mesmo tempo:** cada arquivo abre numa aba própria.
* **Arquivos com poucos dados:** sem nenhuma coluna numérica (ou sem linhas), o arquivo é recusado com um aviso do mago. Com **uma única** coluna numérica, é criado o **índice** das amostras (`# índice`: 0, 1, 2…) como eixo X — clicar na coluna já manda ela pro Y, e o índice pode ser usado na Nova Análise (ex.: `índice × 0.01` para ter o tempo em segundos). O índice pode ser renomeado, mas não excluído.
* **Menu Arquivo (barra do topo):** *Carregar arquivo* (o mesmo do botão de carregar da barra de ferramentas) e *Baixar* (o mesmo do Exportar dados; desabilitado sem aba aberta). *Novo arquivo em branco*, *Nova pasta* e *Configurações* aparecem desabilitados, com a dica do que vão ser. Abre com clique; com ele aberto, passar o mouse em outro menu troca; clicar fora ou Esc fecha. Editar e Ajuda virão nas próximas etapas.
* **Marcadores (painel de edição, cartão Curva, caixa Marker):** no estilo do matplotlib. As caixas Marker e Style são botões com o desenho do valor atual (centrado) que abrem uma grade de desenhos da largura da caixa, com as colunas se ajustando sozinhas: no Marker, nenhum (∅), os sem borda e os com face; no Style, sem linha (∅), contínua, pontilhada, tracejada e traço-ponto. O escolhido fica destacado; clicar fora ou Esc fecha; abrir uma fecha a outra. Desenhos em `icones/system_icon/marcadores/` e `icones/system_icon/linhas/`. Sem borda, no topo da lista: ponto `.` (círculo pequeno, metade do tamanho), `x` e `+` finos (só traço, na cor da curva). Depois de um traço, os que têm face: círculo `o`, `X` e `P` cheios, quadrado, losango e triângulo, com a face na cor da curva e a borda preta. Análises sem preferência usam o ponto.
* **Desfazer / Refazer (menu Editar, Ctrl+Z / Ctrl+Y ou Ctrl+Shift+Z):** valem para o arquivo da aba ativa, cada arquivo com o seu histórico de até 5 passos. Entra tudo o que muda o arquivo: dados (cortes, calculadora), análises, estilos, nomes de canais, X/Y, abrir/fechar o gráfico. Ações do projeto (criar arquivo pelo Fundir ou Add to file, excluir/renomear na árvore) ficam de fora. Pedidos em menos de 1 s contam como um passo. O que volta é gravado no projeto; o histórico vale enquanto o Wizard está aberto. Ao desfazer, a aba é redesenhada como numa troca de aba (os modos ligados se desligam). Dentro de um campo de texto, Ctrl+Z desfaz só o que foi digitado. No menu, Desfazer e Refazer ficam apagados quando a aba ativa não tem passo para isso.
* **Gráfico de série temporal:** escolha primeiro o tipo de gráfico na área central (ele abre com um X razoável e o Y vazio); depois clique nas colunas da barra lateral para trocar o X e escolher as curvas do eixo Y (antes disso, clicar nelas não faz nada e o mago avisa); renomeie (✏️) ou exclua (🗑) canais.
* **Aparar / Excluir dados:** marque dois pontos no gráfico e mantenha só o trecho entre eles (aparar) ou remova esse trecho (excluir). Durante a seleção o botão fica aceso: clique nele de novo, aperte **Esc** ou use **Cancelar** para desistir.
* **Nova Análise:** calculadora de canais. Monte uma expressão com colunas, números, operadores e funções (`sin`, `√`, derivada, integral, média...) e crie uma coluna nova ou sobrescreva uma existente. A barra de cálculo aparece em cima do gráfico, que continua funcionando normalmente. As análises de "Análises do arquivo" (x′, y′) também entram na calculadora: combinam entre si quando têm o **mesmo x′** (nunca com as colunas da tabela) e geram uma análise nova; sobrescrever o y′ ou o x′ de uma análise a **desvincula** da análise de origem.
* **Painel de edição:** cor, espessura, estilo e marcador de cada curva; títulos, fontes e limites dos eixos; ticks; grade e cor de fundo.
* **Mensagens do mago 🧙‍♂️:** o rodapé mostra o resultado de cada ação e a próxima instrução.
* **Nova Amostragem (em construção):** com um gráfico aberto, liga uma barra de operações em cima do gráfico (Downsampling, Média móvel, Polynomial Fit, Média entre curvas) e, no painel direito, a árvore de dados/análises dos canais do Y e a configuração da operação. **Preview** desenha o resultado por cima do gráfico sem registrar nada (marcadores no downsampling, linha + faixa ±σ na média móvel, linha tracejada no fit) e mostra o resumo (pontos, janelas, equação e R²). A **origem dos dados** é escolhida clicando na árvore: um canal ou uma análise já registrada (ex.: média móvel → polynomial fit). **Apply** grava o resultado na árvore, desmarca a operação e deixa a análise nova **selecionada** (a próxima operação parte dela) — a mesma análise (mesma origem, operação e parâmetros) não entra duas vezes. Em cada análise, ao passar o mouse: 👁 mostra/esconde no gráfico, ✏️ renomeia, 🗑 exclui (com as que saíram dela e os canais delas no arquivo — pede um 2º clique quando algum está no arquivo). A seção **Análise selecionada** (clicar numa análise na árvore seleciona) tem os detalhes recolhíveis, 👁 Mostrar no gráfico e **Add to file**, que transforma a análise num canal (x', y') em **Análises do arquivo:**, no menu da esquerda (marcada com o ícone de gráfico `stocks-icon`; canais da calculadora levam o `calc-icon`): clicar nela põe no eixo Y (só com o mesmo X de onde veio), ela acompanha o Recalcular da análise de origem e pode ser estilizada no painel "Iniciar edição" (◆ na caixa 'Dado'). O Add to file cria também um **arquivo próprio** da análise na árvore de arquivos do projeto, debaixo do arquivo de origem e vinculado a ela. A árvore mostra os canais do Y e também os que já têm análises (histórico), mesmo fora do Y. Sair do modo tira o preview e as análises com o olho aceso do gráfico. Se os dados de origem mudarem (corte ou calculadora), os nós ganham ⚠ com **Recalcular** (refaz a cadeia com os mesmos parâmetros; para no passo que não dá, ou pede para conferir o Δx se o X foi reescrito) ou **Manter**. **Média entre curvas**: com ela escolhida, cada clique na árvore põe ou tira uma curva (canal ou análise) da lista de origens — 2 ou mais; o resultado é a média de Y entre as curvas em cada posição de X (janelas Δx; com os mesmos pontos de X, ponto a ponto), com o desvio padrão amostral entre elas (σ) e o erro padrão da média (σ/√N). Cada curva entra com um valor por janela; posições com uma curva só são descartadas. Ela aparece uma vez na árvore, debaixo da última origem, ligada a todas pelo braço, e acompanha ⚠/Recalcular de qualquer origem. Funciona em arquivos comuns e fundidos. O **Polynomial Fit** também aceita várias curvas (clicando nelas na árvore): com 2 ou mais, o ajuste é feito sobre todos os pontos delas juntos, cada ponto com o mesmo peso; com uma só, é o fit de sempre. Não fica ligada junto com a Nova Análise. **Erros das análises**: a média móvel e a média entre curvas guardam o desvio padrão (**σ**, a dispersão dos valores de cada ponto) e o erro padrão da média (**EP** = σ/√N, com σ amostral); na linha da análise (Análises do arquivo / caixa Y: e, num arquivo fundido, a análise importada) um ícone para cada um (σ para o desvio padrão, Σ para o erro padrão) liga/desliga no gráfico — σ como faixa clara em volta da curva, EP como barras de erro. Nascem ligados: σ na média móvel, EP na média entre curvas. A escolha vai junto para o arquivo fundido (que leva as duas colunas: σ e EP).
* **Fundir arquivos (Merge, em construção):** com 2 ou mais arquivos abertos, o botão Merge transforma a área central numa coluna por arquivo (com o X dele no topo, os dados e as análises do arquivo) e uma coluna de **prévia** do arquivo novo. Clicar num item o destaca e ele aparece na prévia, já com o nome final (nomes repetidos ganham o arquivo de origem: "sinal (ensaio1)"); clicar de novo, ou na prévia, tira. Análises calculadas com outro X ficam apagadas. No painel direito, o nome do arquivo novo, o nome do X comum e o resumo; o botão **Merge**, no pé da prévia, cria o arquivo numa aba nova, com a lista lateral agrupada por arquivo de origem. O **X comum** pode ser **concatenado** (padrão: cada arquivo leva os seus dados e o seu X sem mudar nenhum valor) ou **sincronizado**: escolhe-se um arquivo base, cada arquivo é deslocado para começar junto com ele e reamostrado numa grade comum (interpolado no trecho dele, extrapolado fora pela tendência linear dos últimos 5 pontos), com t inicial, Δt e nº de pontos ajustáveis no painel e a estatística de cada arquivo (pontos, Δt, início/fim, interpolados/extrapolados). Sincronizado, tudo fica numa tabela só e a conta entre arquivos (A − B) funciona na Nova Análise. Quando 2 arquivos com time stamp entram na prévia, o mago avisa na barra de cima (mesmo surgimento do Aparar/Excluir) onde escolher — "X comum", no painel — e a diferença entre concatenar e sincronizar; o aviso some ao fechar (✕) ou ao escolher. As análises importadas vão sempre como estão. O arquivo novo é uma cópia. Não fica ligado junto com a Nova Análise ou a Nova Amostragem. O arquivo fundido já nasce com o **X comum** na caixa X: (pode ser renomeado, não sai do X): clicar nas curvas da lista põe no Y, e cada uma é desenhada com o X do arquivo de onde veio (médias móveis importadas com barras ±σ). Na Nova Análise, as contas usam colunas de um mesmo arquivo de origem (a coluna nova entra junto delas); a Nova Amostragem funciona sobre as curvas do arquivo fundido. Aparar/Excluir num arquivo fundido valem para todos os dados (cada arquivo de origem cortado no próprio X); as análises importadas não são cortadas.
* **Em desenvolvimento:** salvar gráfico e exportar dados.

## ▶️ Como executar

Requer Python 3.10+.

```bash
pip install dash pandas numpy plotly scipy pyarrow
python main.py
```

Os projetos ficam na pasta da variável de ambiente `WIZZARD_DADOS` (sem ela, `~/wizzard_dados`). Ela fica fora do código e é a pasta do backup. O servidor precisa rodar com **um processo só** (várias threads), porque os projetos abertos ficam na memória dele.

Depois abra <http://127.0.0.1:8050> no navegador. Rode a partir da raiz do repositório (os imports usam `src.`).

## 🏛️ Arquitetura

O código é dividido pela pergunta que cada parte responde:

| Pergunta | Camada | Exemplos |
|---|---|---|
| **Como isso aparece?** | `src/gui/` | `renderizar_painel_edicao()`, `layout.py` |
| **O que acontece quando o usuário clica?** | `src/callbacks/` | `iniciar_selecao_corte()`, `criar_canal_calculado_calculadora()` |
| **Como o dado é processado?** | `src/core/` | `aparar_dados()`, `avaliar_expressao_calculadora()` |
| **Qual mensagem o usuário recebe?** | `src/gui/feedback.py` + `src/gui/rodape.py` | `Feedback.sucesso("Canal criado.")` |

```text
 USUÁRIO ──► GUI (layout, renderizadores) ──► CALLBACKS (orquestração) ──► CORE (dados, cálculos)
                          ▲                             │
                          └──── Feedback ──► rodapé ◄───┘
```

Um callback deve só **traduzir** "o usuário clicou nisso" em "execute esta operação" (no `core`) e depois "mostre o resultado" (renderizadores + `Feedback`). Cálculo e regra de dados não moram no callback.

## 📁 Estrutura do Projeto

```text
Wizzard_Analytics/
│
├── main.py                        # PONTO DE ENTRADA: liga a pasta dos projetos e sobe o app
│
└── src/
    ├── gui/                       # 1. INTERFACE: como as coisas aparecem
    │   ├── app.py                 # Monta o app Dash (layout + src/callbacks + scripts)
    │   ├── layout.py              # Árvore de componentes da página
    │   ├── renderizadores.py      # Funções puras que constroem o HTML (abas, canais, painel, calculadora...)
    │   ├── amostragem.py          # Barra e painel (árvore + configuração) da Nova Amostragem
    │   ├── analises.py            # 'Análises do arquivo:' (análises que viraram canal pelo Add to file)
    │   ├── fusao.py               # Tela do Merge: colunas dos arquivos, prévia e painel de configurações
    │   ├── rodape.py              # Dono do rodapé: info do arquivo, avisos e a mensagem do mago
    │   ├── feedback.py            # Contrato Feedback: o que o mago deve dizer (sucesso/aviso/erro/instrução)
    │   ├── estado.py              # EstadoApp: os arquivos abertos (abas) de um projeto, e salvar
    │   ├── sessoes.py             # Um EstadoApp por projeto em uso; acesso e gravação a cada pedido
    │   ├── projetos.py            # Tela de projetos (página inicial)
    │   ├── arvore_arquivos.py     # Barra da esquerda: árvore de arquivos do projeto e Lixeira
    │   ├── components.py          # Ícones
    │   ├── eventos_graficos.py    # Leitura de edições feitas direto no gráfico (título, eixo, legenda) — ainda não ligado
    │   ├── scripts_js.py          # JavaScript da página (divisores, clique no gráfico, Esc, barras de progresso)
    │   └── assets/
    │       ├── estilo.css
    │       ├── icones/
    │       └── menus/
    │           ├── central_menu.css   # Área central (gráfico e barra de cálculo)
    │           ├── edit_menu.css      # Painel de edição (direita) e teclado da calculadora
    │           ├── file_menu.css      # Barra lateral (abas e colunas)
    │           ├── icon_menu.css      # Toolbar de ícones
    │           ├── status_menu.css    # Rodapé
    │           ├── projects_menu.css  # Tela de projetos
    │           ├── tree_menu.css      # Árvore de arquivos e Lixeira
    │           └── top_menu.css       # Menu superior (Arquivo, Editar, Ajuda)
    │
    ├── callbacks/                 # 2. ORQUESTRAÇÃO: o que acontece quando o usuário interage
    │   ├── __init__.py            # registrar_callbacks(): registra todos os módulos abaixo
    │   ├── _comum.py              # Helpers compartilhados (filtro anti-clique-fantasma, estados da toolbar)
    │   ├── arquivos.py            # Upload de arquivos
    │   ├── abas.py                # Trocar/fechar aba; abrir e excluir pela árvore de arquivos
    │   ├── projetos.py            # Tela de projetos: buscar, criar, renomear, excluir, restaurar
    │   ├── salvar_imagem.py       # Salvar gráfico: modo, gerar a imagem, ver uma imagem
    │   ├── exportar.py            # Exportar dados: modo, lista do que exportar, download
    │   ├── arvore_arquivos.py     # Árvore: abrir o painel, renomear, Lixeira
    │   ├── grafico.py             # Plotar Seleção / fechar gráfico
    │   ├── canais.py              # Eixos X/Y, excluir e renomear canais
    │   ├── corte.py               # Aparar/Excluir dados (seleção, confirmar, cancelar, Esc)
    │   ├── nova_analise.py        # Modo Nova Análise e calculadora de canais
    │   ├── nova_amostragem.py     # Nova Amostragem: modo, origem, Preview, Apply, Add to file, árvore
    │   ├── analises.py            # 'Análises do arquivo:' (pôr/tirar do Y, renomear, excluir)
    │   ├── fusao.py               # Merge: liga/desliga, destacar itens, trocar o X, criar o arquivo
    │   └── edicao.py              # Painel de edição (curva, eixos, ticks, outros)
    │
    ├── core/                      # 3. LÓGICA: dados e cálculos, sem nada de Dash
    │   ├── arquivo.py             # Arquivo, Canal e preferências; regras de leitura (recusa, índice implícito); corte; árvore de derivados
    │   ├── bloco.py               # Bloco: uma tabela cujas colunas se alinham linha a linha (arquivo comum = 1 bloco; fundido = vários)
    │   ├── fusao.py               # Fundir arquivos: monta o arquivo novo (um bloco por origem, X comum, nomes)
    │   ├── derivados.py           # Nova Amostragem: Serie (x/y com tamanho próprio) e árvore de proveniência
    │   ├── extractor.py           # Leitura e limpeza de TXT/CSV
    │   ├── persistencia.py        # Salvar um arquivo numa pasta e reabrir igual (JSON + Parquet)
    │   ├── analise_arquivo.py     # Add to file: a análise vira um arquivo próprio do projeto
    │   ├── exportar.py            # Exportar: tabela como no app, CSV/TXT, seleção e .zip do projeto
    │   ├── imagem.py              # PNG/JPEG: dimensões e DPI gravado no arquivo
    │   ├── projeto.py             # Projetos: criar, listar, renomear, excluir, e os arquivos de cada um (SQLite + pastas)
    │   ├── rotulos.py             # Rótulo exibido -> nome interno de coluna
    │   ├── operations/
    │   │   ├── calculadora.py     # Avaliação de expressões da Nova Análise
    │   │   ├── sampling.py        # Aparar e excluir dados
    │   │   ├── sincronia.py       # Merge: grade comum, interpolação e extrapolação (X sincronizado)
    │   │   ├── amostragem.py      # Nova Amostragem: downsampling, média móvel, ajuste polinomial
    │   │   ├── math.py            # Operações entre colunas, derivada, integral, ajustes
    │   │   ├── stats.py           # Estatísticas, histograma, correlação, outliers
    │   │   └── filters.py         # Filtros (ainda vazio)
    │   └── plotting/
    │       └── plotter.py         # Construção da figura Plotly e aplicação das preferências
    │
    └── utils/
        ├── config.py              # Pasta dos dados no servidor (variável WIZZARD_DADOS)
        └── helpers.py             # Upload do Dash -> arquivo temporário -> extractor

tests/                             # Testes do core (unittest, sem Dash)
```

### Testes

```bash
python -m unittest discover -s tests -v
```

## 🧩 Convenções

### Adicionar callbacks

Cada área tem um módulo em `src/callbacks/` com uma função de registro:

```python
# src/callbacks/nova_amostragem.py
def registrar_callbacks_nova_amostragem(app, estado):

    @app.callback(...)
    def aplicar_media_movel(...):
        resultado = media_movel(df, ...)   # o cálculo mora em src/core/
        ...
```

e é chamado uma vez em `registrar_callbacks()` (`src/callbacks/__init__.py`).

### Falar com o usuário (mensagem do mago)

Nenhum callback escreve em `rodape-status`. Ele emite um `Feedback` no **seu próprio canal**, e o rodapé cuida de formatar, temporizar e trocar a mensagem:

```python
from src.gui.feedback import Feedback, saida_feedback

@app.callback(
    ...,
    saida_feedback('amostragem'),   # registre 'amostragem' em ORIGENS_FEEDBACK (feedback.py)
    ...
)
def aplicar_media_movel(...):
    ...
    return ..., Feedback.sucesso(f'Média móvel aplicada. {n} pontos gerados.'), ...
```

* Tipos: `info`, `sucesso`, `aviso`, `erro`, `instrucao`.
* Mensagem temporária seguida de uma instrução: `Feedback.sucesso('Arquivo carregado!', depois=Feedback.instrucao('Escolha uma opção de gráfico...'))`.
* Cada origem tem um único escritor: se dois callbacks usarem a mesma origem, o Dash acusa o erro ao iniciar.

### Botões dentro de listas redesenhadas

Botões que nascem dentro de listas reconstruídas por callbacks (canais, abas, teclado da calculadora) disparam "cliques fantasma" quando a lista é redesenhada. Callbacks que escutam esses botões usam `processar_cliques_padrao` (`src/callbacks/_comum.py`), que só aceita cliques reais.

## 🗺️ Rework em andamento (branch `rework`)

1. ✅ Rodapé e `Feedback`: um único responsável pela mensagem do mago.
2. ✅ Separar o antigo `callbacks.py` (2492 linhas) em `src/callbacks/`, um módulo por área.
3. ✅ Limpeza: código morto, filtro de cliques sem Store, renderização duplicada, regra de dados movida pro `core` (canal calculado, leitura de arquivo com índice implícito).
4. ⏳ Nova Amostragem (branch `NovaAmostragem`): downsampling, média móvel e polynomial fit com Preview, árvore de derivados (Apply) e canal com X próprio (Add to file).
   * ✅ 4.1 Core: `Serie`, árvore de proveniência no `Arquivo`, operações e testes.
   * ✅ 4.2 Core: origem alterada -> ⚠ com **Recalcular** (mesma sequência e parâmetros; para no nó que falha ou cujo Δx precisa de revisão) ou **Manter**; derivado só é exibido com o mesmo X de onde veio.
   * ✅ 4.3 Modo liga/desliga (exclusivo com a Nova Análise; corte, fechar gráfico e trocar aba desligam), barra de operações e painel (árvore + configuração).
   * ✅ 4.4 Preview das três operações (desenho por cima do gráfico, resumo no painel; some ao trocar de operação, desligar o modo, cortar dados ou trocar o X).
   * ✅ 4.5 OK/árvore: registrar, abrir um nó (restaura operação e parâmetros), usar como origem, excluir (com os filhos), ⚠ com Recalcular/Manter e o Recalcular que para pedindo ajuste.
   * ✅ 4.5.1 Revisão: origem só pelo clique na árvore (caixa "Origem dos dados"), olho/lápis/lixeira no hover, análise repetida bloqueada.
   * ✅ 4.5.2 Detalhes da análise recolhíveis (fechados de início) e árvore sem altura fixa; nomes automáticos repetidos numerados.
   * ✅ 4.6 Add: a análise vira um canal (x', y') em "Análises do arquivo:" (menu da esquerda); entra no Y só com o mesmo X; acompanha o Recalcular; ⚠ quando a origem muda; renomear/excluir; excluir a análise da árvore deixa o canal desvinculado.
   * ✅ 4.6.1 Ícones das operações na barra da Nova Amostragem.
   * ✅ 4.7 Calculadora com análises (x′, y′): tokens y′/x′, domínio da expressão (tabela OU análises com o mesmo x′), resultado vira análise nova, sobrescrever desvincula (x′ reescrito é sinalizado).
   * ✅ 4.8 Ajustes: análises no painel de edição (cor/espessura/estilo/marcador), barras de erro ±σ das médias móveis no gráfico, sair do modo apaga os olhos, árvore mostra canais com análises mesmo fora do Y.
   * ✅ 4.9 Análise da calculadora na árvore: conta feita com análises (ex.: média A + média B) vira nó com várias origens, ligado a elas por um braço na árvore; serve de origem para novas análises, o Recalcular refaz a conta depois das origens e excluir uma origem leva a análise junto.
   * ✅ 4.10 Apply / Add to file: OK vira Apply (desmarca a operação e seleciona a análise nova); Add to file sai da configuração para a seção "Análise selecionada" (com 👁 Mostrar no gráfico) e funciona a qualquer momento sobre a análise clicada; excluir na árvore tira do arquivo os canais da cadeia, com confirmação.
5. ⏳ Fundir arquivos (branch `merge`): juntar colunas e análises finalizadas de vários arquivos num arquivo novo, onde tudo funciona como num arquivo comum. Cada arquivo de origem vira um **bloco** (a sua tabela, com o seu X); os dados só se misturam em operações explícitas (juntar pontos, média entre arquivos).
   * ✅ 5.1 Core: o arquivo passa a ser uma lista de blocos. Arquivo lido do disco = 1 bloco, sem mudança visível. Cada coluna sabe em que bloco está; calculadora, corte e séries trabalham na tabela da coluna; colunas de tabelas diferentes não se combinam linha a linha.
   * ✅ 5.2 Core: `fundir()` monta o arquivo novo a partir do que foi escolhido em cada arquivo (colunas + o X dele, análises finalizadas com σ). Um bloco para a tabela de cada arquivo e um para cada análise; o X de cada bloco é o X comum do arquivo fundido. Rótulos repetidos ganham o nome do arquivo ("p (ensaio1)"; se algum vier de um arquivo criado pelo Add to file, são numerados como no explorador de arquivos: "Média móvel (1)", "Média móvel (2)", 7.12); estilos das curvas vêm junto; é uma cópia (A e D não se afetam). Ainda sem tela.
   * ✅ 5.3 Tela do Merge: o botão vira um modo (área central com uma coluna por arquivo e a prévia, botão Merge no pé da prévia; painel direito com nome, X comum e resumo); o arquivo novo abre numa aba, com a lista lateral agrupada por origem. Corrigido: ligar a Nova Análise sem gráfico na tela gerava um erro do Dash (visível só no modo de depuração).
   * ✅ 5.4 Gráfico do arquivo fundido: X comum (canal próprio, sem coluna, já na caixa X:), cada curva com o X da tabela dela, análises importadas com linha + pontos e barras ±σ; calculadora por tabela (Derivada/Integral com o X dela; coluna nova na tabela das colunas usadas; sobrescrever só na mesma tabela); Nova Amostragem com o X comum; Aparar/Excluir avisam que ainda não funcionam no fundido.
   * ✅ 5.5 Corte no arquivo fundido: o trecho marcado no X comum vale para todas as tabelas de dados, cada uma cortada no próprio X; análises importadas não são cortadas; o mago avisa se algum arquivo ficou sem pontos. Análises feitas no fundido ganham ⚠ e recalculam.
   * ✅ 5.6 X comum sincronizado: arquivo base, grade ajustável (t inicial, Δt, nº de pontos), estatística por arquivo, interpolação/extrapolação linear, tabela única (A − B na Nova Análise); pergunta do mago no espaço de confirmação da toolbar para arquivos com time stamp; lista lateral agrupada pelo arquivo de origem de cada coluna.
   * ✅ 5.7 Média entre curvas (Nova Amostragem, várias origens): média de Y e σ amostral entre 2+ curvas, por janelas de Δx; origens escolhidas clicando na árvore; Preview, Apply, árvore (braço até todas as origens, canais incluídos), Add to file, ⚠/Recalcular. Vale em qualquer arquivo; no fundido, faz a média entre arquivos.
   * ✅ 5.8 Polynomial Fit com várias curvas de origem: ajuste sobre todos os pontos juntos (cada ponto com o mesmo peso); com uma curva só, o fit de sempre.
   * ✅ 5.9 Arquivo fundido: o X de cada arquivo de origem aparece na lista lateral (marcador x, no grupo do arquivo): dá para renomear e recalcular na Nova Análise (ex.: deslocar o tempo de um arquivo); não tem lixeira.
   * ✅ 5.10 Aviso do mago no Merge (time stamp): explica onde escolher e a diferença, em vez de perguntar; surge com a mesma barra de carga do Aparar/Excluir.
   * ✅ 5.11 Erros das análises liga/desliga: ícones σ (faixa) e EP (barras de erro padrão) na linha da análise, também nas análises importadas do fundido.
6. ⏳ Projetos (branch `projetos`): tela de projetos, gravação automática, árvore de arquivos, Salvar gráfico, exportar e login.
   * ✅ 6.1 Core: salvar um arquivo numa pasta e reabrir igual — dados originais e editados, canais, análises, árvore (com ⚠/Recalcular), estilos e arquivos fundidos. `arquivo.json` + tabelas em Parquet com o código do conteúdo como nome: só se grava o que mudou, e uma gravação interrompida não estraga a anterior. Ainda sem tela. Dependência nova: `pyarrow`.
   * ✅ 6.2 Core: projetos por usuário (criar, listar com busca, renomear, excluir/restaurar) e os arquivos de cada projeto (dados e gráficos), com o TXT/CSV enviado guardado byte a byte. Tudo numa pasta fora do código (`WIZZARD_DADOS`; sem ela, `~/wizzard_dados`): é a pasta do backup. Ainda sem tela.
   * ✅ 6.2.1 Leitura: colunas com o mesmo nome no cabeçalho são numeradas (`p1`, `p1 (2)`) em vez de o arquivo ser recusado.
   * ✅ 6.3 Árvore de arquivos e gravação automática: endereço por projeto (`/projeto/<id>`), estado separado por projeto, F5 e reinício voltam ao mesmo ponto, ✕ só fecha, Lixeira de 15 dias.    * ✅ 6.3.1 Add to file cria também um arquivo próprio no projeto ("Média móvel p (ensaio1).txt"), com o X, o resultado, σ e EP.
   * ✅ 6.5 Árvore aninhada e vínculo: o arquivo da análise fica debaixo do arquivo mãe e acompanha o Recalcular dela (⚠ quando desatualizada); o nome da análise vale nos dois; colunas da análise protegidas até Desvincular (🔗); Lixeira leva e traz o que está debaixo.
   * ✅ 6.6 / 6.6.1 Salvar gráfico: modo com painel (nome, PNG/JPG, cm + DPI ou pixels, proporção); a imagem vai para a árvore debaixo do arquivo e é vista por cima da tela.
   * ✅ 6.7.1 Salvar gráfico com prévia: Gerar imagem mostra a imagem antes; Gravar no projeto a guarda.
   * ✅ 6.7 Exportar: dentro do projeto, escolher arquivos, versão (modificado/original) e formato; na tela de projetos, o projeto inteiro num `.zip`.
   * ✅ 6.4 Tela de projetos como página inicial: lista, busca, criar, renomear, Lixeira de 15 dias, e voltar a ela pelo editor.
7. ⏳ Revisar arquitetura: `allow_duplicate`, renderização excessiva, cache do gráfico.
