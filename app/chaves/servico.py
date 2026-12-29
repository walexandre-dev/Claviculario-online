"""Transições de estado da chave.

Cada transição é um UPDATE condicionado ao status atual. Com dois pedidos
simultâneos, o banco deixa só um deles alterar a linha; ler o status e gravar
depois permitiria entregar a mesma chave a duas pessoas.
"""
from datetime import timedelta

from sqlalchemy import update

from app.extensions import db
from app.models import Chave, Movimentacao
from app.utils.tempo import agora_utc


class TransicaoInvalida(Exception):
    pass


def _transicionar(chave_id, de, **valores):
    resultado = db.session.execute(
        update(Chave)
        .where(Chave.id == chave_id, Chave.ativa.is_(True), Chave.status.in_(de))
        .values(**valores)
    )
    if resultado.rowcount != 1:
        db.session.rollback()
        raise TransicaoInvalida


def movimentacao_aberta(chave_id):
    return (
        Movimentacao.query
        .filter_by(chave_id=chave_id, data_devolucao=None)
        .order_by(Movimentacao.id.desc())
        .first()
    )


def retirar(chave_id, usuario, horas):
    _transicionar(chave_id, [Chave.DISPONIVEL], status=Chave.EM_USO)
    agora = agora_utc()
    db.session.add(Movimentacao(
        chave_id=chave_id,
        usuario_id=usuario.id,
        usuario_nome=usuario.nome,
        data_retirada=agora,
        prazo_devolucao=agora + timedelta(hours=horas),
    ))
    db.session.commit()


def solicitar_devolucao(chave_id):
    _transicionar(chave_id, [Chave.EM_USO], status=Chave.PENDENTE)
    db.session.commit()


def receber(chave_id, admin):
    _transicionar(chave_id, [Chave.EM_USO, Chave.PENDENTE], status=Chave.DISPONIVEL)
    # Fecha todas as abertas: bancos antigos podem ter duplicatas da mesma chave.
    Movimentacao.query.filter_by(chave_id=chave_id, data_devolucao=None).update(
        {'data_devolucao': agora_utc(), 'recebido_por': admin.nome}
    )
    db.session.commit()


def recusar_devolucao(chave_id):
    _transicionar(chave_id, [Chave.PENDENTE], status=Chave.EM_USO)
    db.session.commit()


def arquivar(chave_id):
    _transicionar(chave_id, [Chave.DISPONIVEL], ativa=False)
    db.session.commit()
