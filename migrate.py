#!/usr/bin/env python3
"""Importa o banco do MVP (instance/banco.db) para o banco atual, que deve estar vazio.

Uso: flask db upgrade && python migrate.py
"""
import os
import sqlite3
import sys
from collections import Counter
from datetime import datetime

from app import create_app
from app.extensions import db
from app.models import Chave, Movimentacao, Usuario
from app.utils.tempo import local_para_utc

OLD_DB = 'instance/banco.db'


def _data(valor):
    # O MVP gravava horário local; o banco atual usa UTC.
    return local_para_utc(datetime.fromisoformat(valor)) if valor else None


def importar(caminho=OLD_DB):
    if Usuario.query.first() or Chave.query.first():
        raise RuntimeError('O banco de destino não está vazio; nada foi importado.')

    antigo = sqlite3.connect(f'file:{caminho}?mode=ro', uri=True)
    antigo.row_factory = sqlite3.Row
    try:
        usuarios = []
        for linha in antigo.execute('SELECT * FROM usuario'):
            usuario = Usuario(
                nome=linha['nome'], email=linha['email'].strip().lower(),
                tipo=linha['tipo'] or 'Comum', aprovado=True, trocar_senha=True,
            )
            # O MVP guardava senhas em texto puro: elas servem só para o primeiro acesso.
            usuario.set_password(linha['senha'])
            usuarios.append(usuario)

        chaves = {
            linha['id']: Chave(nome=linha['nome'], status=linha['status'])
            for linha in antigo.execute('SELECT * FROM chave')
        }
        db.session.add_all([*usuarios, *chaves.values()])
        db.session.flush()

        # O MVP só guardava o nome; homônimos ficam sem vínculo.
        repetidos = Counter(u.nome for u in usuarios)
        por_nome = {u.nome: u.id for u in usuarios if repetidos[u.nome] == 1}
        movimentacoes = [
            Movimentacao(
                chave_id=chaves[linha['chave_id']].id if linha['chave_id'] in chaves else None,
                usuario_id=por_nome.get(linha['usuario_nome']),
                usuario_nome=linha['usuario_nome'],
                data_retirada=_data(linha['data_retirada']),
                data_devolucao=_data(linha['data_devolucao']),
            )
            for linha in antigo.execute('SELECT * FROM movimentacao ORDER BY id')
        ]
        db.session.add_all(movimentacoes)
        db.session.commit()
    finally:
        antigo.close()
    return len(usuarios), len(chaves), len(movimentacoes)


if __name__ == '__main__':
    if not os.path.exists(OLD_DB):
        sys.exit(f'Banco antigo não encontrado em {OLD_DB}.')
    with create_app().app_context():
        try:
            totais = importar()
        except RuntimeError as erro:
            sys.exit(str(erro))
    print('Importados: {} usuários, {} chaves e {} movimentações.'.format(*totais))
    print('Cada usuário entra com a senha antiga e define uma nova no primeiro acesso.')
