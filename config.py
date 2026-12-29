import os
from datetime import timedelta

from dotenv import load_dotenv
from sqlalchemy.pool import StaticPool

load_dotenv()

_DEV_SECRET_KEY = 'dev-only-insecure-secret-key'


def _secret_key():
    chave = os.environ.get('SECRET_KEY')
    if chave:
        return chave
    return _DEV_SECRET_KEY if os.environ.get('FLASK_DEBUG') == '1' else None


def _database_uri():
    uri = os.environ.get('DATABASE_URL') or 'sqlite:///banco_v3.db'
    # Provedores entregam "postgres://"; o SQLAlchemy exige o driver explícito.
    for prefixo in ('postgres://', 'postgresql://'):
        if uri.startswith(prefixo):
            return 'postgresql+psycopg://' + uri[len(prefixo):]
    return uri


class Config:
    # None fora do modo debug: create_app() falha rápido em vez de usar uma
    # chave fixa em produção.
    SECRET_KEY = _secret_key()
    SQLALCHEMY_DATABASE_URI = _database_uri()
    SQLALCHEMY_ENGINE_OPTIONS = {'pool_pre_ping': True}
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    APP_TIMEZONE = os.environ.get('APP_TIMEZONE', 'America/Sao_Paulo')
    PRAZO_PADRAO_HORAS = int(os.environ.get('PRAZO_PADRAO_HORAS', '8'))

    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600

    SESSION_TOKEN_EXPIRY_DAYS = 30
    PERMANENT_SESSION_LIFETIME = timedelta(days=SESSION_TOKEN_EXPIRY_DAYS)
    MAX_SESSOES_POR_USUARIO = int(os.environ.get('MAX_SESSOES_POR_USUARIO', '10'))

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    SESSION_COOKIE_SECURE = os.environ.get('SESSION_COOKIE_SECURE', '0') == '1'

    # Quantidade de proxies confiáveis à frente do app. Com 0, X-Forwarded-For
    # é ignorado: qualquer cliente poderia forjá-lo e escapar do rate limit.
    TRUSTED_PROXIES = int(os.environ.get('TRUSTED_PROXIES', '0'))

    RATELIMIT_STORAGE_URI = os.environ.get('RATELIMIT_STORAGE_URI', 'memory://')

    # Nenhuma rota recebe upload, então 1 MB já é folgado.
    MAX_CONTENT_LENGTH = int(os.environ.get('MAX_CONTENT_LENGTH', str(1024 * 1024)))


class TestConfig(Config):
    """Configuração usada pela suíte de testes (tests/conftest.py)."""
    SECRET_KEY = 'test-secret-key'
    # StaticPool mantém uma única conexão SQLite viva durante todo o teste;
    # sem isso, cada nova conexão em memória cria um banco vazio diferente.
    SQLALCHEMY_DATABASE_URI = 'sqlite://'
    SQLALCHEMY_ENGINE_OPTIONS = {
        'poolclass': StaticPool,
        'connect_args': {'check_same_thread': False},
    }
    APP_TIMEZONE = 'America/Sao_Paulo'
    SESSION_COOKIE_SECURE = False
    WTF_CSRF_ENABLED = False
    TESTING = True
    RATELIMIT_ENABLED = False
