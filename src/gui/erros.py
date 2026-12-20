"""
Ícones liga/desliga dos erros de uma análise (σ e erro padrão), ao lado do
lápis — nas linhas de 'Análises do arquivo' / caixa Y: e, num arquivo
fundido, nas análises importadas (colunas com σ / EP).

Um ícone por erro que a análise tem: a média móvel e a média entre curvas
têm os dois; uma análise sem erro (downsampling, fit...) não tem nenhum.
O clique é tratado em alternar_erro_lateral (src/callbacks/analises.py).
"""
from dash import html

from src.gui.components import icone

from src.core.derivados import ERRO_PADRAO, ERRO_SIGMA

TEXTO = {ERRO_SIGMA: 'Desvio padrão (σ)', ERRO_PADRAO: 'Erro padrão (Σ)'}
# Ícones dos botões (system_icon): σ (desvio padrão) e Σ (erro padrão) em SVG.
# A cor segue a do botão (apagado / verde quando ligado).
ICONE = {ERRO_SIGMA: 'system_icon/sigma-icon.svg', ERRO_PADRAO: 'system_icon/sigma-maiusculo-icon.svg'}
TAMANHO_ICONE = 14
DICA = {
    ERRO_SIGMA: 'Desvio padrão (σ): a dispersão dos valores que entraram em cada ponto. '
                'Desenhado como uma faixa ± σ em volta da curva.',
    ERRO_PADRAO: 'Erro padrão da média (σ/√N): a incerteza do próprio ponto médio. '
                 'Desenhado como barras de erro em cada ponto.',
}


def botoes_erro(arquivo, aba_ativa, nome):
    """Os ícones de erro do canal 'nome' (lista vazia se ele não tem erro)."""
    botoes = []
    for tipo in arquivo.erros_do_canal(nome):
        ligado = arquivo.erro_visivel(nome, tipo)
        estado = 'ligado — clique para esconder' if ligado else 'desligado — clique para mostrar'
        botoes.append(html.Button(
            icone(ICONE[tipo], tamanho=TAMANHO_ICONE),
            id={'type': 'botao-erro', 'arquivo': aba_ativa, 'canal': nome, 'erro': tipo},
            className='canal-erro-btn' + (' ligado' if ligado else ''),
            title=f'{DICA[tipo]}\n({estado})', n_clicks=0, **{'aria-label': TEXTO[tipo]},
        ))
    return botoes
