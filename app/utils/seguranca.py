import re
import secrets
from functools import wraps
from urllib.parse import urlsplit

from flask import flash, redirect, url_for
from flask_login import current_user

EMAIL_RE = re.compile(r'^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$')
# O teto de 128 evita gastar CPU com hash de senhas absurdamente grandes.
SENHA_RE = re.compile(r'^(?=.*[A-Za-z])(?=.*\d).{8,128}$')
TIPOS_USUARIO = ('Comum', 'Admin')

NOME_MAX = 100
EMAIL_MAX = 100


def validar_nome(nome):
    if not 3 <= len(nome) <= NOME_MAX:
        return f'Nome deve ter entre 3 e {NOME_MAX} caracteres.'
    return None


def validar_email(email):
    if len(email) > EMAIL_MAX or not EMAIL_RE.match(email):
        return 'Formato de e-mail inválido.'
    return None


def validar_senha(senha):
    if not SENHA_RE.match(senha):
        return 'Senha deve ter mínimo 8 caracteres com letras e números.'
    return None


def gerar_senha_temporaria():
    while True:
        senha = secrets.token_urlsafe(9)
        if SENHA_RE.match(senha):
            return senha


def destino_seguro(destino):
    """Aceita apenas caminhos internos; navegadores tratam '\\' como '/'."""
    if not destino or not destino.startswith('/') or destino.startswith('//'):
        return None
    if '\\' in destino or any(ord(c) < 32 for c in destino):
        return None
    partes = urlsplit(destino)
    return None if partes.scheme or partes.netloc else destino


def active_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for('auth.login'))
        if not current_user.aprovado:
            return redirect(url_for('auth.aguardando_aprovacao'))
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    @wraps(f)
    @active_required
    def decorated(*args, **kwargs):
        if not current_user.is_admin:
            flash('Acesso restrito a administradores.', 'danger')
            return redirect(url_for('chaves.index'))
        return f(*args, **kwargs)
    return decorated
