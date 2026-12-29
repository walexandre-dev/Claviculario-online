from datetime import datetime, timedelta

import pytest

from app.models import Chave, Movimentacao
from app.utils.tempo import agora_utc
from tests.conftest import login


def test_retirar_e_devolver_chave_fluxo_usuario_comum(client, usuario_ativo, chave):
    login(client, 'ativo@escola.com', 'Senha@123')

    resp = client.post(f'/retirar/{chave.id}', follow_redirects=True)
    assert resp.status_code == 200
    assert chave.status == 'Em Uso'

    resp = client.post(f'/devolver/{chave.id}', follow_redirects=True)
    assert resp.status_code == 200
    # Usuário comum não confirma a devolução sozinho: fica "Pendente"
    assert chave.status == 'Pendente'


def test_admin_confirma_devolucao(client, admin_user, chave, db):
    chave.status = 'Pendente'
    db.session.add(Movimentacao(chave_id=chave.id, usuario_nome='Alguém'))
    db.session.commit()

    login(client, 'admin@escola.com', 'Admin@123')
    resp = client.post(f'/confirmar/{chave.id}', follow_redirects=True)
    assert resp.status_code == 200
    assert chave.status == 'Disponivel'


def test_usuario_pendente_nao_acessa_painel(client, usuario_pendente):
    login(client, 'pendente@escola.com', 'Senha@123')
    resp = client.get('/painel', follow_redirects=False)
    assert resp.status_code == 302
    assert resp.headers['Location'] == '/auth/aguardando-aprovacao'


def test_usuario_comum_nao_pode_excluir_chave(client, usuario_ativo, chave):
    login(client, 'ativo@escola.com', 'Senha@123')
    resp = client.post(f'/chaves/excluir/{chave.id}', follow_redirects=True)
    assert resp.status_code == 200
    assert chave.ativa is True


def test_usuario_nao_devolve_chave_de_outro(client, usuario_ativo, outro_usuario, chave):
    login(client, 'ativo@escola.com', 'Senha@123')
    client.post(f'/retirar/{chave.id}')
    client.get('/auth/logout')

    login(client, 'outra@escola.com', 'Senha@123')
    resp = client.post(f'/devolver/{chave.id}', follow_redirects=True)
    assert 'Só quem retirou' in resp.get_data(as_text=True)
    assert chave.status == 'Em Uso'


def test_chave_retirada_nao_pode_ser_retirada_de_novo(client, usuario_ativo, chave):
    login(client, 'ativo@escola.com', 'Senha@123')
    client.post(f'/retirar/{chave.id}')
    client.post(f'/retirar/{chave.id}')
    assert Movimentacao.query.count() == 1


def test_retirada_registra_prazo_e_responsavel(client, usuario_ativo, chave):
    login(client, 'ativo@escola.com', 'Senha@123')
    client.post(f'/retirar/{chave.id}', data={'horas': 24})
    mov = Movimentacao.query.one()
    assert mov.usuario_id == usuario_ativo.id
    assert mov.prazo_devolucao - mov.data_retirada == timedelta(hours=24)


def test_prazo_fora_da_lista_e_recusado(client, usuario_ativo, chave):
    login(client, 'ativo@escola.com', 'Senha@123')
    client.post(f'/retirar/{chave.id}', data={'horas': 99999})
    assert chave.status == 'Disponivel'


def test_admin_recusa_devolucao(client, admin_user, usuario_ativo, chave):
    login(client, 'ativo@escola.com', 'Senha@123')
    client.post(f'/retirar/{chave.id}')
    client.post(f'/devolver/{chave.id}')
    client.get('/auth/logout')

    login(client, 'admin@escola.com', 'Admin@123')
    client.post(f'/recusar/{chave.id}')
    assert chave.status == 'Em Uso'
    assert Movimentacao.query.one().data_devolucao is None

    client.post(f'/devolver/{chave.id}')
    assert chave.status == 'Disponivel'
    assert Movimentacao.query.one().recebido_por == 'Administrador'


@pytest.mark.parametrize('rota', ['confirmar', 'recusar', 'chaves/editar', 'chaves/excluir'])
def test_acoes_de_admin_bloqueadas_para_usuario_comum(client, usuario_ativo, chave, db, rota):
    chave.status = 'Pendente'
    db.session.commit()
    login(client, 'ativo@escola.com', 'Senha@123')
    client.post(f'/{rota}/{chave.id}', data={'nome': 'Alterada'})
    assert (chave.status, chave.nome, chave.ativa) == ('Pendente', 'Sala 101', True)


def test_painel_mostra_atraso(client, usuario_ativo, chave, db):
    chave.status = 'Em Uso'
    db.session.add(Movimentacao(
        chave_id=chave.id, usuario_id=usuario_ativo.id, usuario_nome=usuario_ativo.nome,
        prazo_devolucao=agora_utc() - timedelta(hours=1),
    ))
    db.session.commit()
    login(client, 'ativo@escola.com', 'Senha@123')
    html = client.get('/painel').get_data(as_text=True)
    assert 'Atrasada desde' in html
    assert '1 atrasada' in html


def test_excluir_chave_preserva_historico(client, admin_user, chave, db):
    db.session.add(Movimentacao(chave_id=chave.id, usuario_nome='Alguém', data_devolucao=agora_utc()))
    db.session.commit()
    login(client, 'admin@escola.com', 'Admin@123')
    client.post(f'/chaves/excluir/{chave.id}')
    assert chave.ativa is False
    assert Movimentacao.query.one().chave.nome == 'Sala 101'
    assert client.post(f'/retirar/{chave.id}').status_code == 404


def test_cadastro_e_edicao_recusam_nome_duplicado(client, admin_user, chave):
    login(client, 'admin@escola.com', 'Admin@123')
    client.post('/chaves/nova', data={'nome': 'sala 101'})
    assert Chave.query.count() == 1
    client.post(f'/chaves/editar/{chave.id}', data={'nome': 'Sala 101', 'localizacao': 'Quadro A'})
    assert chave.localizacao == 'Quadro A'


def test_historico_filtra_e_exibe_no_fuso_local(client, usuario_ativo, chave, db):
    # 01:30 UTC do dia 11 ainda é 22:30 do dia 10 em São Paulo.
    db.session.add(Movimentacao(
        chave_id=chave.id, usuario_nome='Noturno', data_retirada=datetime(2026, 3, 11, 1, 30),
    ))
    db.session.commit()
    login(client, 'ativo@escola.com', 'Senha@123')
    html = client.get('/painel?data_inicio=2026-03-10&data_fim=2026-03-10').get_data(as_text=True)
    assert '10/03/2026' in html
    assert '22:30' in html
    html = client.get('/painel?data_inicio=2026-03-11&data_fim=2026-03-11').get_data(as_text=True)
    assert 'Nenhum registro encontrado' in html


@pytest.mark.parametrize('fim', ['abc', '9999-12-31', '2020-01-01', ''])
def test_periodo_invalido_nao_gera_relatorio_completo(client, usuario_ativo, fim):
    login(client, 'ativo@escola.com', 'Senha@123')
    resp = client.get(f'/exportar-pdf?data_inicio=2026-03-10&data_fim={fim}')
    assert resp.status_code == 302


def test_exportar_pdf_com_movimentacao_aberta_e_atrasada(client, usuario_ativo, chave, db):
    db.session.add(Movimentacao(
        chave_id=chave.id, usuario_nome='João ✨', prazo_devolucao=agora_utc() - timedelta(hours=1),
    ))
    db.session.commit()
    login(client, 'ativo@escola.com', 'Senha@123')
    resp = client.get('/exportar-pdf')
    assert resp.status_code == 200
    assert resp.data.startswith(b'%PDF')
