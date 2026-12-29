"""Datas são gravadas em UTC (sem tzinfo) e convertidas só na exibição e nos filtros."""
from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

from flask import current_app


def _fuso():
    return ZoneInfo(current_app.config['APP_TIMEZONE'])


def agora_utc():
    return datetime.now(UTC).replace(tzinfo=None)


def para_local(valor):
    return valor.replace(tzinfo=UTC).astimezone(_fuso())


def local_para_utc(valor):
    return valor.replace(tzinfo=_fuso()).astimezone(UTC).replace(tzinfo=None)


def inicio_do_dia_utc(dia: date):
    return local_para_utc(datetime.combine(dia, time.min))


def formatar_local(valor, formato='%d/%m/%Y %H:%M'):
    return para_local(valor).strftime(formato) if valor else '—'
