import re

from app.models import Movimentacao, Usuario
from tests.conftest import login


def _entrar_admin(client):
    login(client, 'admin@escola.com', 'Admin@123')


def test_redefinir_senha_forca_troca_no_proximo_acesso(client, admin_user, usuario_ativo):
    _entrar_admin(client)
    resp = client.post(f'/admin/usuarios/redefinir-senha/{usuario_ativo.id}')
    assert resp.headers['Cache-Control'] == 'no-store'
    senha = re.search(r'<code[^>]*>([^<]+)</code>', resp.get_data(as_text=True))[1]
    client.get('/auth/logout')

    login(client, 'ativo@escola.com', senha)
    assert client.get('/painel').headers['Location'] == '/auth/alterar-senha'
    client.post('/auth/alterar-senha', data={
        'senha_atual': senha, 'nova_senha': 'Nova@1234', 'confirmar_senha': 'Nova@1234',
    })
    assert client.get('/painel').status_code == 200


def test_novo_usuario_valida_senha_e_permissao(client, admin_user):
    _entrar_admin(client)
    dados = {'nome': 'Maria Souza', 'email': 'maria@escola.com', 'senha': 'Senha@123', 'tipo': 'Comum'}
    client.post('/admin/usuarios/novo', data={**dados, 'senha': '123'})
    client.post('/admin/usuarios/novo', data={**dados, 'tipo': 'Root'})
    assert Usuario.query.filter_by(email='maria@escola.com').first() is None
    client.post('/admin/usuarios/novo', data=dados)
    assert Usuario.query.filter_by(email='maria@escola.com').one().trocar_senha is True


def test_usuario_ativo_nao_pode_ser_excluido(client, admin_user, usuario_ativo):
    _entrar_admin(client)
    client.post(f'/admin/usuarios/rejeitar/{usuario_ativo.id}')
    assert Usuario.query.filter_by(email='ativo@escola.com').first() is not None


def test_excluir_banido_exige_devolucao_e_preserva_historico(client, admin_user, usuario_ativo, chave):
    user_id = usuario_ativo.id
    login(client, 'ativo@escola.com', 'Senha@123')
    client.post(f'/retirar/{chave.id}')
    client.get('/auth/logout')

    _entrar_admin(client)
    client.post(f'/admin/usuarios/banir/{user_id}')
    client.post(f'/admin/usuarios/rejeitar/{user_id}')
    assert Usuario.query.filter_by(id=user_id).count() == 1

    client.post(f'/devolver/{chave.id}')
    client.post(f'/admin/usuarios/rejeitar/{user_id}')
    assert Usuario.query.filter_by(id=user_id).count() == 0
    mov = Movimentacao.query.one()
    assert (mov.usuario_id, mov.usuario_nome) == (None, 'Usuário Ativo')


def test_nome_malicioso_nao_vira_script(client, admin_user, usuario_pendente, db):
    usuario_pendente.nome = "x');alert(1);//"
    db.session.commit()
    _entrar_admin(client)
    html = client.get('/admin/usuarios').get_data(as_text=True)
    assert 'onsubmit' not in html
    assert 'data-confirm="Rejeitar e excluir o cadastro de x&#39;);alert(1);//?"' in html
