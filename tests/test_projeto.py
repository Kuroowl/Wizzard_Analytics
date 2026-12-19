"""
Testes dos projetos (Fase 6, 6.2): src/core/projeto.py.

Rodar da raiz: python3 -m unittest tests.test_projeto
"""
import os
import shutil
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from src.core import persistencia
from src.core import projeto as pj
from src.core.arquivo import Arquivo
from src.utils.config import VARIAVEL_PASTA_DADOS, pasta_dos_dados

CSV = 'tempo;pressão\r\n0;1,5\r\n1;1,6\r\n'.encode('cp1252')


def ensaio(nome='ensaio.csv', n=50):
    t = np.arange(float(n))
    return Arquivo.criar_de_leitura(nome, pd.DataFrame({'t': t, 'p': np.sin(t)}))


class Caso(unittest.TestCase):

    def setUp(self):
        self.raiz = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.raiz, ignore_errors=True)
        self.repo = pj.Repositorio(self.raiz)

    def pastas(self, projeto):
        pasta = os.path.join(self.raiz, 'projetos', projeto.id)
        return set(os.listdir(pasta)) if os.path.isdir(pasta) else set()


class TestProjetos(Caso):

    def test_criar_listar_e_reabrir_o_programa(self):
        p = self.repo.criar_projeto('ana', '  Bancada   de perda de carga ')
        p.adicionar(ensaio())
        outro = pj.Repositorio(self.raiz)            # o servidor reiniciou
        [info] = outro.listar_projetos('ana')
        self.assertEqual((info.id, info.titulo, info.n_arquivos), (p.id, 'Bancada de perda de carga', 1))
        self.assertEqual(info, p.info)

    def test_ordem_pela_ultima_modificacao(self):
        a, b = self.repo.criar_projeto('ana', 'A'), self.repo.criar_projeto('ana', 'B')
        titulos = lambda: [i.titulo for i in self.repo.listar_projetos('ana')]
        self.assertEqual(titulos(), ['B', 'A'])
        info = a.adicionar(ensaio())
        self.assertEqual(titulos(), ['A', 'B'])
        b.renomear('B2')
        self.assertEqual(titulos(), ['B2', 'A'])
        self.assertFalse(a.salvar(info.id, a.abrir(info.id)))      # nada mudou: a data também não
        self.assertEqual(titulos(), ['B2', 'A'])
        self.assertTrue(a.salvar(info.id, ensaio(n=10)))
        self.assertEqual(titulos(), ['A', 'B2'])

    def test_busca_ignora_acento_e_maiuscula(self):
        self.repo.criar_projeto('ana', 'Convecção forçada')
        self.repo.criar_projeto('ana', 'Placa de orifício')
        achados = [i.titulo for i in self.repo.listar_projetos('ana', busca=' CONVECCAO ')]
        self.assertEqual(achados, ['Convecção forçada'])

    def test_titulo_invalido(self):
        for titulo in ('', '   ', None, 'x' * 151):
            with self.subTest(titulo=titulo), self.assertRaises(pj.ErroDeProjeto):
                self.repo.criar_projeto('ana', titulo)

    def test_cada_um_so_acessa_os_seus(self):
        p = self.repo.criar_projeto('ana', 'A')
        self.assertEqual(self.repo.listar_projetos('bia'), [])
        for operacao in (self.repo.projeto, self.repo.excluir_projeto, self.repo.restaurar_projeto):
            with self.assertRaises(pj.NaoEncontrado) as de_outra:
                operacao('bia', p.id)
            with self.assertRaises(pj.NaoEncontrado) as inexistente:
                operacao('bia', 'nao-existe')
            self.assertEqual(str(de_outra.exception), str(inexistente.exception))
        self.repo.excluir_projeto('ana', p.id)
        with self.assertRaises(pj.NaoEncontrado):
            self.repo.restaurar_projeto('bia', p.id)

    def test_excluir_e_restaurar(self):
        p = self.repo.criar_projeto('ana', 'A')
        info = p.adicionar(ensaio())
        self.repo.excluir_projeto('ana', p.id)
        self.assertEqual(self.repo.listar_projetos('ana'), [])
        self.assertEqual([i.id for i in self.repo.listar_excluidos('ana')], [p.id])
        # Aberto noutra janela: nada mais funciona nele.
        for operacao in (p.arquivos, lambda: p.abrir(info.id), lambda: p.salvar(info.id, ensaio()),
                         lambda: p.adicionar(ensaio('b')), lambda: p.renomear('x')):
            with self.assertRaises(pj.NaoEncontrado):
                operacao()
        volta = self.repo.restaurar_projeto('ana', p.id)
        self.assertEqual(len(volta.abrir(info.id).df_editado), 50)

    def test_copiar_projeto(self):
        p = self.repo.criar_projeto('ana', 'Bancada')
        mae = p.adicionar(ensaio('mae.csv'), original=CSV)
        filho = p.adicionar(ensaio('analise.csv'), pai_id=mae.id, canal_vinculo='Média')
        p.adicionar_imagem('grafico.png', b'\x89PNG imagem', pai_id=mae.id)
        sumido = p.adicionar(ensaio('na lixeira.csv'))
        p.excluir_arquivo(sumido.id)
        p.salvar_sessao([mae.id, filho.id, sumido.id], filho.id)

        copia = self.repo.copiar_projeto('ana', p.id)
        self.assertNotEqual(copia.id, p.id)
        self.assertEqual(copia.info.titulo, 'Bancada (cópia)')
        self.assertEqual(self.repo.listar_projetos('ana')[0].id, copia.id)     # a cópia vai para o topo
        nomes = {i.nome: i for i in copia.arquivos()}
        self.assertEqual(set(nomes), {'mae.csv', 'analise.csv', 'grafico.png'})  # o da Lixeira não vai
        self.assertEqual(copia.lixeira(), [])
        nova_mae, novo_filho = nomes['mae.csv'], nomes['analise.csv']
        self.assertNotIn(nova_mae.id, {i.id for i in p.arquivos()})
        self.assertEqual((novo_filho.pai_id, novo_filho.canal_vinculo), (nova_mae.id, 'Média'))
        self.assertEqual(nomes['grafico.png'].pai_id, nova_mae.id)
        self.assertEqual(copia.ler_original(nova_mae.id), CSV)
        self.assertEqual(copia.ler_imagem(nomes['grafico.png'].id), b'\x89PNG imagem')
        pd.testing.assert_frame_equal(copia.abrir(novo_filho.id).df_original, p.abrir(filho.id).df_original)
        self.assertEqual(copia.ler_sessao(), ([nova_mae.id, novo_filho.id], novo_filho.id))

        # Independentes: mexer na cópia não muda o original
        copia.renomear_arquivo(nova_mae.id, 'outro.csv')
        copia.excluir_arquivo(novo_filho.id)
        self.assertEqual({i.nome for i in p.arquivos()}, {'mae.csv', 'analise.csv', 'grafico.png'})

    def test_copiar_titulo_longo_e_de_outro_dono(self):
        p = self.repo.criar_projeto('ana', 'x' * pj.TAMANHO_MAXIMO_NOME)
        titulo = self.repo.copiar_projeto('ana', p.id).info.titulo
        self.assertEqual(len(titulo), pj.TAMANHO_MAXIMO_NOME)
        self.assertTrue(titulo.endswith(' (cópia)'))
        with self.assertRaises(pj.NaoEncontrado):
            self.repo.copiar_projeto('bia', p.id)
        self.assertEqual(len(self.repo.listar_projetos('bia')), 0)

    def test_copiar_falha_no_meio_nao_deixa_resto(self):
        p = self.repo.criar_projeto('ana', 'Bancada')
        p.adicionar(ensaio())
        antes = set(os.listdir(os.path.join(self.raiz, 'projetos')))
        with mock.patch.object(pj.shutil, 'copytree', side_effect=OSError('disco cheio')):
            with self.assertRaises(OSError):
                self.repo.copiar_projeto('ana', p.id)
        self.assertEqual(set(os.listdir(os.path.join(self.raiz, 'projetos'))), antes)
        self.assertEqual(len(self.repo.listar_projetos('ana')), 1)

    def test_limpar_so_o_que_passou_do_prazo(self):
        velho, novo = self.repo.criar_projeto('ana', 'velho'), self.repo.criar_projeto('ana', 'novo')
        velho.adicionar(ensaio())
        fica, sai = novo.adicionar(ensaio('fica')), novo.adicionar(ensaio('sai'))
        with mock.patch.object(pj, '_agora', return_value='2020-01-01T00:00:00.000000+00:00'):
            self.repo.excluir_projeto('ana', velho.id)
            novo.excluir_arquivo(sai.id)
        recente = self.repo.criar_projeto('ana', 'recente')
        self.repo.excluir_projeto('ana', recente.id)
        self.assertEqual(self.repo.limpar_excluidos(dias=30), 2)
        self.assertFalse(os.path.exists(os.path.join(self.raiz, 'projetos', velho.id)))
        self.assertEqual(self.pastas(novo), {fica.id})
        self.assertEqual([i.titulo for i in self.repo.listar_excluidos('ana')], ['recente'])

    def test_banco_de_versao_mais_nova(self):
        with closing(sqlite3.connect(os.path.join(self.raiz, pj.NOME_BANCO))) as banco:
            banco.execute(f'PRAGMA user_version = {pj.VERSAO_BANCO + 1}')
        with self.assertRaisesRegex(pj.ErroDeProjeto, 'versão mais nova'):
            pj.Repositorio(self.raiz)


class TestArquivos(Caso):

    def setUp(self):
        super().setUp()
        self.p = self.repo.criar_projeto('ana', 'A')

    def test_original_guardado_byte_a_byte(self):
        info = self.p.adicionar(ensaio(), original=CSV)
        arq = self.p.abrir(info.id)
        arq.cortar_dados('t', 10, 20)
        self.p.salvar(info.id, arq)
        self.p.renomear_arquivo(info.id, 'teste 1')
        self.assertEqual(self.p.ler_original(info.id), CSV)
        self.assertEqual(self.p.arquivo_info(info.id).nome_original, 'ensaio.csv')
        volta = self.p.abrir(info.id)
        self.assertEqual((volta.nome, len(volta.df_editado), len(volta.df_original)), ('teste 1', 11, 50))

    def test_arquivo_sem_original(self):
        info = self.p.adicionar(ensaio('fundido'))
        self.assertIsNone(info.nome_original)
        self.assertIsNone(self.p.ler_original(info.id))

    def test_lista_por_tipo_em_ordem_alfabetica(self):
        for nome in ('b.csv', 'Água.csv', 'C.csv'):
            self.p.adicionar(ensaio(nome))
        self.p.adicionar(ensaio('Fig 1'), tipo=pj.TIPO_GRAFICO)
        nomes = lambda tipo=None: [i.nome for i in self.p.arquivos(tipo)]
        self.assertEqual(nomes(pj.TIPO_DADOS), ['Água.csv', 'b.csv', 'C.csv'])
        self.assertEqual(nomes(pj.TIPO_GRAFICO), ['Fig 1'])
        self.assertEqual(len(nomes()), 4)

    def test_nome_unico_no_projeto(self):
        a, b = self.p.adicionar(ensaio('a.csv')), self.p.adicionar(ensaio('b.csv'))
        with self.assertRaisesRegex(pj.NomeEmUso, "'a.csv'"):
            self.p.adicionar(ensaio('a.csv'))
        with self.assertRaises(pj.NomeEmUso):
            self.p.renomear_arquivo(b.id, 'a.csv')
        self.p.renomear_arquivo(a.id, 'a.csv')                     # o próprio nome: nada a fazer
        self.assertEqual(self.p.nome_livre('a.csv'), 'a (2).csv')
        self.assertEqual(self.pastas(self.p), {a.id, b.id})
        self.repo.criar_projeto('ana', 'B').adicionar(ensaio('a.csv'))   # noutro projeto, pode

    def test_excluir_libera_o_nome_e_restaurar_numera(self):
        velho = self.p.adicionar(ensaio('a.csv', n=10))
        self.p.excluir_arquivo(velho.id)
        with self.assertRaises(pj.NaoEncontrado):
            self.p.abrir(velho.id)
        self.p.adicionar(ensaio('a.csv', n=20))
        self.assertEqual(self.p.restaurar_arquivo(velho.id).nome, 'a (2).csv')
        self.assertEqual(len(self.p.abrir(velho.id).df_editado), 10)

    def test_nome_nunca_vira_caminho(self):
        for nome in ('../../fora.csv', '/etc/x', 'a/b\\c.csv', "'; DROP TABLE arquivos; --"):
            info = self.p.adicionar(ensaio(nome), original=CSV)
            self.assertEqual(self.p.abrir(info.id).nome, nome)
        self.assertEqual(len(self.pastas(self.p)), 4)
        self.assertEqual(set(os.listdir(self.raiz)), {'projetos', pj.NOME_BANCO})
        with self.assertRaises(pj.NaoEncontrado):
            self.p.abrir('../' + self.p.id)

    def test_arquivo_de_outro_projeto(self):
        info = self.p.adicionar(ensaio())
        outro = self.repo.criar_projeto('bia', 'B')
        for operacao in (outro.abrir, outro.ler_original, outro.excluir_arquivo):
            with self.assertRaises(pj.NaoEncontrado):
                operacao(info.id)

    def test_falha_ao_gravar_nao_deixa_resto(self):
        with mock.patch.object(persistencia, 'salvar_arquivo', side_effect=OSError('disco cheio')), \
                self.assertRaises(OSError):
            self.p.adicionar(ensaio(), original=CSV)
        self.assertEqual(self.p.arquivos(), [])
        self.assertEqual(self.pastas(self.p), set())

    def em_paralelo(self, funcoes):
        erros = []

        def rodar(f):
            try:
                f()
            except Exception as erro:      # noqa: BLE001 — conferido pelo teste
                erros.append(erro)
        threads = [threading.Thread(target=rodar, args=(f,)) for f in funcoes]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        return erros

    def test_mesmo_nome_ao_mesmo_tempo_so_um_entra(self):
        erros = self.em_paralelo([lambda: self.p.adicionar(ensaio('a.csv'))] * 6)
        self.assertEqual([type(e) for e in erros], [pj.NomeEmUso] * 5)
        self.assertEqual(len(self.pastas(self.p)), 1)

    def test_salvar_e_abrir_ao_mesmo_tempo(self):
        info = self.p.adicionar(ensaio(n=500))

        def salvar(n):
            def f():
                for i in range(8):
                    self.p.salvar(info.id, ensaio(n=n + i))
            return f

        def abrir():
            for _ in range(8):
                self.p.abrir(info.id)
        self.assertEqual(self.em_paralelo([salvar(100), salvar(200), abrir, abrir]), [])
        self.assertIn(len(self.p.abrir(info.id).df_editado), (107, 207))


    def test_lixeira_com_prazo(self):
        a, b = self.p.adicionar(ensaio('a.csv')), self.p.adicionar(ensaio('b.csv'))
        ha_13_dias = (datetime.now(timezone.utc) - timedelta(days=13, hours=1)).isoformat()
        with mock.patch.object(pj, '_agora', return_value=ha_13_dias):
            self.p.excluir_arquivo(a.id)
        self.p.excluir_arquivo(b.id)
        itens = self.p.lixeira()
        self.assertEqual([(i.arquivo.nome, i.dias_restantes) for i in itens], [('b.csv', 15), ('a.csv', 2)])
        self.assertEqual(self.repo.limpar_excluidos(), 0)
        self.p.restaurar_arquivo(a.id)
        self.assertEqual([i.arquivo.nome for i in self.p.lixeira()], ['b.csv'])

    def test_sessao(self):
        self.assertEqual(self.p.ler_sessao(), ([], None))
        self.p.salvar_sessao(['x', 'y'], 'y')
        self.assertEqual(self.p.ler_sessao(), (['x', 'y'], 'y'))
        with open(os.path.join(self.raiz, 'projetos', self.p.id, pj.NOME_SESSAO), 'w') as f:
            f.write('{')
        self.assertEqual(self.p.ler_sessao(), ([], None))


class TestConfig(unittest.TestCase):

    def test_pasta_dos_dados(self):
        with mock.patch.dict(os.environ, {VARIAVEL_PASTA_DADOS: '/srv/wizzard'}):
            self.assertEqual(pasta_dos_dados(), Path('/srv/wizzard').resolve())
        with mock.patch.dict(os.environ, {VARIAVEL_PASTA_DADOS: ' '}):
            self.assertEqual(pasta_dos_dados().name, 'wizzard_dados')


if __name__ == '__main__':
    unittest.main()
