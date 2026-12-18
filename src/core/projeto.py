"""
Projetos (Fase 6): cada usuário tem os seus, e cada projeto guarda os
arquivos dele — dados (TXT/CSV enviados, fundidos) e gráficos salvos.

Em disco (a pasta raiz vem de src/utils/config.py):

    <raiz>/
        wizzard.db                          lista de projetos e de arquivos (SQLite)
        projetos/<id>/<id do arquivo>/
            original                        o TXT/CSV como foi enviado, byte a byte
            arquivo.json, tabelas/          o trabalho (src/core/persistencia.py)
        projetos/<id>/sessao.json           as abas que estavam abertas

Os nomes dados pelo usuário ficam só no banco; as pastas usam ids gerados
aqui. Assim um nome nunca vira caminho, e renomear não move nada em disco.

Acesso: as operações sobre arquivos são métodos de Projeto, e um Projeto só
se obtém por Repositorio.projeto(dono, id), que confere o dono. Projeto de
outra pessoa e projeto que não existe dão o mesmo erro, de propósito.

Excluir manda para a Lixeira: some das listas e pode ser restaurado por
DIAS_NA_LIXEIRA dias; depois sai do disco (limpar_excluidos).
"""

import json
import math
import os
import shutil
import sqlite3
import threading
import unicodedata
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from src.core import persistencia
from src.core.arquivo import Arquivo

TIPO_DADOS = 'dados'
TIPO_GRAFICO = 'grafico'
TIPOS = (TIPO_DADOS, TIPO_GRAFICO)

# Até existir login (6.7), todo projeto é deste dono.
DONO_LOCAL = 'local'

DIAS_NA_LIXEIRA = 15
TAMANHO_MAXIMO_NOME = 150
NOME_BANCO = 'wizzard.db'
NOME_ORIGINAL = 'original'
NOME_SESSAO = 'sessao.json'

VERSAO_BANCO = 1
_TABELAS = """
CREATE TABLE projetos (
    id            TEXT PRIMARY KEY,
    dono          TEXT NOT NULL,
    titulo        TEXT NOT NULL,
    criado_em     TEXT NOT NULL,
    modificado_em TEXT NOT NULL,
    excluido_em   TEXT
);
CREATE INDEX projetos_do_dono ON projetos (dono);
CREATE TABLE arquivos (
    id            TEXT PRIMARY KEY,
    projeto_id    TEXT NOT NULL REFERENCES projetos (id) ON DELETE CASCADE,
    nome          TEXT NOT NULL,
    tipo          TEXT NOT NULL,
    nome_original TEXT,
    criado_em     TEXT NOT NULL,
    modificado_em TEXT NOT NULL,
    excluido_em   TEXT
);
CREATE UNIQUE INDEX nome_unico_no_projeto ON arquivos (projeto_id, nome) WHERE excluido_em IS NULL;
"""


class ErroDeProjeto(ValueError):
    """Operação recusada. A mensagem é para o usuário."""


class NaoEncontrado(ErroDeProjeto):
    """Não existe, foi excluído, ou é de outra pessoa."""


class NomeEmUso(ErroDeProjeto):
    """Já há um arquivo com esse nome no projeto."""


@dataclass(frozen=True)
class InfoProjeto:
    """Uma linha da tela de projetos. 'excluido_em': só na Lixeira."""
    id: str
    titulo: str
    criado_em: datetime
    modificado_em: datetime
    n_arquivos: int
    excluido_em: datetime | None = None

    @property
    def dias_restantes(self) -> int:
        return _dias_restantes(self.excluido_em)


@dataclass(frozen=True)
class InfoArquivo:
    """
    Um item da árvore de arquivos. 'nome_original' é o nome do TXT/CSV
    enviado; None = não veio de um (fundido, gráfico).
    """
    id: str
    nome: str
    tipo: str
    nome_original: str | None
    criado_em: datetime
    modificado_em: datetime


@dataclass(frozen=True)
class ItemLixeira:
    arquivo: InfoArquivo
    excluido_em: datetime

    @property
    def dias_restantes(self) -> int:
        return _dias_restantes(self.excluido_em)


def _dias_restantes(excluido_em: datetime) -> int:
    """Dias até ser apagado de vez, arredondado para cima (1 = último dia)."""
    prazo = excluido_em + timedelta(days=DIAS_NA_LIXEIRA)
    return max(0, math.ceil((prazo - datetime.now(timezone.utc)) / timedelta(days=1)))


def _agora() -> str:
    """Em UTC e com tamanho fixo: a ordem do texto é a ordem do tempo."""
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')


def _nome_valido(nome, o_que: str) -> str:
    nome = ' '.join(str(nome or '').split())
    if not nome:
        raise ErroDeProjeto(f'{o_que} não pode ficar vazio.')
    if len(nome) > TAMANHO_MAXIMO_NOME:
        raise ErroDeProjeto(f'{o_que} pode ter no máximo {TAMANHO_MAXIMO_NOME} caracteres.')
    return nome


def _para_busca(texto: str) -> str:
    """Sem acento nem maiúscula: 'pressao' acha 'Pressão'."""
    decomposto = unicodedata.normalize('NFKD', texto or '')
    return ''.join(c for c in decomposto if not unicodedata.combining(c)).casefold().strip()


class Repositorio:
    """Todos os projetos guardados numa pasta raiz."""

    def __init__(self, raiz):
        self.raiz = os.path.abspath(os.fspath(raiz))
        os.makedirs(self.raiz, exist_ok=True)
        # Uma trava por arquivo: salvar apaga as tabelas sem uso, e não pode
        # acontecer junto com outra gravação ou leitura do mesmo arquivo.
        # Vale dentro de um processo (o servidor roda com um só).
        self._travas = {}
        self._preparar_banco()

    # --- Banco ----------------------------------------------------------

    @contextmanager
    def _banco(self):
        """Uma conexão por operação; grava tudo no fim, ou nada se der erro."""
        conexao = sqlite3.connect(os.path.join(self.raiz, NOME_BANCO), timeout=30)
        try:
            conexao.row_factory = sqlite3.Row
            conexao.execute('PRAGMA foreign_keys = ON')
            with conexao:
                yield conexao
        finally:
            conexao.close()

    def _preparar_banco(self) -> None:
        with self._banco() as banco:
            banco.execute('BEGIN IMMEDIATE')       # dois inícios ao mesmo tempo: um espera o outro
            versao = banco.execute('PRAGMA user_version').fetchone()[0]
            if versao > VERSAO_BANCO:
                raise ErroDeProjeto('Os projetos foram gravados por uma versão mais nova do Wizard Analytics. '
                                    'Atualize o programa para abri-los.')
            if versao == 0:
                for comando in _TABELAS.split(';'):
                    if comando.strip():
                        banco.execute(comando)
                banco.execute(f'PRAGMA user_version = {VERSAO_BANCO}')

    def _trava(self, id_arquivo: str) -> threading.RLock:
        return self._travas.setdefault(id_arquivo, threading.RLock())

    def _pasta_projeto(self, id_projeto: str) -> str:
        return os.path.join(self.raiz, 'projetos', id_projeto)

    # --- Projetos -------------------------------------------------------

    def criar_projeto(self, dono: str, titulo: str) -> 'Projeto':
        """Projeto novo e vazio. Dois projetos podem ter o mesmo título."""
        titulo = _nome_valido(titulo, 'O título do projeto')
        if not dono:
            raise ValueError('projeto sem dono')
        id_projeto, agora = uuid.uuid4().hex, _agora()
        with self._banco() as banco:
            banco.execute('INSERT INTO projetos (id, dono, titulo, criado_em, modificado_em) VALUES (?, ?, ?, ?, ?)',
                          (id_projeto, dono, titulo, agora, agora))
        return Projeto(self, id_projeto)

    def projeto(self, dono: str, id_projeto: str) -> 'Projeto':
        """O projeto, se for de 'dono'. NaoEncontrado nos outros casos."""
        with self._banco() as banco:
            linha = banco.execute('SELECT id FROM projetos WHERE id = ? AND dono = ? AND excluido_em IS NULL',
                                  (id_projeto, dono)).fetchone()
        if linha is None:
            raise NaoEncontrado('Projeto não encontrado.')
        return Projeto(self, linha['id'])

    def listar_projetos(self, dono: str, busca: str = '') -> list:
        """[InfoProjeto] do dono, o modificado por último primeiro."""
        return self._listar(dono, 'p.excluido_em IS NULL', 'p.modificado_em', busca)

    def listar_excluidos(self, dono: str, busca: str = '') -> list:
        """[InfoProjeto] que ainda podem ser restaurados, o último excluído primeiro."""
        return self._listar(dono, 'p.excluido_em IS NOT NULL', 'p.excluido_em', busca)

    def _listar(self, dono, condicao, ordem, busca='') -> list:
        with self._banco() as banco:
            linhas = banco.execute(
                'SELECT p.*, (SELECT COUNT(*) FROM arquivos a WHERE a.projeto_id = p.id AND a.excluido_em IS NULL) '
                f'AS n_arquivos FROM projetos p WHERE p.dono = ? AND {condicao} ORDER BY {ordem} DESC',
                (dono,)).fetchall()
        procurado = _para_busca(busca)
        return [_info_projeto(li) for li in linhas if procurado in _para_busca(li['titulo'])]

    def excluir_projeto(self, dono: str, id_projeto: str) -> None:
        self.projeto(dono, id_projeto)
        with self._banco() as banco:
            banco.execute('UPDATE projetos SET excluido_em = ? WHERE id = ?', (_agora(), id_projeto))

    def restaurar_projeto(self, dono: str, id_projeto: str) -> 'Projeto':
        with self._banco() as banco:
            mudou = banco.execute(
                'UPDATE projetos SET excluido_em = NULL WHERE id = ? AND dono = ? AND excluido_em IS NOT NULL',
                (id_projeto, dono)).rowcount
        if not mudou:
            raise NaoEncontrado('Projeto não encontrado.')
        return Projeto(self, id_projeto)

    # --- Limpeza --------------------------------------------------------

    def limpar_excluidos(self, dias: int = DIAS_NA_LIXEIRA) -> int:
        """
        Apaga de vez, do banco e do disco, os projetos e arquivos excluídos
        há mais de 'dias' dias. Não tem volta. Devolve quantos itens saíram.
        """
        limite = (datetime.now(timezone.utc) - timedelta(days=dias)).isoformat(timespec='microseconds')
        with self._banco() as banco:
            banco.execute('BEGIN IMMEDIATE')
            projetos = [li['id'] for li in banco.execute('SELECT id FROM projetos WHERE excluido_em < ?', (limite,))]
            banco.execute('DELETE FROM projetos WHERE excluido_em < ?', (limite,))
            arquivos = [(li['projeto_id'], li['id'])
                        for li in banco.execute('SELECT id, projeto_id FROM arquivos WHERE excluido_em < ?', (limite,))]
            banco.execute('DELETE FROM arquivos WHERE excluido_em < ?', (limite,))
        # Primeiro o banco: se a limpeza parar aqui, sobra uma pasta sem dono,
        # nunca um item na lista sem os dados.
        for id_projeto in projetos:
            shutil.rmtree(self._pasta_projeto(id_projeto), ignore_errors=True)
        for id_projeto, id_arquivo in arquivos:
            shutil.rmtree(os.path.join(self._pasta_projeto(id_projeto), id_arquivo), ignore_errors=True)
        return len(projetos) + len(arquivos)


class Projeto:
    """
    Um projeto aberto. Obtenha por Repositorio.projeto/criar_projeto (é lá
    que o dono é conferido).
    """

    def __init__(self, repositorio: Repositorio, id_projeto: str):
        self._repo = repositorio
        self.id = id_projeto

    # --- O projeto ------------------------------------------------------

    @property
    def info(self) -> InfoProjeto:
        with self._repo._banco() as banco:
            linha = self._conferir(banco)
            n = banco.execute('SELECT COUNT(*) FROM arquivos WHERE projeto_id = ? AND excluido_em IS NULL',
                              (self.id,)).fetchone()[0]
        return _info_projeto({**dict(linha), 'n_arquivos': n})

    def renomear(self, titulo: str) -> None:
        titulo = _nome_valido(titulo, 'O título do projeto')
        with self._repo._banco() as banco:
            self._conferir(banco)
            banco.execute('UPDATE projetos SET titulo = ? WHERE id = ?', (titulo, self.id))
            self._tocar(banco)

    def _conferir(self, banco):
        """O projeto pode ter sido excluído (noutra janela) depois de aberto."""
        linha = banco.execute('SELECT * FROM projetos WHERE id = ? AND excluido_em IS NULL', (self.id,)).fetchone()
        if linha is None:
            raise NaoEncontrado('Este projeto não existe mais.')
        return linha

    def _tocar(self, banco, id_arquivo: str | None = None) -> None:
        agora = _agora()
        banco.execute('UPDATE projetos SET modificado_em = ? WHERE id = ?', (agora, self.id))
        if id_arquivo:
            banco.execute('UPDATE arquivos SET modificado_em = ? WHERE id = ?', (agora, id_arquivo))

    # --- Arquivos -------------------------------------------------------

    def arquivos(self, tipo: str | None = None) -> list:
        """[InfoArquivo] em ordem alfabética (sem diferenciar maiúscula e acento)."""
        with self._repo._banco() as banco:
            self._conferir(banco)
            linhas = banco.execute('SELECT * FROM arquivos WHERE projeto_id = ? AND excluido_em IS NULL',
                                   (self.id,)).fetchall()
        infos = [_info_arquivo(li) for li in linhas if tipo in (None, li['tipo'])]
        return sorted(infos, key=lambda i: (_para_busca(i.nome), i.nome))

    def arquivo_info(self, id_arquivo: str) -> InfoArquivo:
        with self._repo._banco() as banco:
            return _info_arquivo(self._linha(banco, id_arquivo))

    def adicionar(self, arquivo: Arquivo, tipo: str = TIPO_DADOS, original: bytes | None = None) -> InfoArquivo:
        """
        Guarda um arquivo novo no projeto, com o nome que ele tem
        (NomeEmUso se já houver um). 'original': o conteúdo do TXT/CSV
        enviado, guardado sem mudar nada.
        """
        if tipo not in TIPOS:
            raise ValueError(f'tipo desconhecido: {tipo!r}')
        nome = _nome_valido(arquivo.nome, 'O nome do arquivo')
        with self._repo._banco() as banco:
            self._conferir(banco)
            if self._nome_usado(banco, nome):
                raise _nome_em_uso(nome)
        id_arquivo = uuid.uuid4().hex
        pasta = self._pasta(id_arquivo)
        # Primeiro os dados, depois a linha no banco: o que está na lista
        # sempre pode ser aberto.
        try:
            if original is not None:
                persistencia.gravar_com_seguranca(os.path.join(pasta, NOME_ORIGINAL), original)
            persistencia.salvar_arquivo(arquivo, pasta)
            agora = _agora()
            with self._repo._banco() as banco:
                banco.execute('BEGIN IMMEDIATE')
                self._conferir(banco)
                banco.execute(
                    'INSERT INTO arquivos (id, projeto_id, nome, tipo, nome_original, criado_em, modificado_em) '
                    'VALUES (?, ?, ?, ?, ?, ?, ?)',
                    (id_arquivo, self.id, nome, tipo, nome if original is not None else None, agora, agora))
                self._tocar(banco)
        except BaseException as erro:
            shutil.rmtree(pasta, ignore_errors=True)
            if isinstance(erro, sqlite3.IntegrityError):      # outro com esse nome entrou no meio tempo
                raise _nome_em_uso(nome) from None
            raise
        return self.arquivo_info(id_arquivo)

    def abrir(self, id_arquivo: str) -> Arquivo:
        """O arquivo como estava ao ser salvo, com o nome atual."""
        info = self.arquivo_info(id_arquivo)
        with self._repo._trava(id_arquivo):
            arquivo = persistencia.abrir_arquivo(self._pasta(id_arquivo))
        arquivo.nome = info.nome
        return arquivo

    def salvar(self, id_arquivo: str, arquivo: Arquivo, memoria: persistencia.Memoria | None = None) -> bool:
        """
        Atualiza o trabalho feito no arquivo. O original não muda. Sem nada
        novo, não grava nem mexe na data de modificação: devolve False.
        """
        with self._repo._trava(id_arquivo):
            self.arquivo_info(id_arquivo)          # NaoEncontrado se foi excluído
            mudou = persistencia.salvar_arquivo(arquivo, self._pasta(id_arquivo), memoria)
        if mudou:
            with self._repo._banco() as banco:
                self._tocar(banco, id_arquivo)
        return mudou

    def ler_original(self, id_arquivo: str) -> bytes | None:
        """O TXT/CSV enviado, byte a byte. None se o arquivo não veio de um."""
        if self.arquivo_info(id_arquivo).nome_original is None:
            return None
        try:
            with open(os.path.join(self._pasta(id_arquivo), NOME_ORIGINAL), 'rb') as f:
                return f.read()
        except FileNotFoundError as erro:
            raise ErroDeProjeto('O arquivo original não está na pasta do projeto.') from erro

    def renomear_arquivo(self, id_arquivo: str, nome: str) -> None:
        """Muda o nome no projeto; o nome do original enviado continua guardado."""
        nome = _nome_valido(nome, 'O nome do arquivo')
        with self._repo._banco() as banco:
            banco.execute('BEGIN IMMEDIATE')
            if self._linha(banco, id_arquivo)['nome'] == nome:
                return
            if self._nome_usado(banco, nome):
                raise _nome_em_uso(nome)
            banco.execute('UPDATE arquivos SET nome = ? WHERE id = ?', (nome, id_arquivo))
            self._tocar(banco, id_arquivo)

    def excluir_arquivo(self, id_arquivo: str) -> None:
        with self._repo._banco() as banco:
            self._linha(banco, id_arquivo)
            banco.execute('UPDATE arquivos SET excluido_em = ? WHERE id = ?', (_agora(), id_arquivo))
            self._tocar(banco)

    def lixeira(self) -> list:
        """[ItemLixeira], o último excluído primeiro."""
        with self._repo._banco() as banco:
            self._conferir(banco)
            linhas = banco.execute('SELECT * FROM arquivos WHERE projeto_id = ? AND excluido_em IS NOT NULL '
                                   'ORDER BY excluido_em DESC', (self.id,)).fetchall()
        return [ItemLixeira(_info_arquivo(li), datetime.fromisoformat(li['excluido_em'])) for li in linhas]

    def restaurar_arquivo(self, id_arquivo: str) -> InfoArquivo:
        """Volta para a lista; se o nome foi ocupado, ganha um número: 'a (2).csv'."""
        with self._repo._banco() as banco:
            banco.execute('BEGIN IMMEDIATE')
            linha = self._linha(banco, id_arquivo, excluido=True)
            nome = self._nome_livre(banco, linha['nome'])
            banco.execute('UPDATE arquivos SET excluido_em = NULL, nome = ? WHERE id = ?', (nome, id_arquivo))
            self._tocar(banco)
        return self.arquivo_info(id_arquivo)

    def nome_livre(self, nome: str) -> str:
        """'a.csv' -> 'a (2).csv', 'a (3).csv'... se já houver um."""
        with self._repo._banco() as banco:
            return self._nome_livre(banco, nome)

    # --- Sessão (abas abertas) -------------------------------------------

    def salvar_sessao(self, abertos: list, ativo: str | None) -> None:
        """Ids dos arquivos abertos, na ordem das abas, e o da aba ativa."""
        caminho = os.path.join(self._repo._pasta_projeto(self.id), NOME_SESSAO)
        texto = json.dumps({'abertos': abertos, 'ativo': ativo})
        persistencia.gravar_com_seguranca(caminho, texto.encode('utf-8'))

    def ler_sessao(self) -> tuple:
        """(ids abertos, id da aba ativa). Perder isto só fecha as abas."""
        try:
            with open(os.path.join(self._repo._pasta_projeto(self.id), NOME_SESSAO), encoding='utf-8') as f:
                dados = json.load(f)
            return [str(i) for i in dados['abertos']], dados['ativo']
        except (OSError, ValueError, KeyError, TypeError):
            return [], None

    # --- Internos -------------------------------------------------------

    def _pasta(self, id_arquivo: str) -> str:
        return os.path.join(self._repo._pasta_projeto(self.id), id_arquivo)

    def _linha(self, banco, id_arquivo: str, excluido: bool = False):
        self._conferir(banco)
        linha = banco.execute(
            f"SELECT * FROM arquivos WHERE id = ? AND projeto_id = ? AND excluido_em IS {'NOT ' if excluido else ''}NULL",
            (id_arquivo, self.id)).fetchone()
        if linha is None:
            raise NaoEncontrado('Arquivo não encontrado neste projeto.')
        return linha

    def _nome_usado(self, banco, nome: str) -> bool:
        return banco.execute('SELECT 1 FROM arquivos WHERE projeto_id = ? AND nome = ? AND excluido_em IS NULL',
                             (self.id, nome)).fetchone() is not None

    def _nome_livre(self, banco, nome: str) -> str:
        base, extensao = os.path.splitext(nome)
        livre, n = nome, 1
        while self._nome_usado(banco, livre):
            n += 1
            livre = f'{base} ({n}){extensao}'
        return livre


def _nome_em_uso(nome: str) -> NomeEmUso:
    return NomeEmUso(f"Já existe um arquivo chamado '{nome}' neste projeto.")


def _info_projeto(linha) -> InfoProjeto:
    return InfoProjeto(id=linha['id'], titulo=linha['titulo'], n_arquivos=linha['n_arquivos'],
                       excluido_em=datetime.fromisoformat(linha['excluido_em']) if linha['excluido_em'] else None,
                       criado_em=datetime.fromisoformat(linha['criado_em']),
                       modificado_em=datetime.fromisoformat(linha['modificado_em']))


def _info_arquivo(linha) -> InfoArquivo:
    return InfoArquivo(id=linha['id'], nome=linha['nome'], tipo=linha['tipo'], nome_original=linha['nome_original'],
                       criado_em=datetime.fromisoformat(linha['criado_em']),
                       modificado_em=datetime.fromisoformat(linha['modificado_em']))
