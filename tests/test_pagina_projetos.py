"""
Testes da tela de projetos (Fase 6, 6.4): src/gui/projetos.py, no app
inteiro (as duas páginas saem do mesmo servidor).

Rodar da raiz: python3 -m unittest tests.test_pagina_projetos
"""
import json
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from src.core import projeto as pj
from src.core.projeto import DONO_LOCAL, Repositorio
from src.gui.app import criar_app
from src.gui.projetos import LIXEIRA, TODOS, ha_quanto_tempo, nome_exibido, renderizar_lateral, renderizar_lista
from src.gui.sessoes import CABECALHO_PROJETO, Sessoes


class TestTempo(unittest.TestCase):

    def test_textos(self):
        agora = datetime(2026, 12, 17, 12, tzinfo=timezone.utc)
        casos = [(timedelta(seconds=20), 'agora mesmo'), (timedelta(minutes=1), 'há 1 minuto'),
                 (timedelta(minutes=59), 'há 59 minutos'), (timedelta(hours=1), 'há 1 hora'),
                 (timedelta(hours=23), 'há 23 horas'), (timedelta(days=1), 'ontem'), (timedelta(days=5), 'há 5 dias'),
                 (timedelta(days=31), 'há 1 mês'), (timedelta(days=364), 'há 12 meses'),
                 (timedelta(days=800), 'há 2 anos'), (timedelta(seconds=-5), 'agora mesmo')]
        for passado, texto in casos:
            self.assertEqual(ha_quanto_tempo(agora - passado, agora), texto)


class TestPagina(unittest.TestCase):

    def setUp(self):
        raiz = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, raiz, ignore_errors=True)
        self.repo = Repositorio(raiz)
        self.cliente = criar_app(Sessoes(self.repo)).server.test_client()

    def layout(self, id_projeto=None):
        cabecalhos = {CABECALHO_PROJETO: id_projeto} if id_projeto else {}
        resposta = self.cliente.get('/_dash-layout', headers=cabecalhos)
        self.assertEqual(resposta.headers['Cache-Control'], 'no-store')
        return json.dumps(resposta.get_json(), ensure_ascii=False)

    def test_inicio_e_a_lista_e_o_projeto_e_o_editor(self):
        self.assertEqual(self.cliente.get('/').status_code, 200)
        projeto = self.repo.criar_projeto(DONO_LOCAL, 'Bancada')
        self.repo.criar_projeto('bia', 'De outra pessoa')
        inicio, editor = self.layout(), self.layout(projeto.id)
        self.assertIn('/projeto/' + projeto.id, inicio)
        self.assertNotIn('De outra pessoa', inicio)
        self.assertIn('upload-arquivo', editor)
        self.assertNotIn('upload-arquivo', inicio)
        self.assertIn('Bancada', editor)

    def test_projeto_excluido_responde_404_tambem_com_debug(self):
        app = criar_app(Sessoes(self.repo))
        app.enable_dev_tools(debug=True, dev_tools_hot_reload=False)
        resposta = app.server.test_client().post('/_dash-update-component', json={},
                                                 headers={CABECALHO_PROJETO: 'nao-existe'})
        self.assertEqual(resposta.status_code, 404)

    def test_icones_svg_lixeira_embaixo_e_perfil(self):
        self.repo.criar_projeto(DONO_LOCAL, 'Bancada')
        inicio = self.layout()
        for icone in ('archive-line-icon.svg', 'copied-icon.svg', 'download-icon.svg', 'pencil-icon.svg', 'trash-icon.svg', 'user-icon.svg'):
            self.assertIn('system_icon/' + icone, inicio)
        self.assertNotIn('✏️', inicio)
        self.assertIn('projetos-perfil', inicio)
        self.assertIn(nome_exibido(DONO_LOCAL), inicio)
        self.assertEqual(nome_exibido('bia'), 'bia')
        botoes = renderizar_lateral(self.repo, DONO_LOCAL, LIXEIRA)
        self.assertEqual([b.id['visao'] for b in botoes], [TODOS, LIXEIRA])   # Lixeira por último (vai para o fundo)
        self.assertIn('projetos-lateral-lixeira', botoes[1].className)
        self.assertIn('ativo', botoes[1].className)

    def test_abrir_o_inicio_nao_cria_projeto(self):
        self.assertIn('Nenhum projeto ainda', self.layout())
        self.assertEqual(self.repo.listar_projetos(DONO_LOCAL), [])

    def test_lista_vazia_busca_e_lixeira(self):
        texto = lambda *args: str(renderizar_lista(self.repo, DONO_LOCAL, *args))
        projeto = self.repo.criar_projeto(DONO_LOCAL, 'Convecção')
        self.assertIn('Convecção', texto(TODOS, 'conveccao'))
        self.assertIn("Nenhum projeto com 'xyz'", texto(TODOS, 'xyz'))
        self.assertIn('Lixeira está vazia', texto(LIXEIRA))
        ha_3_dias = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
        with mock.patch.object(pj, '_agora', return_value=ha_3_dias):
            self.repo.excluir_projeto(DONO_LOCAL, projeto.id)
        self.assertIn('12 dias', texto(LIXEIRA))
        self.assertIn("Nenhum projeto com 'xyz'", texto(LIXEIRA, 'xyz'))


if __name__ == '__main__':
    unittest.main()
