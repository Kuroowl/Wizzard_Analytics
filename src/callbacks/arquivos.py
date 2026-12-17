"""
Callbacks de arquivos: carregar um arquivo pela área de upload.

(Fundir e exportar arquivos também morarão aqui quando forem implementados.)
"""
from dash import Input, Output, State, no_update
from dash.exceptions import PreventUpdate

from src.callbacks._comum import estados_toolbar
from src.gui.feedback import Feedback, saida_feedback
from src.gui.renderizadores import renderizar_area_grafico
from src.gui.rodape import obter_estado_rodape
from src.utils.helpers import carregar_dados_de_bytes, conteudo_do_upload


def registrar_callbacks_arquivos(app, estado):

    @app.callback(
        Output('aba-ativa-store', 'data'),
        saida_feedback('upload'),
        Output('nova-analise', 'disabled'),
        Output('fundir-arquivos', 'disabled'),
        Output('nova-amostra', 'disabled'),
        Output('exportar-dados', 'disabled'),
        Output('container-grafico', 'children', allow_duplicate=True),
        Output('rodape-info-arquivo', 'children'),
        Output('rodape-alerta-badge', 'children'),
        Output('rodape-alerta-badge', 'className'),
        Output('rodape-alerta-popup', 'children'),
        # Esvazia o campo: sem isto, enviar o mesmo arquivo de novo (depois de
        # excluí-lo, por exemplo) não disparava nada.
        Output('upload-arquivo', 'contents'),
        Input('upload-arquivo', 'contents'),
        State('upload-arquivo', 'filename'),
        State('aba-ativa-store', 'data'),
        prevent_initial_call=True,
    )
    def ao_fazer_upload(conteudo, nome_arquivo, aba_atual):
        if conteudo is None:
            raise PreventUpdate

        try:
            # Nome que o projeto já tem: o novo ganha um número ('a (2).csv').
            nome_enviado, nome_arquivo = nome_arquivo, estado.nome_livre(nome_arquivo)
            original = conteudo_do_upload(conteudo)
            df, avisos, info = carregar_dados_de_bytes(original, nome_arquivo)
            estado.adicionar_arquivo(nome_arquivo, df, avisos, info, original=original)

            # FORÇA a re-renderização da área central para desenhar a grade azul
            area_grafico = renderizar_area_grafico(estado)

            # Mensagem TEMPORÁRIA: aparece, some sozinha em ~3.5s e dá lugar
            # à próxima instrução — quem cuida do timer é o rodapé.
            feedback = Feedback.sucesso(
                f"Arquivo '{nome_arquivo}' carregado com sucesso!",
                depois=Feedback.instrucao('Escolha uma opção de gráfico...'),
            )

            if nome_arquivo != nome_enviado:
                feedback = Feedback.aviso(
                    f"O projeto já tem um arquivo chamado '{nome_enviado}': este entrou como '{nome_arquivo}'.")

            # Só 1 coluna numérica: o core criou o índice implícito como X
            # (Arquivo.criar_de_leitura). O mago avisa na hora (além do ⚠
            # do rodapé) e já diz o próximo passo — aviso PERSISTENTE, porque
            # é mais longo que uma mensagem temporária dá tempo de ler.
            arquivo = estado.arquivos[nome_arquivo]
            if arquivo.indice_implicito:
                unica = next((arquivo.rotulo(c) for c in arquivo.colunas_visiveis()), '')
                feedback = Feedback.aviso(
                    f"'{nome_arquivo}' tem só uma coluna numérica: o eixo X será o "
                    f"índice das amostras (0, 1, 2…). Clique em '{unica}' para o eixo Y."
                )

            # O arquivo recém-carregado ainda não tem gráfico gerado, então
            # 'aparar-dados'/'excluir-dados'/'exportar-grafico' continuam
            # desabilitados (não fazem parte deste callback — ver
            # gerar_grafico_serie_temporal). Só o que depende de "existe
            # arquivo" muda aqui: nova-analise e exportar-dados. 'nova-amostra'
            # depende do gráfico, que o arquivo novo ainda não tem.
            sem_arquivo, sem_2_arquivos, sem_grafico = estados_toolbar(estado, nome_arquivo)

            return (nome_arquivo, feedback,
                    sem_arquivo, sem_2_arquivos, sem_grafico, sem_arquivo,
                    area_grafico,
                    *obter_estado_rodape(estado, nome_arquivo), None)
        except Exception as e:
            sem_arquivo, sem_2_arquivos, sem_grafico = estados_toolbar(estado, aba_atual)
            feedback = Feedback.erro(f'Erro ao abrir arquivo: {e}')
            return (aba_atual, feedback,
                    sem_arquivo, sem_2_arquivos, sem_grafico, sem_arquivo,
                    no_update,
                    *obter_estado_rodape(estado, aba_atual), None)
