from datetime import date, timedelta

from flask import current_app, flash, make_response, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func
from sqlalchemy.orm import joinedload

from app.chaves import bp, servico
from app.extensions import db
from app.models import Chave, Movimentacao
from app.utils.pdf import gerar_relatorio_pdf
from app.utils.seguranca import active_required, admin_required
from app.utils.tempo import inicio_do_dia_utc

PRAZOS_HORAS = {2: '2 horas', 4: '4 horas', 8: '8 horas', 24: '1 dia', 72: '3 dias', 168: '7 dias'}
HISTORICO_PADRAO = 50


def _chave_ativa_ou_404(chave_id):
    return Chave.query.filter_by(id=chave_id, ativa=True).first_or_404()


def _periodo():
    """Retorna (início, fim) do filtro ou None quando ausente ou inválido."""
    try:
        inicio = date.fromisoformat(request.args.get('data_inicio', ''))
        fim = date.fromisoformat(request.args.get('data_fim', ''))
        fim + timedelta(days=1)
    except (ValueError, OverflowError):
        return None
    return (inicio, fim) if inicio <= fim else None


def _consulta_historico(periodo):
    consulta = Movimentacao.query.options(joinedload(Movimentacao.chave)).order_by(
        Movimentacao.data_retirada.desc(), Movimentacao.id.desc()
    )
    if periodo:
        inicio, fim = periodo
        consulta = consulta.filter(
            Movimentacao.data_retirada >= inicio_do_dia_utc(inicio),
            Movimentacao.data_retirada < inicio_do_dia_utc(fim + timedelta(days=1)),
        )
    return consulta


@bp.route('/painel')
@login_required
@active_required
def index():
    periodo = _periodo()
    filtrou = bool(request.args.get('data_inicio') or request.args.get('data_fim'))
    if filtrou and not periodo:
        flash('Período inválido: confira as datas de início e fim.', 'warning')

    consulta = _consulta_historico(periodo)
    abertas = Movimentacao.query.filter_by(data_devolucao=None).order_by(Movimentacao.id).all()

    return render_template(
        'chaves/index.html',
        chaves=Chave.query.filter_by(ativa=True).order_by(func.lower(Chave.nome)).all(),
        historico=consulta.all() if periodo else consulta.limit(HISTORICO_PADRAO).all(),
        abertas={m.chave_id: m for m in abertas},
        prazos=PRAZOS_HORAS,
        prazo_padrao=current_app.config['PRAZO_PADRAO_HORAS'],
        tab_ativa='historico' if filtrou else 'chaves',
    )


@bp.route('/retirar/<int:chave_id>', methods=['POST'])
@login_required
@active_required
def retirar(chave_id):
    nome = _chave_ativa_ou_404(chave_id).nome
    horas = request.form.get('horas', type=int, default=current_app.config['PRAZO_PADRAO_HORAS'])
    if horas not in PRAZOS_HORAS and horas != current_app.config['PRAZO_PADRAO_HORAS']:
        flash('Prazo de devolução inválido.', 'danger')
        return redirect(url_for('chaves.index'))
    try:
        servico.retirar(chave_id, current_user, horas)
        flash(f'Chave "{nome}" retirada com sucesso!', 'success')
    except servico.TransicaoInvalida:
        flash(f'A chave "{nome}" não está mais disponível.', 'danger')
    return redirect(url_for('chaves.index'))


@bp.route('/devolver/<int:chave_id>', methods=['POST'])
@login_required
@active_required
def devolver(chave_id):
    nome = _chave_ativa_ou_404(chave_id).nome
    if not current_user.is_admin:
        aberta = servico.movimentacao_aberta(chave_id)
        if not aberta or aberta.usuario_id != current_user.id:
            flash('Só quem retirou a chave ou um administrador pode devolvê-la.', 'danger')
            return redirect(url_for('chaves.index'))
    try:
        if current_user.is_admin:
            servico.receber(chave_id, current_user)
            flash(f'Devolução da chave "{nome}" confirmada.', 'success')
        else:
            servico.solicitar_devolucao(chave_id)
            flash('Devolução registrada. Aguardando confirmação do administrador.', 'warning')
    except servico.TransicaoInvalida:
        flash(f'A chave "{nome}" não está em uso.', 'warning')
    return redirect(url_for('chaves.index'))


@bp.route('/confirmar/<int:chave_id>', methods=['POST'])
@login_required
@admin_required
def confirmar(chave_id):
    nome = _chave_ativa_ou_404(chave_id).nome
    try:
        servico.receber(chave_id, current_user)
        flash(f'Chave "{nome}" confirmada como devolvida.', 'success')
    except servico.TransicaoInvalida:
        flash(f'A chave "{nome}" já foi devolvida.', 'warning')
    return redirect(url_for('chaves.index'))


@bp.route('/recusar/<int:chave_id>', methods=['POST'])
@login_required
@admin_required
def recusar(chave_id):
    nome = _chave_ativa_ou_404(chave_id).nome
    try:
        servico.recusar_devolucao(chave_id)
        flash(f'Devolução de "{nome}" recusada. A chave continua em uso.', 'warning')
    except servico.TransicaoInvalida:
        flash(f'Não há devolução pendente para "{nome}".', 'warning')
    return redirect(url_for('chaves.index'))


def _ler_formulario_chave(ignorar_id=None):
    nome = request.form.get('nome', '').strip()
    localizacao = request.form.get('localizacao', '').strip()
    erro = None
    if not nome:
        erro = 'O nome da chave é obrigatório.'
    elif len(nome) > Chave.NOME_MAX or len(localizacao) > Chave.LOCALIZACAO_MAX:
        erro = f'Limites: {Chave.NOME_MAX} caracteres no nome e {Chave.LOCALIZACAO_MAX} na localização.'
    else:
        duplicada = Chave.query.filter(func.lower(Chave.nome) == nome.lower(), Chave.ativa.is_(True))
        if ignorar_id:
            duplicada = duplicada.filter(Chave.id != ignorar_id)
        if duplicada.first():
            erro = f'Já existe uma chave ativa chamada "{nome}".'
    return nome, localizacao, erro


@bp.route('/chaves/nova', methods=['GET', 'POST'])
@login_required
@admin_required
def nova_chave():
    nome = localizacao = ''
    if request.method == 'POST':
        nome, localizacao, erro = _ler_formulario_chave()
        if not erro:
            db.session.add(Chave(nome=nome, localizacao=localizacao or None))
            db.session.commit()
            flash(f'Chave "{nome}" cadastrada com sucesso!', 'success')
            return redirect(url_for('chaves.index'))
        flash(erro, 'warning')
    return render_template('chaves/cadastro_chave.html', editando=False, nome=nome, localizacao=localizacao)


@bp.route('/chaves/editar/<int:chave_id>', methods=['GET', 'POST'])
@login_required
@admin_required
def editar_chave(chave_id):
    chave = _chave_ativa_ou_404(chave_id)
    nome, localizacao = chave.nome, chave.localizacao or ''
    if request.method == 'POST':
        nome, localizacao, erro = _ler_formulario_chave(ignorar_id=chave_id)
        if not erro:
            chave.nome, chave.localizacao = nome, localizacao or None
            db.session.commit()
            flash(f'Chave "{nome}" atualizada.', 'success')
            return redirect(url_for('chaves.index'))
        flash(erro, 'warning')
    return render_template('chaves/cadastro_chave.html', editando=True, nome=nome, localizacao=localizacao)


@bp.route('/chaves/excluir/<int:chave_id>', methods=['POST'])
@login_required
@admin_required
def excluir_chave(chave_id):
    nome = _chave_ativa_ou_404(chave_id).nome
    try:
        servico.arquivar(chave_id)
        flash(f'Chave "{nome}" excluída. O histórico foi mantido.', 'success')
    except servico.TransicaoInvalida:
        flash('Não é possível excluir uma chave em uso ou pendente.', 'warning')
    return redirect(url_for('chaves.index'))


@bp.route('/exportar-pdf')
@login_required
@active_required
def exportar_pdf():
    periodo = _periodo()
    if not periodo and (request.args.get('data_inicio') or request.args.get('data_fim')):
        # Sem isto, um filtro inválido viraria um relatório completo sem aviso.
        flash('Período inválido: confira as datas de início e fim.', 'warning')
        return redirect(url_for('chaves.index'))

    texto = 'Histórico Completo'
    if periodo:
        texto = f'{periodo[0]:%d/%m/%Y} a {periodo[1]:%d/%m/%Y}'

    pdf_bytes, filename = gerar_relatorio_pdf(_consulta_historico(periodo).all(), texto)
    resposta = make_response(pdf_bytes)
    resposta.headers['Content-Type'] = 'application/pdf'
    resposta.headers['Content-Disposition'] = f'attachment; filename={filename}'
    return resposta
