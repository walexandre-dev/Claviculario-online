from flask import Flask, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, logout_user
from flask_wtf.csrf import CSRFError
from werkzeug.middleware.proxy_fix import ProxyFix

from app.extensions import csrf, db, limiter, login_manager, migrate
from app.utils.tempo import agora_utc, formatar_local
from config import Config

ENDPOINTS_SEM_SESSAO = {'auth.login', 'auth.registrar', 'static', 'healthz'}
ENDPOINTS_COM_SENHA_TEMPORARIA = {'auth.alterar_senha', 'auth.logout'}


def create_app(config_class=Config):
    app = Flask(__name__, template_folder='../templates')
    app.config.from_object(config_class)

    if not app.config.get('SECRET_KEY'):
        raise RuntimeError(
            'SECRET_KEY não definida. Copie .env.example para .env e defina '
            'uma chave forte, ou exporte a variável de ambiente SECRET_KEY. '
            '(Em desenvolvimento, defina FLASK_DEBUG=1 para usar uma chave '
            'padrão.)'
        )

    proxies = app.config['TRUSTED_PROXIES']
    if proxies:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=proxies, x_proto=proxies, x_host=proxies)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)

    from app.admin import bp as admin_bp
    from app.auth import bp as auth_bp
    from app.chaves import bp as chaves_bp
    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(admin_bp, url_prefix='/admin')
    app.register_blueprint(chaves_bp)

    from app.cli import registrar_comandos
    registrar_comandos(app)

    app.add_template_filter(formatar_local, 'local')

    _registrar_sessao(app)
    _registrar_erros(app)

    @app.route('/')
    def root():
        return redirect(url_for('chaves.index'))

    @app.route('/healthz')
    @limiter.exempt
    def healthz():
        db.session.execute(db.text('SELECT 1'))
        return {'status': 'ok'}

    @app.after_request
    def cabecalhos_seguranca(resposta):
        resposta.headers.setdefault('X-Content-Type-Options', 'nosniff')
        resposta.headers.setdefault('X-Frame-Options', 'DENY')
        resposta.headers.setdefault('Referrer-Policy', 'same-origin')
        return resposta

    return app


def _registrar_sessao(app):
    from app.models import SessaoAtiva, Usuario

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(Usuario, int(user_id))

    @app.before_request
    def verificar_sessao():
        if request.endpoint in ENDPOINTS_SEM_SESSAO or not current_user.is_authenticated:
            return None

        sessao = SessaoAtiva.query.filter_by(
            token_sessao=session.get('auth_token'), usuario_id=current_user.id
        ).first()
        if not sessao or sessao.is_expired:
            logout_user()
            session.pop('auth_token', None)
            return None

        # Granularidade de 60s para não gravar no banco a cada requisição.
        agora = agora_utc()
        if not sessao.ultimo_acesso or (agora - sessao.ultimo_acesso).total_seconds() > 60:
            sessao.ultimo_acesso = agora
            db.session.commit()

        if current_user.trocar_senha and request.endpoint not in ENDPOINTS_COM_SENHA_TEMPORARIA:
            flash('Defina uma nova senha para continuar.', 'warning')
            return redirect(url_for('auth.alterar_senha'))
        return None


def _registrar_erros(app):
    def pagina(codigo, titulo, mensagem):
        return render_template('erro.html', codigo=codigo, titulo=titulo, mensagem=mensagem), codigo

    @app.errorhandler(CSRFError)
    def csrf_expirado(_erro):
        return pagina(400, 'Formulário expirado', 'Volte, recarregue a página e tente de novo.')

    @app.errorhandler(404)
    def nao_encontrado(_erro):
        return pagina(404, 'Página não encontrada', 'O endereço não existe ou o item foi removido.')

    @app.errorhandler(429)
    def muitas_tentativas(_erro):
        return pagina(429, 'Muitas tentativas', 'Aguarde alguns minutos antes de tentar novamente.')

    @app.errorhandler(500)
    def erro_interno(_erro):
        db.session.rollback()
        return pagina(500, 'Erro interno', 'Algo falhou do nosso lado. Tente novamente em instantes.')
