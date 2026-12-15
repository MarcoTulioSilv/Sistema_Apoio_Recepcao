"""Escalas da enfermagem (DDS §7.1, §7.7; RF-401 a RF-406, RF-921): os turnos em cartões com rolagem própria, a
janela do paciente (mudar de escala, troca e extra), a alocação em lote de quem está sem escala, o histórico do
paciente e a ciência das presenças acrescentadas (DD-140). Na tela, a escala tem o nome do turno e dos dias,
"Primeiro turno (seg, qua, sex)"; o código fica no banco (DD-75). Quem não registra (recepção, administração,
visualizador) só consulta."""

from __future__ import annotations

import unicodedata
from collections.abc import Callable
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

from flask import Blueprint, abort, current_app, redirect, render_template, request, url_for
from werkzeug.wrappers import Response

from sar.modulo_01_acesso.contrato import PermissionGuard
from sar.modulo_03_operacao.contrato import DIAS_SEMANA, LIMITE_EXTRAS, Escala, PacienteNaEscala
from sar.nucleo.contexto import Contexto
from sar.nucleo.erros import NaoEncontrado, RegraViolada, RequerAutorizacao
from sar.web import contexto_atual
from sar.web.configuracao import ServicosWeb

bp = Blueprint("escalas", __name__)
GUARDA = PermissionGuard()
FUSO = ZoneInfo("America/Sao_Paulo")

MENSAGENS = {
    "INV-03": "O paciente não tem tratamento em andamento nessa data.",
    "INV-04": "O paciente não tem tratamento em andamento nessa data.",
    "INV-01": "Não é possível registrar nada depois do óbito.",
    "P-11": "A troca precisa ficar no mesmo mês. Registre ausência num mês e extra planejada no outro.",
    "troca.origem_fora_da_escala": "Nessa data o paciente não tem sessão na escala dele.",
    "troca.destino_na_propria_escala": "O destino é a própria escala do paciente: não é troca.",
    "troca.origem_repetida": "Já existe troca saindo dessa data.",
    "extra.na_propria_escala": "Essa é a própria escala do paciente: não é extra.",
    "extra.repetida": "Essa extra já está registrada.",
    "sessao.inexistente": "Não há sessão dessa escala nessa data.",
    "escala.inexistente": "Escala inexistente.",
    "paciente.inexistente": "Paciente não encontrado.",
    "motivo.longo": "O motivo pode ter até 300 caracteres.",
    "autorizacao.motivo_obrigatorio": "Informe o motivo do pedido.",
    "ciencia.ja_registrada": "A ciência dessa presença já foi registrada.",
    "ciencia.desnecessaria": "Essa presença não precisa de ciência.",
}
DIAS_TELA = tuple("sáb" if d == "sab" else d for d in DIAS_SEMANA)
AUTORIZACAO = "Alcança sessão já confirmada: precisa de autorização da administração. Informe o motivo e peça."


def _servicos() -> ServicosWeb:
    servicos: ServicosWeb = current_app.config["SAR_SERVICOS"]
    return servicos


def _hoje(contexto: Contexto) -> date:
    return contexto.instante.astimezone(FUSO).date()


def _data(campo: str, padrao: date | None = None) -> date | None:
    texto = (request.form.get(campo) or request.args.get(campo) or "").strip()
    if not texto:
        return padrao
    try:
        return date.fromisoformat(texto)
    except ValueError:
        return None


def _escala(campo: str) -> int | None:
    """ "" = sem alocação (RF-403)."""
    valor = request.form.get(campo, "")
    if valor == "":
        return None
    if not valor.isdigit():
        abort(400)
    return int(valor)


def _numero(campo: str) -> int:
    valor = request.form.get(campo, "")
    if not valor.isdigit():
        abort(400)
    return int(valor)


# ------------------------------------------------------------------ visão geral (RF-404, RF-405, RF-921, DD-140)
POR_PAGINA = 40  # nomes por página na lista de cada turno e na de quem está sem escala (rolagem infinita)
MAX_ACHADOS = 30  # na busca geral, que mostra os achados com o turno de cada um


@bp.app_template_filter("nome_escala")
def nome_escala(escala: Escala) -> str:
    """O nome da escala na interface: "Primeiro turno (seg, qua, sex)" (DD-75, DD-140). O código fica no banco."""
    dias = ", ".join(DIAS_TELA[d] for d in sorted(escala.dias))
    return f"{escala.rotulo} ({dias})"


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if not unicodedata.combining(c)).casefold()


def _filtrar(pacientes: list[PacienteNaEscala], termo: str) -> list[PacienteNaEscala]:
    """Pelo nome (sem acento nem caixa) ou pelo prontuário. O termo vem sempre no corpo (POST, DD-81)."""
    busca = _sem_acento(termo.strip())
    if not busca:
        return pacientes
    return [p for p in pacientes if busca in _sem_acento(p.nome) or busca in p.prontuario.casefold()]


def _deslocamento() -> int:
    valor = request.args.get("deslocamento", "0")
    if not valor.isdigit():
        abort(400)
    return int(valor)


def _pagina(pacientes: list[PacienteNaEscala], deslocamento: int) -> dict[str, Any]:
    fim = deslocamento + POR_PAGINA
    return {"pacientes": pacientes[deslocamento:fim], "proximo": fim, "tem_mais": fim < len(pacientes),
            "primeira": deslocamento == 0}  # fmt: skip


def _ordenadas(contexto: Contexto) -> list[Escala]:
    # As de segunda, quarta e sexta primeiro, cada grupo pelo turno, na ordem da grade (duas colunas).
    escalas = sorted(_servicos().escalas.escalas(contexto), key=lambda e: (e.turno, 0 not in e.dias))
    return escalas


def _janela(contexto: Contexto, paciente_id: int, data: date, **extra: Any) -> dict[str, Any]:
    """O que a janela do paciente mostra: a escala atual e os formulários de mudar, trocar e extra (DD-140)."""
    try:
        escala = _servicos().escalas.do_paciente(contexto, paciente_id, data)
    except NaoEncontrado:
        abort(404)
    extras_mes = sum(1 for x in escala.extras if (x.data.year, x.data.month) == (data.year, data.month))
    return {
        "p": escala, "escalas": _ordenadas(contexto), "data": data, "extras_mes": extras_mes,
        "limite_extras": LIMITE_EXTRAS, "registra": GUARDA.pode(contexto, "operacao.alocacao.registrar"),
        "ve_ficha": GUARDA.pode(contexto, "cadastro.paciente.ver_ficha"), **extra,
    }  # fmt: skip


def ha_sem_escala(distribuicao: list[PacienteNaEscala]) -> bool:
    """Se algum paciente em tratamento na data está sem escala (RF-403). Sem nenhum, a faixa "sem escala" não é
    renderizada: nem título, nem busca, nem "Mover para" (DD-140)."""
    return any(p.escala is None for p in distribuicao)


def _geral(contexto: Contexto, data: date, **extra: Any) -> str:
    """Os seis turnos em cartões de altura fixa, cada um com a primeira página de nomes; no alto, a ciência pendente e
    quem está sem escala, só quando houver. `aberto` reabre a janela de um paciente (erro ou pedido de autorização)."""
    servicos = _servicos()
    escalas = _ordenadas(contexto)
    distribuicao = servicos.escalas.distribuicao(contexto, data)
    por_escala: dict[int, list[PacienteNaEscala]] = {e.id: [] for e in escalas}
    sem: list[PacienteNaEscala] = []
    for p in distribuicao:
        (por_escala[p.escala.id] if p.escala else sem).append(p)
    aberto: int | None = extra.pop("aberto", None)
    janela = _janela(contexto, aberto, data, **extra.pop("na_janela", {})) if aberto else None
    escala_de = {p.paciente_id: p.escala for p in distribuicao}
    a_cientificar = (
        servicos.frequencia.presencas_sem_registro(contexto)
        if GUARDA.pode(contexto, "operacao.presenca.dar_ciencia")
        else None
    )
    return render_template(
        "escalas.html",
        data=data,
        escalas=escalas,
        cartoes=[(e, _pagina(por_escala[e.id], 0), len(por_escala[e.id])) for e in escalas],
        total=len(distribuicao),
        mostrar_sem=ha_sem_escala(distribuicao),
        sem=_pagina(sem, 0),
        total_sem=len(sem),
        lote=GUARDA.pode(contexto, "operacao.alocacao.registrar_em_lote"),
        registra=GUARDA.pode(contexto, "operacao.alocacao.registrar"),
        a_cientificar=a_cientificar,
        escala_de=escala_de,
        janela=janela,
        achados=extra.pop("achados", None),
        termo=extra.pop("termo", ""),
        **extra,
    )


@bp.get("/escalas")
def geral() -> str:
    contexto = contexto_atual()
    data = _data("data", _hoje(contexto)) or _hoje(contexto)
    paciente = request.args.get("paciente", "")
    aberto = int(paciente) if paciente.isdigit() else None
    return _geral(contexto, data, resultado=request.args.get("resultado"), aberto=aberto)


@bp.get("/escalas/turno/<int:escala_id>")
def turno(escala_id: int) -> str:
    """Fragmento do htmx: a próxima página de nomes de um turno, pedida quando o fim da lista aparece na rolagem."""
    contexto = contexto_atual()
    data = _data("data", _hoje(contexto)) or _hoje(contexto)
    deste = [p for p in _servicos().escalas.distribuicao(contexto, data) if p.escala and p.escala.id == escala_id]
    return render_template("_escala_nomes.html", data=data, escala_id=escala_id, **_pagina(deste, _deslocamento()))


@bp.post("/escalas/sem")
def sem_escala() -> str:
    """Fragmento do htmx: quem está sem escala, filtrado pela busca da faixa e paginado como os turnos."""
    contexto = contexto_atual()
    data = _data("data", _hoje(contexto)) or _hoje(contexto)
    sem = [p for p in _servicos().escalas.distribuicao(contexto, data) if p.escala is None]
    achados = _filtrar(sem, request.form.get("termo_sem", ""))
    return render_template(
        "_escala_sem.html", data=data, escalas=_ordenadas(contexto), total_sem=len(sem), filtrados=len(achados),
        lote=GUARDA.pode(contexto, "operacao.alocacao.registrar_em_lote"), **_pagina(achados, _deslocamento()),
    )  # fmt: skip


@bp.post("/escalas/buscar")
def buscar() -> str:
    """A busca geral: os achados com o turno de cada um, numa lista abaixo do campo. Sem script, a página inteira."""
    contexto = contexto_atual()
    data = _data("data", _hoje(contexto)) or _hoje(contexto)
    termo = request.form.get("termo", "").strip()
    achados = _filtrar(_servicos().escalas.distribuicao(contexto, data), termo) if termo else []
    if request.headers.get("HX-Request"):
        return render_template("_escala_achados.html", achados=achados[:MAX_ACHADOS], total=len(achados),
                               termo=termo, data=data)  # fmt: skip
    return _geral(contexto, data, achados=achados[:MAX_ACHADOS], termo=termo)


@bp.get("/escalas/pacientes/<int:paciente_id>/janela")
def janela(paciente_id: int) -> str:
    """Fragmento: o conteúdo da janela do paciente, que o escalas.js abre sobre a tela (DD-140)."""
    contexto = contexto_atual()
    data = _data("data", _hoje(contexto)) or _hoje(contexto)
    return render_template("_escala_janela.html", j=_janela(contexto, paciente_id, data))


@bp.post("/escalas/lote")
def lote() -> Response | str:
    """Os marcados na faixa "sem escala" (ou um só, pela escolha da linha) vão juntos para a mesma escala, numa
    transação (RF-405)."""
    contexto = contexto_atual()
    hoje = _hoje(contexto)
    inicio = _data("inicio")
    ids = request.form.getlist("paciente_id")
    if not all(i.isdigit() for i in ids):
        abort(400)
    escala = _escala("escala_id")
    if inicio is None:
        return _geral(contexto, hoje, erro="Informe a data a partir da qual a escala vale.")
    if not ids or escala is None:
        return _geral(contexto, inicio, erro="Marque os pacientes e escolha a escala.")
    pacientes = sorted({int(i) for i in ids})
    try:
        _servicos().escalas.alocar_em_lote(contexto, [(pid, escala) for pid in pacientes], inicio)
    except RegraViolada as erro:
        nome = next((p.nome for p in _servicos().escalas.distribuicao(contexto, inicio)
                     if p.paciente_id == erro.detalhe.get("paciente_id")), None)  # fmt: skip
        mensagem = MENSAGENS.get(erro.codigo, "Não foi possível alocar.") + (f" ({nome})" if nome else "")
        return _geral(contexto, inicio, erro=mensagem + " Nada foi gravado.")
    except RequerAutorizacao:
        texto = "Alguma alocação alcança sessão já confirmada, e nada foi gravado. Faça essa pela janela do paciente, "
        return _geral(contexto, inicio, erro=texto + "que permite pedir autorização.")
    quantidade = f"{len(pacientes)} {'alocação registrada' if len(pacientes) == 1 else 'alocações registradas'}"
    return redirect(url_for("escalas.geral", data=inicio.isoformat(), resultado=quantidade))


@bp.post("/escalas/ciencia")
def ciencia() -> Response | str:
    contexto = contexto_atual()
    try:
        _servicos().frequencia.dar_ciencia(contexto, _numero("presenca_id"))
    except RegraViolada as erro:
        return _geral(contexto, _hoje(contexto), erro=MENSAGENS.get(erro.codigo, "Não foi possível registrar."))
    except NaoEncontrado:
        abort(404)
    return redirect(url_for("escalas.geral", resultado="Ciência registrada."))


# ------------------------------------------------------------------ escala de um paciente (RF-402, RF-503, RF-504)
def _paciente(contexto: Contexto, paciente_id: int, **extra: Any) -> str:
    servicos = _servicos()
    try:
        escala = servicos.escalas.do_paciente(contexto, paciente_id, _hoje(contexto))
    except NaoEncontrado:
        abort(404)
    return render_template(
        "escalas_paciente.html", p=escala, escalas=servicos.escalas.escalas(contexto), hoje=_hoje(contexto),
        registra=GUARDA.pode(contexto, "operacao.alocacao.registrar"), **extra,
    )  # fmt: skip


@bp.get("/escalas/pacientes/<int:paciente_id>")
def paciente(paciente_id: int) -> str:
    return _paciente(contexto_atual(), paciente_id, resultado=request.args.get("resultado"))


def _da_janela() -> bool:
    """O formulário veio da janela do paciente na visão geral, e não da página do histórico (DD-140)."""
    return request.form.get("voltar") == "geral"


def _registrar(
    paciente_id: int, acao: Callable[[Contexto], object], feito: str, pedido: dict[str, Any]
) -> Response | str:
    """Executa; RegraViolada vira mensagem e RequerAutorizacao abre o pedido com motivo, com os mesmos dados. Vindo da
    janela, o resultado volta à visão geral e o erro reabre a janela com a mensagem."""
    contexto = contexto_atual()
    janela = _da_janela()
    data = _data("data_tela", _hoje(contexto)) or _hoje(contexto)
    try:
        acao(contexto)
    except RegraViolada as erro:
        mensagem = MENSAGENS.get(erro.codigo, "Não foi possível registrar.")
        if janela:
            return _geral(contexto, data, aberto=paciente_id, na_janela={"erro_janela": mensagem})
        return _paciente(contexto, paciente_id, erro=mensagem)
    except RequerAutorizacao as erro:
        if janela:
            na_janela = {"erro_janela": AUTORIZACAO, "pedido": {"tipo": erro.tipo, **pedido}}
            return _geral(contexto, data, aberto=paciente_id, na_janela=na_janela)
        return _paciente(contexto, paciente_id, erro=AUTORIZACAO, pedido={"tipo": erro.tipo, **pedido})
    except NaoEncontrado:
        abort(404)
    if janela:
        return redirect(url_for("escalas.geral", data=data.isoformat(), resultado=feito))
    return redirect(url_for("escalas.paciente", paciente_id=paciente_id, resultado=feito))


def _erro_de_campo(paciente_id: int, mensagem: str) -> str:
    contexto = contexto_atual()
    if _da_janela():
        data = _data("data_tela", _hoje(contexto)) or _hoje(contexto)
        return _geral(contexto, data, aberto=paciente_id, na_janela={"erro_janela": mensagem})
    return _paciente(contexto, paciente_id, erro=mensagem)


@bp.post("/escalas/pacientes/<int:paciente_id>/alocar")
def alocar(paciente_id: int) -> Response | str:
    inicio, escala = _data("inicio"), _escala("escala_id")
    if inicio is None:
        return _erro_de_campo(paciente_id, "Informe a data a partir da qual a escala vale.")
    pedido = {"acao": "alocar", "escala_id": "" if escala is None else str(escala), "inicio": inicio.isoformat()}
    return _registrar(
        paciente_id,
        lambda c: _servicos().escalas.alocar(c, paciente_id, escala, inicio),
        "Alocação registrada.",
        pedido,
    )


@bp.post("/escalas/pacientes/<int:paciente_id>/troca")
def troca(paciente_id: int) -> Response | str:
    origem, destino = _data("origem"), _data("destino")
    if origem is None or destino is None:
        return _erro_de_campo(paciente_id, "Informe as datas de origem e de destino.")
    escala = _numero("escala_destino_id")
    return _registrar(
        paciente_id, lambda c: _servicos().escalas.registrar_troca(c, paciente_id, origem, destino, escala),
        "Troca registrada. A declaração de troca de turno fica pendente para a recepção.", {},
    )  # fmt: skip


@bp.post("/escalas/pacientes/<int:paciente_id>/troca/<int:troca_id>/cancelar")
def cancelar_troca(paciente_id: int, troca_id: int) -> Response | str:
    pedido = {"acao": "cancelar_troca", "troca_id": str(troca_id)}
    return _registrar(
        paciente_id, lambda c: _servicos().escalas.cancelar_troca(c, troca_id), "Troca cancelada.", pedido
    )


@bp.post("/escalas/pacientes/<int:paciente_id>/extra")
def extra(paciente_id: int) -> Response | str:
    data = _data("data")
    if data is None:
        return _erro_de_campo(paciente_id, "Informe a data da extra.")
    escala = _numero("escala_id")
    return _registrar(
        paciente_id, lambda c: _servicos().escalas.registrar_extra(c, paciente_id, data, escala),
        "Extra planejada registrada. O termo de diálise extra do mês fica pendente para a recepção.", {},
    )  # fmt: skip


@bp.post("/escalas/pacientes/<int:paciente_id>/extra/<int:extra_id>/cancelar")
def cancelar_extra(paciente_id: int, extra_id: int) -> Response | str:
    return _registrar(paciente_id, lambda c: _servicos().escalas.cancelar_extra(c, extra_id), "Extra cancelada.", {})


@bp.post("/escalas/pacientes/<int:paciente_id>/pedir")
def pedir(paciente_id: int) -> Response | str:
    """Pedido à administração, com motivo, do que alcançou sessão confirmada (DEC-42)."""
    contexto = contexto_atual()
    motivo = request.form.get("motivo", "")
    escalas = _servicos().escalas
    acao = request.form.get("acao")
    try:
        if acao == "alocar":
            inicio = _data("inicio")
            if inicio is None:
                abort(400)
            escalas.solicitar_alocacao_retroativa(contexto, paciente_id, _escala("escala_id"), inicio, motivo)
        elif acao == "cancelar_troca":
            escalas.solicitar_cancelamento_troca(contexto, _numero("troca_id"), motivo)
        else:
            abort(400)
    except RegraViolada as erro:
        mensagem = MENSAGENS.get(erro.codigo, "Não foi possível pedir.")
        if _da_janela():
            data = _data("data_tela", _hoje(contexto)) or _hoje(contexto)
            return _geral(contexto, data, aberto=paciente_id, na_janela={"erro_janela": mensagem})
        return _paciente(contexto, paciente_id, erro=mensagem)
    except NaoEncontrado:
        abort(404)
    feito = "Pedido enviado à administração."
    if _da_janela():
        data = _data("data_tela", _hoje(contexto)) or _hoje(contexto)
        return redirect(url_for("escalas.geral", data=data.isoformat(), resultado=feito))
    return redirect(url_for("escalas.paciente", paciente_id=paciente_id, resultado=feito))
