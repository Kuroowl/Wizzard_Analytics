"""
Testes do estado por projeto (Fase 6, 6.3): src/gui/estado.py e
src/gui/sessoes.py.

Rodar da raiz: python3 -m unittest tests.test_sessoes
"""
import logging
import os
import shutil
import tempfile
import threading
import unittest
from unittest import mock

import numpy as np
import pandas as pd
from flask import Flask

from src.core.projeto import DONO_LOCAL, NaoEncontrado, Repositorio
from src.gui import sessoes as ss
from src.gui.estado import EstadoApp

ACAO = '/_dash-update-component'


def tabela(n=50):
    t = np.arange(float(n))
    return pd.DataFrame({'t': t, 'p': np.sin(t)})


class Caso(unittest.TestCase):

    def setUp(self):
        self.raiz = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.raiz, ignore_errors=True)
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        self.repo = Repositorio(self.raiz)
        self.projeto = self.repo.criar_projeto(DONO_LOCAL, 'A')

    def estado(self):
        """O estado como depois de reiniciar o servidor."""
        estado = EstadoApp(Repositorio(self.raiz).projeto(DONO_LOCAL, self.projeto.id))
        estado.restaurar_sessao()
        return estado


class TestEstado(Caso):

    def com_dois(self):
        e = self.estado()
        e.adicionar_arquivo('a.csv', tabela(), original=b'a')
        e.adicionar_arquivo('b.csv', tabela())
        e.aba_ativa = 'a.csv'
        return e

    def test_reinicio_volta_ao_mesmo_ponto(self):
        e = self.com_dois()
        arq = e.arquivos['a.csv']
        arq.mover_para_eixo_x('t')
        arq.mover_para_eixo_y('p')
        arq.cortar_dados('t', 10, 20)
        arq.figura = object()
        e.salvar()
        volta = self.estado()
        self.assertEqual((list(volta.arquivos), volta.aba_ativa), (['a.csv', 'b.csv'], 'a.csv'))
        self.assertEqual(len(volta.arquivos['a.csv'].df_editado), 11)
        self.assertEqual(len(volta.arquivos['a.csv'].figura.data), 1)
        self.assertFalse(volta.arquivos['b.csv'].grafico_gerado)
        self.assertFalse(volta.salvar())                      # reabrir não é uma mudança

    def test_fechar_a_aba_salva_e_mantem_no_projeto(self):
        e = self.com_dois()
        e.arquivos['a.csv'].renomear_canal('p', 'Pressão')
        id_a = e.id_da_aba('a.csv')
        e.remover_arquivo('a.csv')
        self.assertEqual([i.nome for i in self.projeto.arquivos()], ['a.csv', 'b.csv'])
        self.assertIsNone(e.aba_do_id(id_a))
        self.assertEqual(e.abrir_do_projeto(id_a), 'a.csv')
        self.assertEqual(e.arquivos['a.csv'].rotulo('p'), 'Pressão')
        self.assertIs(e.arquivos[e.abrir_do_projeto(id_a)], e.arquivos['a.csv'])     # já aberta: a mesma

    def test_excluir_fecha_e_vai_para_a_lixeira(self):
        e = self.com_dois()
        self.assertEqual(e.excluir_do_projeto(e.id_da_aba('a.csv')), 'a.csv')
        self.assertEqual(list(e.arquivos), ['b.csv'])
        self.assertEqual([i.arquivo.nome for i in self.projeto.lixeira()], ['a.csv'])
        e.salvar()
        self.assertEqual(list(self.estado().arquivos), ['b.csv'])

    def test_renomear_mantem_a_ordem_das_abas(self):
        e = self.com_dois()
        e.renomear_no_projeto(e.id_da_aba('a.csv'), 'z')
        self.assertEqual((list(e.arquivos), e.aba_ativa, e.arquivos['z'].nome), (['z', 'b.csv'], 'z', 'z'))
        e.salvar()
        self.assertEqual(list(self.estado().arquivos), ['z', 'b.csv'])

    def test_nome_de_arquivo_fechado_tambem_conta(self):
        e = self.com_dois()
        e.remover_arquivo('a.csv')
        self.assertTrue(e.nome_em_uso('a.csv'))
        self.assertEqual(e.nome_livre('a.csv'), 'a (2).csv')

    def test_um_arquivo_danificado_nao_impede_os_outros(self):
        e = self.com_dois()
        e.salvar()
        caminho = os.path.join(self.raiz, 'projetos', self.projeto.id, e.id_da_aba('a.csv'), 'arquivo.json')
        with open(caminho, 'w') as f:
            f.write('{')
        volta = self.estado()
        self.assertEqual((list(volta.arquivos), volta.aba_ativa), (['b.csv'], 'b.csv'))

    def test_salvar_enquanto_o_arquivo_muda(self):
        e = self.com_dois()
        erros, fim = [], threading.Event()

        def salvar():
            while not fim.is_set():
                try:
                    e.salvar()
                except Exception as erro:       # noqa: BLE001 — conferido abaixo
                    erros.append(erro)
        t = threading.Thread(target=salvar)
        t.start()
        for i in range(60):
            e.arquivos['a.csv'].adicionar_canal_calculado(f'c{i}', np.arange(50.0) + i, 'x')
        fim.set()
        t.join()
        e.salvar()
        self.assertEqual(erros, [])
        volta = self.estado().arquivos['a.csv']
        self.assertEqual(len(volta.canais), 62)
        self.assertEqual(volta.df_editado['c59'].iloc[0], 59)


class TestServidor(Caso):

    def setUp(self):
        super().setUp()
        self.sessoes = ss.Sessoes(self.repo)
        servidor = Flask(__name__)
        self.acao = lambda: None

        @servidor.route(ACAO, methods=['POST'])
        def agir():
            self.acao()
            return 'ok'

        @servidor.route('/projeto/<_id>')
        def pagina(_id):
            return 'pagina'
        self.sessoes.instalar(servidor)
        self.cliente = servidor.test_client()

    def pedir(self, id_projeto=None):
        cabecalhos = {ss.CABECALHO_PROJETO: id_projeto} if id_projeto else {}
        return self.cliente.post(ACAO, headers=cabecalhos)

    def test_cada_projeto_com_o_seu_estado_e_salvo_depois_da_acao(self):
        outro = self.repo.criar_projeto(DONO_LOCAL, 'B')
        self.acao = lambda: self.sessoes.estado.adicionar_arquivo('a.csv', tabela())
        self.assertEqual(self.pedir(self.projeto.id).status_code, 200)
        self.assertEqual((self.projeto.info.n_arquivos, outro.info.n_arquivos), (1, 0))
        self.acao = lambda: self.sessoes.estado.arquivos['a.csv'].cortar_dados('t', 0, 9)
        self.assertEqual(self.pedir(self.projeto.id).headers[ss.CABECALHO_SALVO], 'sim')
        self.assertEqual(len(self.estado().arquivos['a.csv'].df_editado), 10)
        self.acao = lambda: None
        self.assertNotIn(ss.CABECALHO_SALVO, self.pedir(self.projeto.id).headers)

    def test_projeto_de_outra_pessoa(self):
        alheio = self.repo.criar_projeto('bia', 'dela')
        self.acao = lambda: self.fail('não podia executar')
        for id_projeto in (alheio.id, 'nao-existe'):
            self.assertEqual(self.pedir(id_projeto).status_code, 404)
            self.assertEqual(self.cliente.get(f'/projeto/{id_projeto}').status_code, 404)
        self.assertEqual(self.pedir().status_code, 400)
        self.assertEqual(self.cliente.get(f'/projeto/{self.projeto.id}').status_code, 200)

    def test_inicio_leva_ao_projeto_ou_cria_o_primeiro(self):
        self.assertEqual(self.cliente.get('/').location, f'/projeto/{self.projeto.id}')
        self.repo.excluir_projeto(DONO_LOCAL, self.projeto.id)
        novo = self.cliente.get('/').location
        self.assertEqual([i.titulo for i in self.repo.listar_projetos(DONO_LOCAL)], [ss.TITULO_PADRAO])
        self.assertEqual(self.cliente.get('/').location, novo)

    def test_disco_cheio_avisa_e_o_proximo_pedido_salva(self):
        self.acao = lambda: self.sessoes.estado.adicionar_arquivo('a.csv', tabela())
        self.pedir(self.projeto.id)
        self.acao = lambda: self.sessoes.estado.arquivos['a.csv'].cortar_dados('t', 0, 9)
        with mock.patch('src.core.persistencia.gravar_com_seguranca', side_effect=OSError('disco cheio')):
            resposta = self.pedir(self.projeto.id)
        self.assertEqual((resposta.status_code, resposta.headers[ss.CABECALHO_SALVO]), (200, 'erro'))
        self.acao = lambda: None
        self.assertEqual(self.pedir(self.projeto.id).headers[ss.CABECALHO_SALVO], 'sim')
        self.assertEqual(len(self.estado().arquivos['a.csv'].df_editado), 10)

    def test_projeto_parado_sai_da_memoria_e_volta(self):
        estado = self.sessoes.abrir(DONO_LOCAL, self.projeto.id)
        estado.adicionar_arquivo('a.csv', tabela())
        outro = self.repo.criar_projeto(DONO_LOCAL, 'B')
        with mock.patch.object(ss, 'SEGUNDOS_NA_MEMORIA', -1):
            self.sessoes.abrir(DONO_LOCAL, outro.id)
        self.assertEqual(len(self.sessoes._estados), 1)
        volta = self.sessoes.abrir(DONO_LOCAL, self.projeto.id)
        self.assertIsNot(volta, estado)
        self.assertEqual(list(volta.arquivos), ['a.csv'])

    def test_projeto_excluido_com_a_pagina_aberta(self):
        self.pedir(self.projeto.id)
        self.repo.excluir_projeto(DONO_LOCAL, self.projeto.id)
        self.assertEqual(self.cliente.get(f'/projeto/{self.projeto.id}').status_code, 404)
        self.assertEqual(self.pedir(self.projeto.id).status_code, 404)
        with self.assertRaises(NaoEncontrado):
            self.sessoes.abrir(DONO_LOCAL, self.projeto.id)


if __name__ == '__main__':
    unittest.main()
