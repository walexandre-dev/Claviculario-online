import secrets
from datetime import timedelta

from flask_login import UserMixin

from app.extensions import db
from app.utils.tempo import agora_utc


class Usuario(UserMixin, db.Model):
    __tablename__ = 'usuario'

    id         = db.Column(db.Integer, primary_key=True)
    nome       = db.Column(db.String(100), nullable=False)
    email      = db.Column(db.String(100), unique=True, nullable=False)
    senha_hash = db.Column(db.String(256), nullable=False)
    tipo       = db.Column(db.String(20), default='Comum')
    aprovado   = db.Column(db.Boolean, default=False)
    is_banned  = db.Column(db.Boolean, default=False)
    criado_em  = db.Column(db.DateTime, default=agora_utc)
    trocar_senha = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())

    sessoes = db.relationship(
        'SessaoAtiva',
        backref='usuario',
        lazy='dynamic',
        cascade='all, delete-orphan'
    )

    def set_password(self, senha):
        from werkzeug.security import generate_password_hash
        self.senha_hash = generate_password_hash(senha)

    def check_password(self, senha):
        from werkzeug.security import check_password_hash
        return check_password_hash(self.senha_hash, senha)

    @property
    def is_admin(self):
        return self.tipo == 'Admin'

    @property
    def is_active(self):
        # Flask-Login usa is_active para decidir se a conta pode autenticar
        # (is_authenticated depende disso). Aqui só bloqueamos usuários
        # banidos — "aprovado" é uma condição de negócio separada (acesso ao
        # painel), tratada nas rotas, e não deve impedir o login em si.
        return not self.is_banned

    def get_id(self):
        return str(self.id)

    def __repr__(self):
        return f'<Usuario {self.email}>'


class Chave(db.Model):
    __tablename__ = 'chave'

    DISPONIVEL = 'Disponivel'
    EM_USO = 'Em Uso'
    PENDENTE = 'Pendente'

    NOME_MAX = 50
    LOCALIZACAO_MAX = 80

    id     = db.Column(db.Integer, primary_key=True)
    nome   = db.Column(db.String(NOME_MAX), nullable=False)
    status = db.Column(db.String(20), default=DISPONIVEL)
    localizacao = db.Column(db.String(LOCALIZACAO_MAX))
    # Exclusão lógica: apagar a linha deixaria o histórico sem o nome da chave.
    ativa  = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())

    movimentacoes = db.relationship(
        'Movimentacao',
        backref='chave',
        lazy=True
    )

    def __repr__(self):
        return f'<Chave {self.nome}>'


class Movimentacao(db.Model):
    __tablename__ = 'movimentacao'

    id            = db.Column(db.Integer, primary_key=True)
    chave_id      = db.Column(db.Integer, db.ForeignKey('chave.id'), index=True)
    usuario_id    = db.Column(
        db.Integer,
        db.ForeignKey('usuario.id', name='fk_movimentacao_usuario', ondelete='SET NULL'),
        index=True
    )
    # Cópia do nome no momento da retirada: sobrevive à exclusão do usuário.
    usuario_nome  = db.Column(db.String(100))
    data_retirada = db.Column(db.DateTime, default=agora_utc)
    prazo_devolucao = db.Column(db.DateTime)
    data_devolucao = db.Column(db.DateTime, nullable=True)
    recebido_por  = db.Column(db.String(100))

    usuario = db.relationship('Usuario', backref=db.backref('movimentacoes', lazy='dynamic'))

    @property
    def atrasada(self):
        if not self.prazo_devolucao:
            return False
        return (self.data_devolucao or agora_utc()) > self.prazo_devolucao

    def __repr__(self):
        return f'<Movimentacao chave={self.chave_id}>'


class SessaoAtiva(db.Model):
    __tablename__ = 'sessao_ativa'

    id            = db.Column(db.Integer, primary_key=True)
    usuario_id    = db.Column(db.Integer, db.ForeignKey('usuario.id'), nullable=False)
    token_sessao  = db.Column(db.String(128), unique=True, nullable=False)
    ip_address    = db.Column(db.String(50))
    dispositivo   = db.Column(db.String(300))
    criado_em     = db.Column(db.DateTime, default=agora_utc)
    ultimo_acesso = db.Column(db.DateTime, default=agora_utc)
    expira_em     = db.Column(db.DateTime)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        if not self.token_sessao:
            self.token_sessao = secrets.token_hex(32)
        if not self.expira_em:
            self.expira_em = agora_utc() + timedelta(days=30)

    @property
    def is_expired(self):
        return agora_utc() > self.expira_em

    @property
    def esta_ativo_agora(self):
        if not self.ultimo_acesso:
            return False
        delta = agora_utc() - self.ultimo_acesso
        return delta.total_seconds() < 300  # 5 minutos

    @property
    def tempo_desde_acesso(self):
        if not self.ultimo_acesso:
            return 'Desconhecido'
        delta = agora_utc() - self.ultimo_acesso
        seconds = int(delta.total_seconds())
        if seconds < 60:
            return 'Agora mesmo'
        elif seconds < 3600:
            return f'Há {seconds // 60} min'
        elif seconds < 86400:
            return f'Há {seconds // 3600}h'
        else:
            return f'Há {seconds // 86400}d'

    def __repr__(self):
        return f'<SessaoAtiva user={self.usuario_id} ip={self.ip_address}>'
