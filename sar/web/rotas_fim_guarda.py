"""Cadastros ao fim da guarda (DDS §6.10, DD-120): a administração vê os vencidos e aprova a eliminação; o job a
executa à noite. É o destino da pendência 21."""

from __future__ import annotations

from typing import Any

from flask import Blueprint, current_app, redirect, render_template, request, url_for
from werkzeug.wrappers import Response

from sar.modulo_02_cadastro.contrato import TipoEvento
from sar.nucleo.contexto import Contexto
from sar.nucleo.erros import RegraViolada
from sar.web import contexto_atual
from sar.web.configuracao import ServicosWeb

bp = Blueprint("fim_guarda", __name__, url_prefix="/pacientes/fim-da-guarda")

ORIGENS = {
    TipoEvento.OBITO: "óbito", TipoEvento.ALTA: "alta", TipoEvento.TRANSFERENCIA: "transferência",
    TipoEvento.TRANSPLANTE: "transplante", TipoEvento.DESISTENCIA: "desistência",
}  # fmt: skip
ERROS = {
    "eliminacao.nao_vencido": "Algum dos selecionados não está mais com a guarda vencida. Nada foi aprovado.",
}


def _servicos() -> ServicosWeb:
    servicos: ServicosWeb = current_app.config["SAR_SERVICOS"]
    return servicos


def _pagina(contexto: Contexto, **dados: Any) -> str:
    vencidos = _servicos().eliminacao.vencidos(contexto)
    return render_template("fim_guarda.html", vencidos=vencidos, origens=ORIGENS,
                           a_aprovar=any(v.aprovada_em is None for v in vencidos), **dados)  # fmt: skip


@bp.get("")
def lista() -> str:
    aprovados = request.args.get("aprovados", "")
    resultado = (
        f"Eliminação aprovada: {aprovados} cadastro(s). Os dados saem na próxima execução da rotina diária."
        if aprovados.isdigit() else None
    )  # fmt: skip
    return _pagina(contexto_atual(), resultado=resultado)


@bp.post("/aprovar")
def aprovar() -> Response | str:
    contexto = contexto_atual()
    ids = [int(v) for v in request.form.getlist("paciente") if v.isdigit()]
    if not ids:
        return _pagina(contexto, erro="Selecione ao menos um cadastro para aprovar.")
    try:
        aprovados = _servicos().eliminacao.aprovar(contexto, ids)
    except RegraViolada as erro:
        return _pagina(contexto, erro=ERROS.get(erro.codigo, "Não foi possível aprovar."))
    return redirect(url_for("fim_guarda.lista", aprovados=aprovados))
