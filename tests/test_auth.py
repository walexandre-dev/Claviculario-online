import pytest

from app import create_app
from config import TestConfig
from tests.conftest import login


def test_login_com_credenciais_invalidas(client, usuario_ativo):
    resp = login(client, 'ativo@escola.com', 'senha_errada')
    assert resp.status_code == 200
    assert 'incorretos' in resp.get_data(as_text=True)


def test_login_usuario_ativo_redireciona_para_painel(client, usuario_ativo):
    resp = login(client, 'ativo@escola.com', 'Senha@123')
    assert resp.status_code == 302
    assert resp.headers['Location'] == '/painel'


def test_login_usuario_pendente_autentica_e_vai_para_aguardando(client, usuario_pendente):
    # Regressão: Usuario.is_active costumava ser a própria coluna de
    # "aprovado pelo admin". Como UserMixin.is_authenticated depende de
    # is_active, um usuário pendente nunca ficava autenticado de verdade,
    # mesmo após um login "bem-sucedido" — quebrando o redirecionamento
    # para a tela de aprovação pendente.
    resp = login(client, 'pendente@escola.com', 'Senha@123')
    assert resp.status_code == 302
    assert resp.headers['Location'] == '/auth/aguardando-aprovacao'

    resp2 = client.get('/auth/aguardando-aprovacao')
    assert resp2.status_code == 200


def test_login_usuario_banido_e_bloqueado(client, usuario_ativo, db):
    usuario_ativo.is_banned = True
    db.session.commit()

    resp = login(client, 'ativo@escola.com', 'Senha@123')
    assert resp.status_code == 200
    assert 'banida' in resp.get_data(as_text=True)


def test_registrar_usuario_com_senha_fraca(client):
    resp = client.post('/auth/registrar', data={
        'nome': 'Novo Usuário',
        'email': 'novo@escola.com',
        'senha': '123',
        'confirmar_senha': '123',
    })
    assert resp.status_code == 200
    assert 'mínimo 8 caracteres' in resp.get_data(as_text=True)


def test_registrar_usuario_com_sucesso_fica_pendente(client, db):
    from app.models import Usuario

    resp = client.post('/auth/registrar', data={
        'nome': 'Novo Usuário',
        'email': 'novo@escola.com',
        'senha': 'Senha@123',
        'confirmar_senha': 'Senha@123',
    }, follow_redirects=True)
    assert resp.status_code == 200

    criado = Usuario.query.filter_by(email='novo@escola.com').first()
    assert criado is not None
    assert criado.aprovado is False


@pytest.mark.parametrize('destino', [
    'https://evil.example/x', '//evil.example', '/\\evil.example', 'javascript:alert(1)', '/\t/evil.example',
])
def test_login_ignora_redirecionamento_externo(client, usuario_ativo, destino):
    resp = client.post('/auth/login', query_string={'next': destino},
                       data={'email': 'ativo@escola.com', 'senha': 'Senha@123'})
    assert resp.headers['Location'] == '/painel'


def test_login_respeita_redirecionamento_interno(client, usuario_ativo):
    resp = client.post('/auth/login', query_string={'next': '/auth/minhas-sessoes'},
                       data={'email': 'ativo@escola.com', 'senha': 'Senha@123'})
    assert resp.headers['Location'] == '/auth/minhas-sessoes'


def test_setup_publico_nao_existe_mais(client):
    assert client.get('/setup').status_code == 404
    assert 'Admin@123' not in client.get('/auth/login').get_data(as_text=True)


def test_rate_limit_do_login_nao_bloqueia_colega_da_mesma_rede():
    class Config(TestConfig):
        RATELIMIT_ENABLED = True

    app = create_app(Config)
    with app.app_context():
        from app.extensions import db, limiter
        db.create_all()
        try:
            client = app.test_client()
            codigos = [login(client, 'a@escola.com', 'x').status_code for _ in range(11)]
            assert codigos == [200] * 10 + [429]
            assert login(client, 'b@escola.com', 'x').status_code == 200
        finally:
            limiter.reset()
            limiter.enabled = False


def test_alterar_senha(client, usuario_ativo):
    login(client, 'ativo@escola.com', 'Senha@123')
    dados = {'senha_atual': 'errada', 'nova_senha': 'Nova@1234', 'confirmar_senha': 'Nova@1234'}
    client.post('/auth/alterar-senha', data=dados)
    assert usuario_ativo.check_password('Senha@123')
    client.post('/auth/alterar-senha', data={**dados, 'senha_atual': 'Senha@123'})
    assert usuario_ativo.check_password('Nova@1234')


def test_sessao_expirada_ou_revogada_derruba_o_acesso(client, usuario_ativo, db):
    from app.models import SessaoAtiva

    login(client, 'ativo@escola.com', 'Senha@123')
    assert client.get('/painel').status_code == 200
    SessaoAtiva.query.delete()
    db.session.commit()
    assert client.get('/painel').status_code == 302
