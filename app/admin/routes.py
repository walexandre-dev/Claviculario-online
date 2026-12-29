from flask import flash, make_response, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.admin import bp
from app.extensions import db
from app.models import Movimentacao, SessaoAtiva, Usuario
from app.utils.seguranca import (
    TIPOS_USUARIO,
    admin_required,
    gerar_senha_temporaria,
    validar_email,
    validar_nome,
    validar_senha,
)

# ─── Painel de Usuários ───────────────────────────────────────────────────

@bp.route('/usuarios')
@login_required
@admin_required
def usuarios():
    pendentes = Usuario.query.filter_by(aprovado=False, is_banned=False)\
        .order_by(Usuario.criado_em.asc()).all()
    ativos = Usuario.query.filter_by(aprovado=True, is_banned=False)\
        .order_by(Usuario.criado_em.desc()).all()
    banidos = Usuario.query.filter_by(is_banned=True)\
        .order_by(Usuario.criado_em.desc()).all()

    return render_template(
        'admin/usuarios.html',
        pendentes=pendentes,
        ativos=ativos,
        banidos=banidos
    )


@bp.route('/usuarios/aprovar/<int:user_id>', methods=['POST'])
@login_required
@admin_required
def aprovar_usuario(user_id):
    user = db.session.get(Usuario, user_id)
    if not user:
        flash('Usuário não encontrado.', 'danger')
        return redirect(url_for('admin.usuarios'))
    user.aprovado = True
    user.is_banned = False
    db.session.commit()
    flash(f'Usuário "{user.nome}" aprovado com sucesso! ✅', 'success')
    return redirect(url_for('admin.usuarios'))


@bp.route('/usuarios/rejeitar/<int:user_id>', methods=['POST'])
@login_required
@admin_required
def rejeitar_usuario(user_id):
    user = db.session.get(Usuario, user_id)
    if not user:
        flash('Usuário não encontrado.', 'danger')
        return redirect(url_for('admin.usuarios'))
    if user.aprovado:
        flash('Um usuário ativo precisa ser banido antes de ser excluído.', 'danger')
        return redirect(url_for('admin.usuarios'))
    if Movimentacao.query.filter_by(usuario_id=user.id, data_devolucao=None).first():
        flash(f'"{user.nome}" ainda está com uma chave. Registre a devolução antes de excluir.', 'danger')
        return redirect(url_for('admin.usuarios'))
    db.session.delete(user)
    db.session.commit()
    flash(f'Cadastro de "{user.nome}" rejeitado e removido.', 'warning')
    return redirect(url_for('admin.usuarios'))


@bp.route('/usuarios/banir/<int:user_id>', methods=['POST'])
@login_required
@admin_required
def banir_usuario(user_id):
    user = db.session.get(Usuario, user_id)
    if not user:
        flash('Usuário não encontrado.', 'danger')
        return redirect(url_for('admin.usuarios'))
    if user.id == current_user.id:
        flash('Você não pode banir a si mesmo.', 'danger')
        return redirect(url_for('admin.usuarios'))
    user.aprovado = False
    user.is_banned = True
    # Revogar todas as sessões
    SessaoAtiva.query.filter_by(usuario_id=user.id).delete()
    db.session.commit()
    flash(f'Usuário "{user.nome}" banido e desconectado. 🚫', 'warning')
    return redirect(url_for('admin.usuarios'))


@bp.route('/usuarios/desbanir/<int:user_id>', methods=['POST'])
@login_required
@admin_required
def desbanir_usuario(user_id):
    user = db.session.get(Usuario, user_id)
    if not user:
        flash('Usuário não encontrado.', 'danger')
        return redirect(url_for('admin.usuarios'))
    user.is_banned = False
    user.aprovado = False  # Volta para pendente — admin reaprova
    db.session.commit()
    flash(f'Usuário "{user.nome}" desbanido. Precisa ser reaprovado.', 'info')
    return redirect(url_for('admin.usuarios'))


# ─── Cadastro de Usuário pelo Admin ───────────────────────────────────────

@bp.route('/usuarios/novo', methods=['GET', 'POST'])
@login_required
@admin_required
def novo_usuario():
    if request.method == 'POST':
        nome  = request.form.get('nome', '').strip()
        email = request.form.get('email', '').strip().lower()
        senha = request.form.get('senha', '')
        tipo  = request.form.get('tipo', 'Comum')

        erro = validar_nome(nome) or validar_email(email) or validar_senha(senha)
        if not erro and tipo not in TIPOS_USUARIO:
            erro = 'Nível de permissão inválido.'
        if not erro and Usuario.query.filter_by(email=email).first():
            erro = 'Já existe um usuário com este e-mail.'
        if erro:
            flash(erro, 'danger')
            return render_template('admin/cadastro_usuario.html', nome=nome, email=email)

        novo = Usuario(nome=nome, email=email, tipo=tipo, aprovado=True, trocar_senha=True)
        novo.set_password(senha)
        db.session.add(novo)
        db.session.commit()
        flash(f'Usuário "{nome}" cadastrado e aprovado com sucesso!', 'success')
        return redirect(url_for('admin.usuarios'))

    return render_template('admin/cadastro_usuario.html')


@bp.route('/usuarios/redefinir-senha/<int:user_id>', methods=['POST'])
@login_required
@admin_required
def redefinir_senha(user_id):
    user = db.get_or_404(Usuario, user_id)
    if user.id == current_user.id:
        flash('Use "Alterar senha" para trocar a sua própria senha.', 'info')
        return redirect(url_for('auth.alterar_senha'))

    senha = gerar_senha_temporaria()
    user.set_password(senha)
    user.trocar_senha = True
    SessaoAtiva.query.filter_by(usuario_id=user.id).delete()
    db.session.commit()

    # Exibida só nesta resposta; num flash ela iria parar no cookie de sessão.
    resposta = make_response(render_template('admin/senha_redefinida.html', user=user, senha=senha))
    resposta.headers['Cache-Control'] = 'no-store'
    return resposta
