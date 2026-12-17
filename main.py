from src.core.projeto import Repositorio
from src.gui.app import criar_app
from src.gui.sessoes import Sessoes
from src.utils.config import pasta_dos_dados


def main():
    # Os projetos ficam em pasta_dos_dados() (variável WIZZARD_DADOS).
    app = criar_app(Sessoes(Repositorio(pasta_dos_dados())))
    # threaded=True: sem isso, o servidor de desenvolvimento do Dash atende
    # UM pedido por vez — então, enquanto um arquivo grande está sendo
    # carregado/processado, qualquer outra ação na interface (trocar de
    # aba, fechar aba, marcar canal) fica na fila e a página parece
    # "travada" até o processamento anterior terminar.
    app.run(debug=True, threaded=True)


if __name__ == '__main__':
    main()  