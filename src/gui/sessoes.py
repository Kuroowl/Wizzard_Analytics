"""
Um EstadoApp por projeto em uso.

Os callbacks recebem um único 'estado' (registrar_callbacks), mas ele é um
representante: a cada pedido do navegador, aponta para o estado do projeto
que está naquela página. É o que permite dois projetos (ou duas pessoas) ao
mesmo tempo sem mudar os callbacks.

Como o pedido diz qual é o projeto: o endereço da página é /projeto/<id>, e
um trecho de JavaScript (scripts_js.py) põe esse id no cabeçalho X-Projeto
de todo pedido do Dash. O id só diz QUAL; se a pessoa PODE abrir é conferido
aqui, pelo dono.

Depois de cada pedido, o que mudou é salvo. O estado fica na memória deste
processo: o servidor roda com um processo só (várias threads).
"""

import io
import logging
import threading
import time

from flask import has_request_context, request, send_file
from werkzeug.local import LocalProxy

from src.core.exportar import zip_do_projeto
from src.core.imagem import FORMATOS, formato_de
from src.core.projeto import DONO_LOCAL, ErroDeProjeto, NaoEncontrado
from src.gui.estado import EstadoApp

log = logging.getLogger(__name__)

CABECALHO_PROJETO = 'X-Projeto'
CABECALHO_SALVO = 'X-Salvo'
# A árvore de arquivos mudou por conta própria (ex.: ⚠ de um vinculado): a página a redesenha.
CABECALHO_ARVORE = 'X-Arvore'
# Passos do Desfazer/Refazer da aba ativa ('desfazer,refazer'): o navegador
# apaga ou acende os itens do menu Editar.
CABECALHO_DESFAZER = 'X-Desfazer'
CAMINHO_PROJETO = '/projeto/'

# Projeto sem uso sai da memória (está salvo) e volta quando alguém mexe nele.
SEGUNDOS_NA_MEMORIA = 60 * 60
SEGUNDOS_ENTRE_LIMPEZAS = 24 * 60 * 60


def dono_atual() -> str:
    """Quem está fazendo o pedido. Um dono só, até existir login (6.7)."""
    return DONO_LOCAL


class Sessoes:

    def __init__(self, repositorio):
        self.repositorio = repositorio
        self.estado = LocalProxy(self._estado_do_pedido)
        self._estados = {}              # (dono, id do projeto) -> [estado, último uso]
        self._trava = threading.RLock()
        self._ultima_limpeza = None

    # --- Qual estado -----------------------------------------------------

    def _estado_do_pedido(self) -> EstadoApp:
        id_projeto = self.projeto_do_pedido()
        if not id_projeto:
            # Ao montar o app, ou na tela de projetos. Um vazio NOVO a cada
            # vez: nada do que for posto nele chega a outra pessoa.
            return EstadoApp()
        return self.abrir(dono_atual(), id_projeto)

    @staticmethod
    def projeto_do_pedido() -> str | None:
        """O id do projeto da página; None na tela de projetos."""
        return (request.headers.get(CABECALHO_PROJETO) or None) if has_request_context() else None

    def abrir(self, dono: str, id_projeto: str) -> EstadoApp:
        """O estado do projeto, carregado do disco na primeira vez. NaoEncontrado se não é do dono."""
        chave, agora = (dono, id_projeto), time.monotonic()
        with self._trava:
            entrada = self._estados.get(chave)
            if entrada is None:
                self._dispensar_parados(agora)
                estado = EstadoApp(self.repositorio.projeto(dono, id_projeto))
                estado.restaurar_sessao()
                entrada = self._estados[chave] = [estado, agora]
            entrada[1] = agora
            return entrada[0]

    def _dispensar_parados(self, agora) -> None:
        for chave, (estado, uso) in list(self._estados.items()):
            if agora - uso > SEGUNDOS_NA_MEMORIA:
                try:
                    estado.salvar()
                except NaoEncontrado:
                    pass
                except OSError:
                    log.exception('Não salvou; o projeto %s continua na memória.', chave[1])
                    continue
                del self._estados[chave]

    # --- Ligação com o servidor -------------------------------------------

    def instalar(self, servidor) -> None:
        servidor.before_request(self._antes)
        servidor.after_request(self._depois)
        servidor.add_url_rule(CAMINHO_PROJETO + '<id_projeto>/imagem/<id_arquivo>', 'imagem_do_projeto',
                              self._servir_imagem)
        servidor.add_url_rule('/baixar/projeto/<id_projeto>', 'baixar_projeto', self._baixar_projeto)

    def _baixar_projeto(self, id_projeto):
        """O projeto inteiro num .zip (tela de projetos). Arquivos abertos: como estão na memória."""
        dono = dono_atual()
        try:
            projeto = self.repositorio.projeto(dono, id_projeto)
            with self._trava:
                entrada = self._estados.get((dono, id_projeto))
            abrir = (lambda i: entrada[0]._arquivo(i)[0]) if entrada else projeto.abrir
            nome, conteudo = zip_do_projeto(projeto, abrir)
        except ErroDeProjeto:
            return 'Projeto não encontrado.', 404
        return send_file(io.BytesIO(conteudo), mimetype='application/zip', as_attachment=True, download_name=nome)

    def _servir_imagem(self, id_projeto, id_arquivo):
        """
        A imagem para ver (sobreposição, nova guia) ou baixar (?baixar=1).
        Só para o dono do projeto, como todo o resto.
        """
        try:
            projeto = self.repositorio.projeto(dono_atual(), id_projeto)
            info = projeto.arquivo_info(id_arquivo)
            conteudo = projeto.ler_imagem(id_arquivo)
        except ErroDeProjeto:
            return 'Imagem não encontrada.', 404
        resposta = send_file(io.BytesIO(conteudo), mimetype=FORMATOS[formato_de(conteudo)][1],
                             as_attachment=bool(request.args.get('baixar')), download_name=info.nome)
        resposta.headers['Cache-Control'] = 'private, no-cache'
        return resposta

    def _antes(self):
        self._limpar_lixeira()
        id_projeto = self.projeto_do_pedido()
        if request.path.startswith(CAMINHO_PROJETO):
            id_projeto = request.path[len(CAMINHO_PROJETO):].strip('/').split('/')[0]
        if id_projeto:
            try:
                # Conferido a cada pedido, mesmo com o projeto já na memória:
                # ele pode ter sido excluído noutra janela.
                self.repositorio.projeto(dono_atual(), id_projeto)
                self.abrir(dono_atual(), id_projeto)
            except NaoEncontrado:
                if request.path.startswith(CAMINHO_PROJETO):
                    return 'Projeto não encontrado. <a href="/">Ver os projetos</a>', 404
                self._estados.pop((dono_atual(), id_projeto), None)
                # Resposta pronta, não abort(404): com debug=True o Dash
                # transforma o abort em erro 500, e a página não avisaria.
                return 'Projeto não encontrado.', 404
        return None

    def _depois(self, resposta):
        if request.path == '/_dash-layout':
            # O mesmo endereço serve a tela de projetos e cada projeto: o
            # navegador não pode reaproveitar a resposta de um no outro.
            resposta.headers['Cache-Control'] = 'no-store'
        if request.path != '/_dash-update-component' or not self.projeto_do_pedido():
            return resposta
        if resposta.status_code == 404:
            return resposta
        try:
            estado = self._estado_do_pedido()
            if estado.salvar():
                resposta.headers[CABECALHO_SALVO] = 'sim'
            if estado.arvore_mudou:
                estado.arvore_mudou = False
                resposta.headers[CABECALHO_ARVORE] = 'mudou'
            resposta.headers[CABECALHO_DESFAZER] = (
                f'{estado.pode_desfazer(estado.aba_ativa)},{estado.pode_refazer(estado.aba_ativa)}')
        except NaoEncontrado:
            pass
        except Exception:
            # A ação do usuário já foi feita e está na memória: a resposta
            # segue, com o aviso. O próximo pedido tenta de novo.
            log.exception('Não foi possível salvar o projeto.')
            resposta.headers[CABECALHO_SALVO] = 'erro'
        return resposta

    def _limpar_lixeira(self) -> None:
        """No primeiro pedido e depois uma vez por dia."""
        agora = time.monotonic()
        with self._trava:
            if self._ultima_limpeza is not None and agora - self._ultima_limpeza < SEGUNDOS_ENTRE_LIMPEZAS:
                return
            self._ultima_limpeza = agora
        try:
            self.repositorio.limpar_excluidos()
        except Exception:
            log.exception('Não foi possível limpar a Lixeira.')
