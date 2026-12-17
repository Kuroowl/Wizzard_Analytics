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

import logging
import threading
import time

from flask import abort, has_request_context, redirect, request
from werkzeug.local import LocalProxy

from src.core.projeto import DONO_LOCAL, NaoEncontrado
from src.gui.estado import EstadoApp

log = logging.getLogger(__name__)

CABECALHO_PROJETO = 'X-Projeto'
CABECALHO_SALVO = 'X-Salvo'
CAMINHO_PROJETO = '/projeto/'
TITULO_PADRAO = 'Meu projeto'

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
        self._vazio = EstadoApp()
        self._estados = {}              # (dono, id do projeto) -> [estado, último uso]
        self._trava = threading.RLock()
        self._ultima_limpeza = None

    # --- Qual estado -----------------------------------------------------

    def _estado_do_pedido(self) -> EstadoApp:
        if not has_request_context():   # ao montar o app, antes de qualquer pedido
            return self._vazio
        id_projeto = request.headers.get(CABECALHO_PROJETO)
        if not id_projeto:
            return self._vazio
        return self.abrir(dono_atual(), id_projeto)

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

    def projeto_inicial(self, dono: str) -> str:
        """Enquanto não há a tela de projetos (6.4): o último usado, ou um novo."""
        with self._trava:
            projetos = self.repositorio.listar_projetos(dono)
            return projetos[0].id if projetos else self.repositorio.criar_projeto(dono, TITULO_PADRAO).id

    # --- Ligação com o servidor -------------------------------------------

    def instalar(self, servidor) -> None:
        servidor.before_request(self._antes)
        servidor.after_request(self._depois)

    def _antes(self):
        self._limpar_lixeira()
        if request.path == '/':
            return redirect(CAMINHO_PROJETO + self.projeto_inicial(dono_atual()))
        id_projeto = request.headers.get(CABECALHO_PROJETO)
        if request.path.startswith(CAMINHO_PROJETO):
            id_projeto = request.path[len(CAMINHO_PROJETO):].strip('/')
        if id_projeto:
            try:
                # Conferido a cada pedido, mesmo com o projeto já na memória:
                # ele pode ter sido excluído noutra janela.
                self.repositorio.projeto(dono_atual(), id_projeto)
                self.abrir(dono_atual(), id_projeto)
            except NaoEncontrado:
                if request.path.startswith(CAMINHO_PROJETO):
                    return 'Projeto não encontrado. <a href="/">Voltar</a>', 404
                self._estados.pop((dono_atual(), id_projeto), None)
                abort(404)
        elif request.path == '/_dash-update-component':
            abort(400)                 # sem projeto não há onde fazer nada
        return None

    def _depois(self, resposta):
        if request.path != '/_dash-update-component' or not request.headers.get(CABECALHO_PROJETO):
            return resposta
        if resposta.status_code in (400, 404):
            return resposta
        try:
            if self._estado_do_pedido().salvar():
                resposta.headers[CABECALHO_SALVO] = 'sim'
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
