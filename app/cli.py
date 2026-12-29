import click
from flask import current_app

from app.extensions import db
from app.models import Chave, Usuario
from app.utils.seguranca import gerar_senha_temporaria, validar_email, validar_nome, validar_senha


def registrar_comandos(app):
    app.cli.add_command(criar_admin)
    app.cli.add_command(popular_demo)


@click.command('criar-admin')
@click.option('--nome', prompt='Nome')
@click.option('--email', prompt='E-mail')
@click.password_option('--senha', prompt='Senha', confirmation_prompt='Repita a senha')
def criar_admin(nome, email, senha):
    """Cria um administrador já aprovado."""
    nome, email = nome.strip(), email.strip().lower()
    erro = validar_nome(nome) or validar_email(email) or validar_senha(senha)
    if erro:
        raise click.ClickException(erro)
    if Usuario.query.filter_by(email=email).first():
        raise click.ClickException('Já existe um usuário com este e-mail.')
    admin = Usuario(nome=nome, email=email, tipo='Admin', aprovado=True)
    admin.set_password(senha)
    db.session.add(admin)
    db.session.commit()
    click.echo(f'Administrador {email} criado.')


@click.command('popular-demo')
def popular_demo():
    """Cria usuários e chaves de exemplo (só com FLASK_DEBUG=1)."""
    if not current_app.debug:
        raise click.ClickException('Disponível apenas em desenvolvimento (FLASK_DEBUG=1).')

    for nome, email, tipo in (
        ('Administrador Demo', 'admin@exemplo.com', 'Admin'),
        ('João Silva', 'joao@exemplo.com', 'Comum'),
    ):
        if Usuario.query.filter_by(email=email).first():
            click.echo(f'{email}: já existe')
            continue
        senha = gerar_senha_temporaria()
        usuario = Usuario(nome=nome, email=email, tipo=tipo, aprovado=True)
        usuario.set_password(senha)
        db.session.add(usuario)
        click.echo(f'{email}: senha {senha}')

    if not Chave.query.first():
        db.session.add_all([
            Chave(nome='Sala 101', localizacao='Quadro A, gancho 1'),
            Chave(nome='Lab. de Informática', localizacao='Quadro A, gancho 2'),
            Chave(nome='Auditório', localizacao='Quadro B, gancho 1'),
        ])
    db.session.commit()
