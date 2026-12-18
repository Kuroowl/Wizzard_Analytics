from dash import Dash

from src.callbacks import registrar_callbacks
from src.callbacks.projetos import registrar_callbacks_projetos
from src.core.projeto import NaoEncontrado
from src.gui.layout import montar_layout
from src.gui.projetos import montar_pagina_projetos
from src.gui.scripts_js import construir_index_string
from src.gui.sessoes import dono_atual


FONTES_GOOGLE = 'https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap'


def criar_app(sessoes):
    """
    Monta o app Dash. 'sessoes' (src/gui/sessoes.py) decide, a cada pedido,
    de qual projeto é o 'estado' que o layout e os callbacks usam.
    """
    app = Dash(__name__, external_stylesheets=[FONTES_GOOGLE], suppress_callback_exceptions=True)
    app.title = 'Wizard Analytics'
    app.index_string = construir_index_string()
    # Função, não um layout pronto: a página é montada a cada carregamento,
    # com o que está aberto no projeto (é assim que o F5 volta ao mesmo ponto).
    def pagina():
        if sessoes.projeto_do_pedido():
            try:
                return montar_layout(sessoes.estado)
            except NaoEncontrado:
                # Quem recusa o pedido é Sessoes. Mas o Dash monta a página
                # uma vez DENTRO do primeiro pedido depois de ligar, e ele
                # pode vir de uma janela esquecida num projeto excluído.
                pass
        # Sem projeto no endereço ('/'), é a tela de projetos.
        return montar_pagina_projetos(sessoes.repositorio, dono_atual())

    app.layout = pagina
    registrar_callbacks(app, sessoes.estado)
    registrar_callbacks_projetos(app, sessoes.repositorio)
    sessoes.instalar(app.server)
    return app
