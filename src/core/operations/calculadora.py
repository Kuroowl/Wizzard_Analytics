"""
Vocabulário fixo de tokens da calculadora do modo 'Nova Análise' (ver
renderizar_calculadora_barra/renderizar_calculadora_botoes em
src/gui/renderizadores.py e a barra de cálculo dentro de
'#area-modo-nova-analise').

Cada token é um par (display, codigo):
  - display: o texto mostrado no BOTÃO e ecoado (como um "chip"
    colorido, não texto solto — ver renderizar_calculadora_barra) na
    barra de expressão quando clicado.
  - codigo: o fragmento de Python de VERDADE, concatenado com os
    outros tokens clicados e avaliado só na hora de 'Criar' (ver
    avaliar_expressao_calculadora logo abaixo) — 'np.' aqui sempre se
    refere a numpy, injetado explicitamente no namespace restrito da
    avaliação, nunca ao módulo importado neste arquivo.

Os tokens de COLUNA (um botão por canal visível do arquivo ativo) não
vivem aqui — são gerados dinamicamente por arquivo em
renderizar_calculadora_barra/_botoes, já que dependem de qual
arquivo/aba está ativa. Só o vocabulário FIXO (operadores, funções)
mora aqui.
"""

import re
from dataclasses import dataclass

import numpy as np
import pandas as pd


NUMEROS = [
    # Grade estilo teclado numérico de calculadora de verdade (7-8-9 /
    # 4-5-6 / 1-2-3 / 0-.) — separado de OPERADORES (logo abaixo) de
    # propósito: os dois eram um grid só antes, misturando números e
    # símbolos sem distinção visual nenhuma. Ver '.calculadora-token-
    # numero' (fundo claro/neutro) em edit_menu.css.
    ('7', '7'), ('8', '8'), ('9', '9'),
    ('4', '4'), ('5', '5'), ('6', '6'),
    ('1', '1'), ('2', '2'), ('3', '3'),
    ('0', '0'), ('.', '.'),
]

OPERADORES = [
    # Símbolos/operadores — cor DIFERENTE de NUMEROS (ver
    # '.calculadora-token-operador', fundo âmbar, em edit_menu.css),
    # igual toda calculadora física separa visualmente a coluna de
    # operadores do teclado numérico.
    ('÷', '/'), ('×', '*'), ('−', '-'), ('+', '+'),
    ('(', '('), (')', ')'),
]

FUNCOES = [
    # Cada função abre parêntese sozinha — o usuário fecha com o ')' de
    # OPERADORES (mesmo espírito de digitar 'sin(' numa calculadora
    # científica de verdade: abre, digita/clica o argumento — um botão
    # de coluna, um número, ou uma sub-expressão inteira com operações
    # internas — e fecha).
    ('sin(', 'np.sin('),
    ('cos(', 'np.cos('),
    ('tan(', 'np.tan('),
    ('√(', 'np.sqrt('),
    ('log₁₀(', 'np.log10('),
    ('ln(', 'np.log('),
    ('exp(', 'np.exp('),
    ('abs(', 'np.abs('),
]

OPERACOES_RAPIDAS = [
    # Mudança de proposta: ANTES estas eram botões de AÇÃO IMEDIATA
    # (clicar computava na hora, sobre as colunas já clicadas na
    # expressão) — agora têm a MESMA forma/comportamento de sin(/cos(
    # acima: abrem parêntese, o usuário clica a coluna (ou uma
    # sub-expressão com operações internas) que quer usar como
    # argumento, e fecha o parêntese — viram FUNÇÕES de verdade dentro
    # da linguagem da expressão (ver Derivada/Integral/Media/Maximo/
    # Minimo, injetadas no namespace de avaliar_expressao_calculadora
    # logo abaixo), não mais um mecanismo à parte com resultado
    # "pendente".
    #
    # Símbolo auxiliar antes do nome (∂, ∫, x̄, ↑, ↓) — pedido
    # explícito, pra reconhecer o botão de relance sem precisar ler o
    # texto inteiro.
    ('∂ Derivada(', 'Derivada('),
    ('∫ Integral(', 'Integral('),
    ('x̄ Média(', 'Media('),
    ('↑ Máximo(', 'Maximo('),
    ('↓ Mínimo(', 'Minimo('),
]


def balanco_parenteses_calculadora(tokens_expressao):
    """
    Soma quantos '(' a mais (ou a menos) existem no 'codigo' acumulado
    dos tokens já clicados — usada pra:
      1) desabilitar visualmente 'Criar' (ver '.calculadora-btn-criar-
         desabilitado', central_menu.css / renderizar_calculadora_
         barra) enquanto a expressão tiver parêntese aberto, ANTES de
         deixar o usuário tentar (e tomar um erro cru do Python tipo
         "'(' was never closed" — foi exatamente isso que aconteceu:
         a expressão 'np.log(col[...' sem o ')' final);
      2) a validação amigável em 'avaliar_expressao_calculadora'
         abaixo, que troca esse erro cru por uma mensagem que explica
         o problema de verdade.

    Cada token de FUNÇÃO ('np.log(' etc.) ou o '(' solto de OPERADORES
    conta como abertura; o ')' solto conta como fechamento — não
    precisamos olhar dentro de 'col[...]' porque colunas usam colchete,
    nunca parêntese (ver _botao_token_calculadora/colunas_pares,
    renderizadores.py). Devolve 0 se balanceado, >0 se falta fechar,
    <0 se sobrou ')' (nunca deveria acontecer clicando só pelos
    botões, mas o cálculo cobre o caso mesmo assim).
    """
    codigo = ''.join(t.get('codigo', '') for t in (tokens_expressao or []))
    return codigo.count('(') - codigo.count(')')


def calc_criar_desabilitado(tokens_expressao, tipo_destino, nome_novo_canal, coluna_destino):
    """
    TUDO que faz o botão 'Criar' nascer/ficar desabilitado — usada
    tanto pela reconstrução completa da barra (renderizar_calculadora_
    barra, chamada a cada token clicado/apagado/limpo) quanto por uma
    callback LEVE à parte (atualizar_estado_botao_criar_calculadora,
    callbacks.py) que reage a digitação no nome/troca do dropdown sem
    precisar reconstruir a barra inteira — as duas PRECISAM concordar
    nesta mesma regra, senão o botão pisca entre habilitado/desabilitado
    dependendo de qual callback rodou por último.

    Quatro motivos pra desabilitar (qualquer um já basta):
      0) expressão vazia — antes ficava escondido porque o nome digitado
         sumia a cada token (e o nome vazio já travava o botão); com o
         nome preservado, o botão ficava clicável só pra dar o erro
         "a expressão está vazia" depois do clique;
      1) parêntese aberto sem fechar (ver balanco_parenteses_
         calculadora acima) — expressão ainda incompleta;
      2) modo 'Nova coluna' com o campo de nome vazio — não dá pra
         criar uma coluna sem nome (pedido explícito: antes o botão
         ficava clicável mesmo vazio, só falhava DEPOIS do clique com
         uma mensagem de erro);
      3) modo 'Coluna existente' sem nenhuma coluna escolhida no
         dropdown pra sobrescrever — mesmo raciocínio do (2).
    """
    if not tokens_expressao:
        return True
    if balanco_parenteses_calculadora(tokens_expressao) != 0:
        return True
    modo_nova = (tipo_destino or 'nova') != 'existente'
    if modo_nova:
        return not (nome_novo_canal or '').strip()
    return not coluna_destino


# ============================================================================
# Domínio da expressão: tabela (colunas) OU análises (x', y')
# ============================================================================
# Tokens de dados na expressão:
#   col['nome']   coluna da tabela (df_editado do bloco dela)
#   der['nome']   y' de uma análise de 'Análises do arquivo' (Add)
#   derx['nome']  x' dessa análise
# Uma análise tem tamanho e X próprios: não se mistura com colunas da tabela
# (não preenchemos com None nem interpolamos), e duas análises só se
# combinam se tiverem EXATAMENTE o mesmo x'.
_REF_DADO = re.compile(r"\b(col|der|derx)\[(['\"])(.*?)\2\]")


@dataclass
class ResultadoCalculo:
    """
    valores     o resultado (pd.Series)
    analise     None = domínio da tabela (cabe numa coluna do df);
                senão, nome interno de uma análise usada na expressão —
                o resultado tem o tamanho e o x' dela
    """
    valores: pd.Series
    analise: str | None = None
    bloco: object = None      # domínio da tabela: o Bloco (tabela) das colunas usadas

    @property
    def em_analise(self) -> bool:
        return self.analise is not None


def bloco_da_expressao(codigo, arquivo):
    """
    A tabela (Bloco) onde uma expressão de colunas é avaliada: a das colunas
    que ela usa (todas da mesma — ValueError se não). Colunas que não
    existem (mais) ficam de fora: a avaliação dá a mensagem certa pra elas.
    """
    usadas = [nome for tipo, _, nome in _REF_DADO.findall(codigo or '') if tipo == 'col']
    return arquivo.bloco_das_colunas([n for n in usadas if arquivo.tem_coluna(n)])


def analises_da_expressao(codigo):
    """Nomes das análises (der/derx) usadas na expressão, na ordem em que aparecem."""
    nomes = []
    for tipo, _, nome in _REF_DADO.findall(codigo or ''):
        if tipo in ('der', 'derx') and nome not in nomes:
            nomes.append(nome)
    return nomes


def _conferir_mesmo_x(nomes, series, rotulos):
    base = series[nomes[0]]
    for nome in nomes[1:]:
        outra = series[nome]
        if len(outra) != len(base) or not np.array_equal(outra.x, base.x):
            raise ValueError(f"'{rotulos.get(nomes[0], nomes[0])}' e '{rotulos.get(nome, nome)}' não têm o mesmo x': "
                             'só análises com os mesmos pontos em X se combinam.')


def dominio_da_expressao(codigo, arquivo):
    """
    None (tabela) ou o nome da 1ª análise referenciada. ValueError se a
    expressão mistura tabela e análise, ou análises com x' diferentes.
    """
    usa_tabela = any(tipo == 'col' for tipo, _, _ in _REF_DADO.findall(codigo or ''))
    analises = analises_da_expressao(codigo)
    if not analises:
        return None
    for nome in analises:
        if nome not in arquivo.canais_derivados:
            raise ValueError('uma das análises da expressão não existe mais — monte a expressão de novo.')
    if usa_tabela:
        raise ValueError("não dá pra misturar colunas do arquivo com análises (x', y'): "
                         'elas têm tamanhos e X diferentes.')
    _conferir_mesmo_x(analises, {n: arquivo.canais_derivados[n].serie for n in analises},
                      {n: arquivo.canais_derivados[n].rotulo for n in analises})
    return analises[0]


def avaliar_com_series(codigo, series, arquivo, estado, rotulos=None):
    """
    Refaz uma expressão de análises com séries DADAS no lugar de der/derx
    ({nome usado na expressão: Serie}) — é o Recalcular de uma análise da
    calculadora: as séries são os resultados ATUAIS das análises de origem.
    Devolve (x, valores). ValueError se faltar uma série ou os x' não
    baterem mais (ex: uma origem foi recalculada com outros pontos).
    """
    nomes = analises_da_expressao(codigo)
    if not nomes:
        raise ValueError('a expressão não usa nenhuma análise.')
    faltando = [n for n in nomes if n not in series]
    if faltando:
        raise ValueError('uma das análises de origem não existe mais.')
    _conferir_mesmo_x(nomes, series, rotulos or {})
    base = series[nomes[0]]
    valores = _avaliar(codigo, arquivo, estado, base, series)
    return base.x, valores.to_numpy(dtype=float)


def avaliar_calculo(codigo, arquivo, estado):
    """
    Avalia a expressão no domínio certo (ver dominio_da_expressao) e
    devolve um ResultadoCalculo. Mesmas funções e mesma segurança de
    avaliar_expressao_calculadora (abaixo); no domínio de uma análise,
    Derivada/Integral usam o x' dela e Media/Maximo/Minimo repetem o
    escalar no tamanho dela.
    """
    analise = dominio_da_expressao(codigo, arquivo)
    if analise is None:
        return ResultadoCalculo(_avaliar(codigo, arquivo, estado, None), bloco=bloco_da_expressao(codigo, arquivo))
    series = {n: c.serie for n, c in arquivo.canais_derivados.items()}
    return ResultadoCalculo(_avaliar(codigo, arquivo, estado, series[analise], series), analise)


def avaliar_expressao_calculadora(codigo, arquivo, estado):
    """Só o domínio da tabela: devolve a Series pronta pra virar coluna (ver _avaliar)."""
    resultado = avaliar_calculo(codigo, arquivo, estado)
    if resultado.em_analise:
        raise ValueError("a expressão usa análises (x', y'): o resultado não cabe numa coluna do arquivo.")
    return resultado.valores


def _avaliar(codigo, arquivo, estado, base, series=None):
    """
    Avalia 'codigo' (a concatenação dos 'codigo' de cada token
    clicado, ver 'calc-expressao-store' em layout.py) contra as
    colunas da tabela do arquivo (o bloco delas) e devolve uma pd.Series pronta
    pra virar uma coluna nova.

    'estado' (o EstadoApp global) é necessário agora porque
    Derivada()/Integral() (ver namespace_seguro abaixo) precisam saber
    qual é o eixo X do arquivo (resolver_eixo_x) — antes isso vivia só
    em 'aplicar_operacao_rapida', separado deste motor; as duas
    funções se fundiram numa só agora que Derivada/Integral também são
    funções de expressão, não mais um mecanismo à parte.

    FUNÇÕES INJETADAS (além de 'col'/'np', ver namespace_seguro):
      - Media(x)/Maximo(x)/Minimo(x): 'x' pode ser uma coluna
        (col['A']) OU uma sub-expressão inteira (col['A']+col['B']) —
        calcula o escalar (média/máximo/mínimo) e devolve um ARRAY DO
        MESMO TAMANHO do arquivo, com esse escalar repetido em toda
        linha. É de propósito: plotado, vira uma linha HORIZONTAL
        interceptando o valor calculado (ex: uma reta na altura do
        máximo de uma curva), não um número solto.
      - Derivada(x)/Integral(x): idem sobre o eixo X do arquivo
        (resolver_eixo_x) — derivada numérica (np.gradient) ou
        integral cumulativa (trapézio), ambas devolvendo um array do
        mesmo tamanho do arquivo.

    SEGURANÇA: 'codigo' só pode conter fragmentos que ESTE módulo
    definiu (NUMEROS/OPERADORES/FUNCOES/OPERACOES_RAPIDAS) mais
    'col["<nome_interno>"]' pros tokens de coluna (gerados em
    renderizar_calculadora_barra/_botoes com nome_interno passado por
    'repr()', não concatenação de string crua) — nunca texto livre
    digitado pelo usuário. Mesmo assim, o eval roda com
    '__builtins__' vazio (bloqueia 'import', 'open', 'exec' etc.) e só
    os nomes explicitamente listados em 'namespace_seguro', então
    mesmo um bug de token não vira uma porta pra executar código
    arbitrário.

    Levanta ValueError com uma mensagem amigável (pra virar mensagem
    do mago) se a expressão estiver vazia, malformada, ou não
    referenciar coluna nenhuma dando um resultado que não é uma
    Series/array do mesmo tamanho do df.
    """
    from src.core.plotting.plotter import resolver_eixo_x

    codigo = (codigo or '').strip()
    if not codigo:
        raise ValueError('a expressão está vazia.')

    # Checagem amigável ANTES do eval — sem isso, esquecer de fechar um
    # parêntese (clicar em 'sin(' e não clicar em ')' depois) estourava
    # direto o SyntaxError cru do Python ("'(' was never closed
    # (<string>, line 1)") na cara do usuário. Mesma conta de
    # balanco_parenteses_calculadora acima, só que sobre a STRING
    # final (cobre igual, já que 'codigo' é a concatenação exata dos
    # 'codigo' de cada token).
    faltando = codigo.count('(') - codigo.count(')')
    if faltando > 0:
        raise ValueError(
            f"faltou fechar {faltando} parêntese{'s' if faltando > 1 else ''} "
            "— clique em ')' antes de Criar."
        )
    if faltando < 0:
        raise ValueError("tem um ')' sobrando sem um '(' pra combinar.")

    # Domínio da tabela: as colunas da expressão se combinam linha a linha,
    # então precisam estar na mesma tabela (bloco) do arquivo — num arquivo
    # comum há uma só. Colunas que não existem (mais) ficam de fora daqui:
    # o eval abaixo dá a mensagem certa pra elas (KeyError).
    # 'base' None = domínio da tabela; senão a Serie (x', y') que dá o
    # tamanho e o x' do resultado, e 'series' as análises disponíveis como
    # der/derx ({nome: Serie}) — só as do mesmo tamanho.
    if base is None:
        bloco = bloco_da_expressao(codigo, arquivo)
        df = bloco.df_editado
        indice = df.index
        col = {nome: df[nome] for nome in df.columns}
        der, derx = {}, {}
    else:
        indice = pd.RangeIndex(len(base))
        col = {}
        mesmas = {n: s for n, s in (series or {}).items() if len(s) == len(base)}
        der = {n: pd.Series(s.y, index=indice) for n, s in mesmas.items()}
        derx = {n: pd.Series(s.x, index=indice) for n, s in mesmas.items()}
    n_linhas = len(indice)

    def _eixo_x():
        if base is not None:
            return base.x.astype(float)
        coluna_x = resolver_eixo_x(estado, arquivo)
        if coluna_x not in df.columns:      # arquivo fundido: o X da tabela das colunas
            coluna_x = bloco.eixo_x or coluna_x
        return df[coluna_x].to_numpy(dtype=float)

    def _como_serie(valor):
        """Normaliza o argumento de Media/Maximo/Minimo/Derivada/
        Integral pra uma pd.Series alinhada ao índice do df — aceita
        tanto uma coluna direta (col['X']) quanto uma sub-expressão
        já resolvida pelo eval (col['X']+col['Y'], np.sin(col['X']),
        um escalar puro etc.)."""
        if isinstance(valor, pd.Series):
            return valor
        if np.isscalar(valor):
            return pd.Series([valor] * n_linhas, index=indice)
        return pd.Series(valor, index=indice)

    def Media(valor):
        serie = _como_serie(valor)
        return pd.Series(serie.mean(), index=indice)

    def Maximo(valor):
        serie = _como_serie(valor)
        return pd.Series(serie.max(), index=indice)

    def Minimo(valor):
        serie = _como_serie(valor)
        return pd.Series(serie.min(), index=indice)

    def Derivada(valor):
        serie = _como_serie(valor)
        x = _eixo_x()
        y = serie.to_numpy(dtype=float)
        return pd.Series(np.gradient(y, x), index=indice)

    def Integral(valor):
        # Trapézio cumulativo — mesmo espírito de
        # 'integral_coluna(..., retorno="cumulativa")' em
        # src/core/operations/math.py, só reimplementado aqui direto
        # em numpy porque opera sobre uma Series/sub-expressão
        # qualquer, não um NOME de coluna (a função de math.py só
        # aceita nomes de coluna, não uma expressão arbitrária já
        # calculada).
        serie = _como_serie(valor)
        x = _eixo_x()
        y = serie.to_numpy(dtype=float)
        if len(x) < 2:
            return pd.Series(np.zeros(n_linhas), index=indice)
        area = np.concatenate(([0.0], np.cumsum(np.diff(x) * (y[:-1] + y[1:]) / 2.0)))
        return pd.Series(area, index=indice)

    namespace_seguro = {
        'col': col, 'der': der, 'derx': derx, 'np': np,
        'Media': Media, 'Maximo': Maximo, 'Minimo': Minimo,
        'Derivada': Derivada, 'Integral': Integral,
    }

    try:
        resultado = eval(codigo, {'__builtins__': {}}, namespace_seguro)  # noqa: S307 — namespace restrito, ver docstring
    except ZeroDivisionError:
        raise ValueError('divisão por zero na expressão.')
    except KeyError as e:
        # Só acontece se o token de coluna referenciar um nome que não
        # existe (mais) em 'df_editado' — ex: a coluna foi excluída
        # entre o clique no botão e o 'Criar', ou (antes da correção
        # em criar_canal_calculado_calculadora, callbacks.py) o botão
        # da coluna ficava "preso" desatualizado no painel até um
        # recarregamento de página. Mensagem separada da genérica
        # abaixo porque este caso tem uma AÇÃO clara pro usuário
        # tomar (recarregar a lista de colunas), diferente de um erro
        # de sintaxe.
        raise ValueError(
            f'a coluna {e} não foi encontrada nos dados atuais desta aba '
            "— se ela acabou de ser criada, tente montar a expressão de novo "
            "(a lista de colunas foi atualizada)."
        )
    except Exception as e:
        raise ValueError(f'expressão inválida ({e}).')

    if np.isscalar(resultado) or isinstance(resultado, (int, float, np.number)):
        # Expressão sem coluna nenhuma (ex: '2+2') — permite, mas
        # espalha o mesmo valor em todas as linhas, pra virar uma
        # coluna de verdade (constante) em vez de recusar.
        resultado = pd.Series([resultado] * n_linhas, index=indice)
    elif len(resultado) != n_linhas:
        raise ValueError('o resultado não tem o mesmo número de linhas do arquivo.')
    elif not isinstance(resultado, pd.Series):
        resultado = pd.Series(np.asarray(resultado), index=indice)

    return resultado
