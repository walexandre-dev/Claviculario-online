import secrets

from flask import current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.auth import bp
from app.extensions import db, limiter
from app.models import SessaoAtiva, Usuario
from app.utils.seguranca import active_required, destino_seguro, validar_email, validar_nome, validar_senha
from app.utils.tempo import agora_utc

# ─── Helpers ───────────────────────────────────────────────────────────────


def _chave_limite_login():
    return f"{request.remote_addr}:{request.form.get('email', '').strip().lower()[:100]}"


def _get_dispositivo():
    ua = request.user_agent
    browser = ua.browser or 'Navegador desconhecido'
    platform = ua.platform or 'Plataforma desconhecida'
    browser = browser.capitalize()
    platform = platform.capitalize()
    return f'{browser} em {platform}'


def _criar_sessao(usuario):
    """Cria um token de sessão, salva no DB e na sessão Flask."""
    token = secrets.token_hex(32)
    sessao = SessaoAtiva(
        usuario_id=usuario.id,
        token_sessao=token,
        ip_address=request.remote_addr,
        dispositivo=_get_dispositivo(),
        criado_em=agora_utc(),
        ultimo_acesso=agora_utc()
    )
    db.session.add(sessao)

    # Limpar sessões expiradas do usuário
    _limpar_sessoes_expiradas(usuario.id)

    # Limitar número máximo de sessões, removendo as mais antigas
    max_sessoes = current_app.config['MAX_SESSOES_POR_USUARIO']
    sessoes = SessaoAtiva.query.filter_by(usuario_id=usuario.id)\
        .order_by(SessaoAtiva.ultimo_acesso.desc(), SessaoAtiva.id.desc()).all()
    for antiga in sessoes[max_sessoes:]:
        db.session.delete(antiga)

    db.session.commit()
    session['auth_token'] = token
    session.permanent = True
    return token


def _limpar_sessoes_expiradas(usuario_id):
    SessaoAtiva.query.filter(
        SessaoAtiva.usuario_id == usuario_id,
        SessaoAtiva.expira_em < agora_utc()
    ).delete()


# ─── Rotas ────────────────────────────────────────────────────────────────

@bp.route('/login', methods=['GET', 'POST'])
# Por IP + e-mail: um local inteiro costuma sair pela mesma rede (NAT), então um
# teto baixo só por IP bloquearia colegas de quem errou a senha.
@limiter.limit('10 per minute', key_func=_chave_limite_login, methods=['POST'])
@limiter.limit('60 per minute', methods=['POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('chaves.index'))

    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        senha = request.form.get('senha', '')

        user = Usuario.query.filter_by(email=email).first()

        if not user or not user.check_password(senha):
            flash('E-mail ou senha incorretos. Tente novamente.', 'danger')
            return render_template('auth/login.html')

        if user.is_banned:
            flash('Sua conta foi banida. Entre em contato com o administrador.', 'danger')
            return render_template('auth/login.html')

        # Login bem-sucedido — mesmo sem aprovação (redireciona para aguardando)
        login_user(user)
        _criar_sessao(user)

        if not user.aprovado:
            return redirect(url_for('auth.aguardando_aprovacao'))

        flash(f'Bem-vindo de volta, {user.nome.split()[0]}! 👋', 'success')
        return redirect(destino_seguro(request.args.get('next')) or url_for('chaves.index'))

    return render_template('auth/login.html')


@bp.route('/logout')
@login_required
def logout():
    # Revogar apenas este token
    token = session.get('auth_token')
    if token:
        sessao = SessaoAtiva.query.filter_by(token_sessao=token).first()
        if sessao:
            db.session.delete(sessao)
            db.session.commit()
    session.pop('auth_token', None)
    logout_user()
    flash('Sessão encerrada com segurança. Até logo! 🔒', 'info')
    return redirect(url_for('auth.login'))


@bp.route('/registrar', methods=['GET', 'POST'])
@limiter.limit('30 per hour', methods=['POST'])
def registrar():
    if current_user.is_authenticated:
        return redirect(url_for('chaves.index'))

    if request.method == 'POST':
        nome  = request.form.get('nome', '').strip()
        email = request.form.get('email', '').strip().lower()
        senha = request.form.get('senha', '')
        conf  = request.form.get('confirmar_senha', '')

        erros = [e for e in (validar_nome(nome), validar_email(email), validar_senha(senha)) if e]

        if Usuario.query.filter_by(email=email).first():
            erros.append('Este e-mail já está cadastrado.')

        if senha != conf:
            erros.append('As senhas não coincidem.')

        if erros:
            for e in erros:
                flash(e, 'danger')
            return render_template('auth/registrar.html',
                                   nome=nome, email=email)

        novo = Usuario(
            nome=nome,
            email=email,
            tipo='Comum',
            aprovado=False  # Aguarda aprovação do admin
        )
        novo.set_password(senha)
        db.session.add(novo)
        db.session.commit()

        flash('Cadastro realizado! Aguarde a aprovação do administrador.', 'success')
        return redirect(url_for('auth.login'))

    return render_template('auth/registrar.html')


@bp.route('/aguardando-aprovacao')
@login_required
def aguardando_aprovacao():
    if current_user.aprovado:
        return redirect(url_for('chaves.index'))
    return render_template('auth/aguardando_aprovacao.html')


@bp.route('/minhas-sessoes')
@login_required
@active_required
def minhas_sessoes():
    token_atual = session.get('auth_token')
    sessoes = SessaoAtiva.query.filter_by(usuario_id=current_user.id)\
        .order_by(SessaoAtiva.ultimo_acesso.desc()).all()

    return render_template(
        'auth/minhas_sessoes.html',
        sessoes=sessoes,
        token_atual=token_atual
    )


@bp.route('/revogar-sessao/<int:sessao_id>', methods=['POST'])
@login_required
def revogar_sessao(sessao_id):
    sessao = SessaoAtiva.query.get_or_404(sessao_id)

    # Garantir que o usuário só pode revogar as próprias sessões
    if sessao.usuario_id != current_user.id:
        flash('Acesso negado.', 'danger')
        return redirect(url_for('auth.minhas_sessoes'))

    token_atual = session.get('auth_token')
    if sessao.token_sessao == token_atual:
        flash('Você não pode revogar a sessão atual por aqui. Use "Sair".', 'warning')
        return redirect(url_for('auth.minhas_sessoes'))

    db.session.delete(sessao)
    db.session.commit()
    flash('Sessão revogada com sucesso.', 'success')
    return redirect(url_for('auth.minhas_sessoes'))


@bp.route('/revogar-todas-outras', methods=['POST'])
@login_required
def revogar_todas_outras():
    token_atual = session.get('auth_token')
    SessaoAtiva.query.filter(
        SessaoAtiva.usuario_id == current_user.id,
        SessaoAtiva.token_sessao != token_atual
    ).delete()
    db.session.commit()
    flash('Todos os outros dispositivos foram desconectados.', 'success')
    return redirect(url_for('auth.minhas_sessoes'))


@bp.route('/alterar-senha', methods=['GET', 'POST'])
@login_required
@limiter.limit('10 per minute', methods=['POST'])
def alterar_senha():
    if request.method == 'POST':
        nova = request.form.get('nova_senha', '')
        erro = None
        if not current_user.check_password(request.form.get('senha_atual', '')):
            erro = 'Senha atual incorreta.'
        elif nova != request.form.get('confirmar_senha', ''):
            erro = 'As senhas não coincidem.'
        elif current_user.check_password(nova):
            erro = 'A nova senha deve ser diferente da atual.'
        erro = erro or validar_senha(nova)

        if erro:
            flash(erro, 'danger')
        else:
            current_user.set_password(nova)
            current_user.trocar_senha = False
            SessaoAtiva.query.filter(
                SessaoAtiva.usuario_id == current_user.id,
                SessaoAtiva.token_sessao != session.get('auth_token')
            ).delete()
            db.session.commit()
            flash('Senha alterada. Os outros dispositivos foram desconectados.', 'success')
            return redirect(url_for('chaves.index'))
    return render_template('auth/alterar_senha.html')
