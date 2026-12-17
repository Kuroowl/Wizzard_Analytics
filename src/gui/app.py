from dash import Dash

from src.gui.layout import montar_layout
from src.callbacks import registrar_callbacks
from src.gui.scripts_js import construir_index_string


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
    app.layout = lambda: montar_layout(sessoes.estado)
    registrar_callbacks(app, sessoes.estado)
    sessoes.instalar(app.server)
    return app
