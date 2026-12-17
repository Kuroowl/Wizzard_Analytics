"""
Salvar um Arquivo em disco e reabri-lo igual (Fase 6).

Uma pasta por arquivo:

    <pasta>/
        arquivo.json            canais, eixos, análises, árvore, estilos...
        tabelas/<código>.parquet  os dados: tabelas dos blocos e séries das análises

O nome de cada tabela é o código do CONTEÚDO dela (sha256). Consequências:
    - uma tabela gravada nunca é modificada: dados diferentes = outro nome.
      Se a gravação for interrompida, o arquivo.json antigo continua
      apontando para as tabelas antigas, que ainda estão lá;
    - o que não mudou não é gravado de novo (trocar a cor de uma curva só
      reescreve o arquivo.json);
    - conteúdo igual ocupa espaço uma vez (tabela original sem edições,
      análise e o canal dela).

Sem pickle: ele executa código ao abrir e quebra quando uma classe muda.

O que NÃO é salvo é estado de tela, refeito ao abrir: a figura, o preview da
Nova Amostragem e os olhos acesos da árvore (que já se apagam ao sair do
modo). Ver NAO_SALVOS — um campo novo nas classes é salvo sozinho, ou faz
um teste falhar (tests/test_persistencia.py) se precisar de tratamento.
"""

import hashlib
import io
import json
import os
import tempfile
from dataclasses import fields, is_dataclass

import numpy as np
import pandas as pd

from src.core.arquivo import Arquivo, Canal, PreferenciasCanal, PreferenciasGrafico, StatusCanal
from src.core.bloco import Bloco
from src.core.derivados import ArvoreDerivados, CanalDerivado, NoDerivado, Serie

# Aumentar quando o arquivo.json mudar de um jeito que versões antigas do
# programa não entendam. Campo novo com valor padrão não precisa.
VERSAO_FORMATO = 1

NOME_ESTADO = 'arquivo.json'
PASTA_TABELAS = 'tabelas'

# Estado de tela, por classe.
NAO_SALVOS = {Arquivo: {'figura', 'preview_amostragem'}, NoDerivado: {'visivel'}}
# Campos do Arquivo com tratamento próprio; os outros são valores simples.
CAMPOS_COMPOSTOS = {'blocos', 'canais', 'preferencias', 'arvore', 'canais_derivados'}

COLUNAS_SERIE = ('x', 'y', 'sigma', 'erro_padrao')


class ErroAoAbrir(ValueError):
    """O que está em disco não pode ser aberto. A mensagem é para o usuário."""


# ============================================================================
# Valores simples <-> JSON
# ============================================================================
# O JSON não tem tupla, conjunto nem vetor: vão marcados, para voltar com o
# mesmo tipo (a comparação de parâmetros distingue lista de tupla).

_MARCA = '__tipo__'


def _para_json(valor):
    if valor is None or isinstance(valor, (bool, int, float, str)) and not isinstance(valor, np.generic):
        return valor
    if isinstance(valor, np.generic):
        return _para_json(valor.item())
    if isinstance(valor, list):
        return [_para_json(v) for v in valor]
    if isinstance(valor, tuple):
        return {_MARCA: 'tupla', 'itens': [_para_json(v) for v in valor]}
    if isinstance(valor, (set, frozenset)):
        return {_MARCA: 'conjunto', 'itens': sorted(_para_json(v) for v in valor)}
    if isinstance(valor, np.ndarray):
        return {_MARCA: 'vetor', 'dtype': str(valor.dtype), 'itens': _para_json(valor.tolist())}
    if isinstance(valor, dict):
        if any(not isinstance(k, str) for k in valor) or _MARCA in valor:
            raise TypeError(f'dicionário com chave que não dá para salvar: {list(valor)!r}')
        return {k: _para_json(v) for k, v in valor.items()}
    raise TypeError(f'não sei salvar um valor do tipo {type(valor).__name__}')


def _de_json(valor):
    if isinstance(valor, list):
        return [_de_json(v) for v in valor]
    if isinstance(valor, dict):
        tipo = valor.get(_MARCA)
        if tipo is None:
            return {k: _de_json(v) for k, v in valor.items()}
        itens = _de_json(valor['itens'])
        if tipo == 'tupla':
            return tuple(itens)
        if tipo == 'conjunto':
            return set(itens)
        if tipo == 'vetor':
            return np.array(itens, dtype=valor['dtype'])
        raise ValueError(f'tipo desconhecido: {tipo!r}')
    return valor


def _campos(objeto, exceto=()) -> dict:
    """Os campos simples de uma dataclass, prontos para o JSON."""
    fora = set(exceto) | NAO_SALVOS.get(type(objeto), set())
    return {f.name: _para_json(getattr(objeto, f.name)) for f in fields(objeto) if f.name not in fora}


def _argumentos(classe, dados: dict) -> dict:
    """
    Os campos salvos que 'classe' conhece. Campo que falta (salvo por uma
    versão anterior) fica com o valor padrão da classe.
    """
    conhecidos = {f.name for f in fields(classe)}
    return {k: _de_json(v) for k, v in dados.items() if k in conhecidos}


# ============================================================================
# Preferências (dataclasses dentro de dataclasses)
# ============================================================================

def _preferencias_para_json(prefs) -> dict:
    resultado = {}
    for f in fields(prefs):
        valor = getattr(prefs, f.name)
        if f.name == 'por_canal':
            resultado[f.name] = {nome: _campos(p) for nome, p in valor.items()}
        elif is_dataclass(valor):
            resultado[f.name] = _campos(valor)
        else:
            resultado[f.name] = _para_json(valor)
    return resultado


def _preferencias_de_json(dados: dict) -> PreferenciasGrafico:
    prefs = PreferenciasGrafico()
    for f in fields(prefs):
        if f.name not in dados:
            continue
        salvo, atual = dados[f.name], getattr(prefs, f.name)
        if f.name == 'por_canal':
            prefs.por_canal = {nome: PreferenciasCanal(**_argumentos(PreferenciasCanal, p))
                               for nome, p in salvo.items()}
        elif is_dataclass(atual):
            for nome, valor in _argumentos(type(atual), salvo).items():
                setattr(atual, nome, valor)
        else:
            setattr(prefs, f.name, _de_json(salvo))
    return prefs


# ============================================================================
# Tabelas e séries
# ============================================================================

class _Gravador:
    """Grava tabelas na pasta, cada uma com o código do conteúdo como nome."""

    def __init__(self, pasta):
        self.pasta = pasta
        self.usadas = set()

    def tabela(self, df: pd.DataFrame) -> str:
        memoria = io.BytesIO()
        df.to_parquet(memoria, engine='pyarrow')
        conteudo = memoria.getvalue()
        codigo = hashlib.sha256(conteudo).hexdigest()
        if codigo not in self.usadas:
            self.usadas.add(codigo)
            caminho = _caminho_tabela(self.pasta, codigo)
            if not os.path.exists(caminho):
                _gravar_com_seguranca(caminho, conteudo)
        return codigo

    def serie(self, serie: Serie) -> str:
        return self.tabela(pd.DataFrame({c: getattr(serie, c) for c in COLUNAS_SERIE
                                         if getattr(serie, c) is not None}))


class _Leitor:

    def __init__(self, pasta):
        self.pasta = pasta
        self._series = {}

    def tabela(self, codigo: str) -> pd.DataFrame:
        return pd.read_parquet(_caminho_tabela(self.pasta, codigo), engine='pyarrow')

    def serie(self, codigo: str) -> Serie:
        # A análise e o canal dela (Add to file) dividem a mesma Serie.
        if codigo not in self._series:
            df = self.tabela(codigo)
            self._series[codigo] = Serie(**{c: df[c].to_numpy() for c in COLUNAS_SERIE if c in df.columns})
        return self._series[codigo]


def _caminho_tabela(pasta, codigo):
    return os.path.join(pasta, PASTA_TABELAS, f'{codigo}.parquet')


def _gravar_com_seguranca(caminho, conteudo: bytes) -> None:
    """
    Grava ao lado e só então troca: quem lê vê o arquivo antigo ou o novo
    inteiro, nunca um pedaço.
    """
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    descritor, temporario = tempfile.mkstemp(dir=os.path.dirname(caminho), suffix='.tmp')
    try:
        with os.fdopen(descritor, 'wb') as f:
            f.write(conteudo)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporario, caminho)
    except BaseException:
        if os.path.exists(temporario):
            os.remove(temporario)
        raise


# ============================================================================
# Salvar
# ============================================================================

def salvar_arquivo(arquivo: Arquivo, pasta) -> None:
    """
    Salva (ou atualiza) o arquivo em 'pasta'. As tabelas vão primeiro e o
    arquivo.json por último; as que deixaram de ser usadas saem no fim.
    """
    pasta = os.fspath(pasta)
    gravador = _Gravador(pasta)
    estado = _estado(arquivo, gravador)
    texto = json.dumps(estado, ensure_ascii=False, indent=1)
    _gravar_com_seguranca(os.path.join(pasta, NOME_ESTADO), texto.encode('utf-8'))
    _remover_tabelas_sem_uso(pasta, gravador.usadas)


def _estado(arquivo: Arquivo, gravador: _Gravador) -> dict:
    estado = {'versao_formato': VERSAO_FORMATO}
    estado.update(_campos(arquivo, exceto=CAMPOS_COMPOSTOS))
    estado['blocos'] = [
        {**_campos(b, exceto=('df_original', 'df_editado')),
         'original': gravador.tabela(b.df_original), 'editado': gravador.tabela(b.df_editado)}
        for b in arquivo.blocos]
    estado['canais'] = [{**_campos(c, exceto=('status',)), 'status': c.status.value}
                        for c in arquivo.canais.values()]
    estado['preferencias'] = _preferencias_para_json(arquivo.preferencias)
    estado['arvore'] = {
        'proximo_id': arquivo.arvore.proximo_id,
        'nos': [{**_campos(no, exceto=('serie',)), 'serie': gravador.serie(no.serie)} for no in arquivo.arvore]}
    estado['canais_derivados'] = [{**_campos(c, exceto=('serie',)), 'serie': gravador.serie(c.serie)}
                                  for c in arquivo.canais_derivados.values()]
    return estado


def _remover_tabelas_sem_uso(pasta, usadas) -> None:
    pasta_tabelas = os.path.join(pasta, PASTA_TABELAS)
    for nome in os.listdir(pasta_tabelas):
        codigo, extensao = os.path.splitext(nome)
        if extensao == '.parquet' and codigo not in usadas:
            os.remove(os.path.join(pasta_tabelas, nome))


# ============================================================================
# Abrir
# ============================================================================

def abrir_arquivo(pasta) -> Arquivo:
    """
    O arquivo salvo em 'pasta', pronto para continuar de onde parou.
    ErroAoAbrir se não há nada salvo, se os dados estão danificados ou se
    foram salvos por uma versão mais nova do programa.
    """
    pasta = os.fspath(pasta)
    try:
        with open(os.path.join(pasta, NOME_ESTADO), encoding='utf-8') as f:
            estado = json.load(f)
    except FileNotFoundError:
        raise ErroAoAbrir('Não há nenhum arquivo salvo aqui.') from None
    except ValueError as erro:      # JSON ou codificação inválidos
        raise ErroAoAbrir('O arquivo salvo está danificado e não pôde ser lido.') from erro

    versao = estado.get('versao_formato') if isinstance(estado, dict) else None
    if not isinstance(versao, int):
        raise ErroAoAbrir('O arquivo salvo está danificado e não pôde ser lido.')
    if versao > VERSAO_FORMATO:
        raise ErroAoAbrir('Este arquivo foi salvo por uma versão mais nova do Wizard Analytics. '
                          'Atualize o programa para abri-lo.')
    try:
        return _montar(estado, _Leitor(pasta))
    except FileNotFoundError as erro:
        raise ErroAoAbrir(f"Faltam dados de '{estado.get('nome', '?')}' na pasta do projeto.") from erro
    except (KeyError, TypeError, ValueError, OSError) as erro:
        raise ErroAoAbrir(f"Os dados salvos de '{estado.get('nome', '?')}' estão danificados.") from erro


def _montar(estado: dict, leitor: _Leitor) -> Arquivo:
    def com_serie(classe, dados):
        return classe(**{**_argumentos(classe, dados), 'serie': leitor.serie(dados['serie'])})

    blocos = [Bloco(**{**_argumentos(Bloco, b), 'df_original': leitor.tabela(b['original']),
                       'df_editado': leitor.tabela(b['editado'])})
              for b in estado['blocos']]
    canais = {c['nome_interno']: Canal(**{**_argumentos(Canal, c), 'status': StatusCanal(c['status'])})
              for c in estado['canais']}
    arvore = ArvoreDerivados.restaurar([com_serie(NoDerivado, no) for no in estado['arvore']['nos']],
                                       estado['arvore']['proximo_id'])
    derivados = {c['nome']: com_serie(CanalDerivado, c) for c in estado['canais_derivados']}
    simples = {k: v for k, v in _argumentos(Arquivo, estado).items() if k not in CAMPOS_COMPOSTOS}
    return Arquivo(**simples, blocos=blocos, canais=canais, arvore=arvore, canais_derivados=derivados,
                   preferencias=_preferencias_de_json(estado['preferencias']))
