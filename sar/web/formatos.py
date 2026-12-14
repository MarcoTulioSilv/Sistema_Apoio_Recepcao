"""Formatos de tela de telefone, CEP e instante. Só apresentação: o serviço e o banco guardam os dígitos e o UTC
(DDS §6.4)."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

FUSO = ZoneInfo("America/Sao_Paulo")


def _digitos(valor: str | None) -> str:
    return "".join(c for c in (valor or "") if c.isdigit())


def telefone(numero: str | None) -> str:
    """Celular 99999-0001 (5-4); fixo 3631-0002 (4-4). Outro tamanho volta como veio, para a pessoa ver e corrigir."""
    d = _digitos(numero)
    if len(d) == 9:
        return f"{d[:5]}-{d[5:]}"
    if len(d) == 8:
        return f"{d[:4]}-{d[4:]}"
    return numero or ""


def cep(valor: str | None) -> str:
    """75800-000 (5-3)."""
    d = _digitos(valor)
    return f"{d[:5]}-{d[5:]}" if len(d) == 8 else (valor or "")


def data_hora(instante: datetime | None) -> str:
    """13/10/2026 10:05, na hora da clínica; o serviço entrega em UTC."""
    if instante is None:
        return ""
    return instante.astimezone(FUSO).strftime("%d/%m/%Y %H:%M")


DIAS_DA_SEMANA = ("Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo")


def relogio(instante: datetime) -> tuple[str, str]:
    """A data e a hora da barra superior, na hora da clínica: a forma longa ("Quinta, 10/12/2026, 10:05") e a curta
    ("10/12, 10:05"), para a tela estreita (DD-127). O menu.js as mantém em dia a cada minuto."""
    local = instante.astimezone(FUSO)
    return (
        f"{DIAS_DA_SEMANA[local.weekday()]}, {local.strftime('%d/%m/%Y, %H:%M')}",
        local.strftime("%d/%m, %H:%M"),
    )


DIAS_CURTOS = ("SEG", "TER", "QUA", "QUI", "SEX", "SÁB", "DOM")


def dia_semana(dia: date) -> str:
    """O dia da semana abreviado, junto das datas da tela inicial: "16/10 (SEX)" (DD-132)."""
    return DIAS_CURTOS[dia.weekday()]


def iniciais(nome: str) -> str:
    """As iniciais do botão do usuário na barra (DD-127): a primeira e a última palavra, sem partículas."""
    partes = [p for p in nome.split() if p.lower() not in {"da", "das", "de", "do", "dos", "e"}]
    if not partes:
        return ""
    return (partes[0][0] + (partes[-1][0] if len(partes) > 1 else "")).upper()
