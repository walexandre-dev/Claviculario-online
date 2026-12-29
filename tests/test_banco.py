import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from flask_migrate import downgrade, upgrade

from app import create_app
from app.chaves import servico
from app.extensions import db
from app.models import Chave, Movimentacao, Usuario
from config import TestConfig
from migrate import importar


def _app(url):
    class Config(TestConfig):
        SQLALCHEMY_DATABASE_URI = url
        SQLALCHEMY_ENGINE_OPTIONS = {}
    return create_app(Config)


def _verificar_migracao(url):
    with _app(url).app_context():
        upgrade(revision='0001')
        db.session.execute(db.text(
            "INSERT INTO usuario (id, nome, email, senha_hash) VALUES "
            "(1, 'Ana', 'ana@x.com', 'h'), (2, 'Bia', 'bia1@x.com', 'h'), (3, 'Bia', 'bia2@x.com', 'h')"))
        db.session.execute(db.text("INSERT INTO chave (id, nome, status) VALUES (1, 'Sala 1', 'Em Uso')"))
        db.session.execute(db.text(
            "INSERT INTO movimentacao (id, chave_id, usuario_nome) VALUES (1, 1, 'Ana'), (2, 1, 'Bia')"))
        db.session.commit()
        upgrade()
        assert Chave.query.one().ativa is True
        assert [m.usuario_id for m in Movimentacao.query.order_by(Movimentacao.id)] == [1, None]
        assert not any(u.trocar_senha for u in Usuario.query)
        db.session.remove()
        downgrade(revision='base')
        db.engine.dispose()


def test_migracoes_sqlite(tmp_path):
    _verificar_migracao(f'sqlite:///{tmp_path}/teste.db')


postgres = pytest.mark.skipif('TEST_POSTGRES_URL' not in os.environ, reason='TEST_POSTGRES_URL não definida')


@postgres
def test_migracoes_postgres():
    _verificar_migracao(os.environ['TEST_POSTGRES_URL'])


@postgres
def test_retiradas_simultaneas_entregam_a_chave_uma_vez():
    app = _app(os.environ['TEST_POSTGRES_URL'])
    pessoas = 5
    with app.app_context():
        upgrade()
        try:
            db.session.add(Chave(id=1, nome='Disputada'))
            for i in range(pessoas):
                db.session.add(Usuario(id=i + 1, nome=f'Pessoa {i}', email=f'{i}@x.com', senha_hash='h'))
            db.session.commit()
            largada = Barrier(pessoas)

            def tentar(user_id):
                with app.app_context():
                    usuario = db.session.get(Usuario, user_id)
                    db.session.get(Chave, 1)
                    largada.wait()
                    try:
                        servico.retirar(1, usuario, 8)
                        return True
                    except servico.TransicaoInvalida:
                        return False

            with ThreadPoolExecutor(pessoas) as pool:
                resultados = list(pool.map(tentar, range(1, pessoas + 1)))
            assert resultados.count(True) == 1
            assert Movimentacao.query.count() == 1
        finally:
            db.session.remove()
            downgrade(revision='base')
            db.engine.dispose()


def test_importa_banco_do_mvp(app, tmp_path):
    caminho = tmp_path / 'banco.db'
    with sqlite3.connect(caminho) as antigo:
        antigo.executescript('''
            CREATE TABLE usuario (id INTEGER, nome TEXT, email TEXT, senha TEXT, tipo TEXT);
            CREATE TABLE chave (id INTEGER, nome TEXT, status TEXT);
            CREATE TABLE movimentacao (id INTEGER, chave_id INTEGER, usuario_nome TEXT,
                                       data_retirada TEXT, data_devolucao TEXT);
            INSERT INTO usuario VALUES (7, 'Ana', 'ana@x.com', '123', 'Admin');
            INSERT INTO chave VALUES (9, 'Sala 1', 'Em Uso');
            INSERT INTO movimentacao VALUES (3, 9, 'Ana', '2026-02-01 10:00:00.123456', NULL);
        ''')
    antigo.close()

    assert importar(caminho) == (1, 1, 1)
    mov = Movimentacao.query.one()
    assert (mov.usuario.email, mov.chave.nome, mov.data_retirada.hour) == ('ana@x.com', 'Sala 1', 13)
    assert Usuario.query.one().check_password('123')
    assert Usuario.query.one().trocar_senha is True
    with pytest.raises(RuntimeError):
        importar(caminho)


def test_comando_criar_admin(app):
    args = ['criar-admin', '--nome', 'Chefe Geral', '--email', 'chefe@escola.com', '--senha']
    runner = app.test_cli_runner()
    assert runner.invoke(args=[*args, 'fraca']).exit_code == 1
    assert runner.invoke(args=[*args, 'Forte@123']).exit_code == 0
    assert Usuario.query.one().is_admin
    assert runner.invoke(args=['popular-demo']).exit_code == 1
