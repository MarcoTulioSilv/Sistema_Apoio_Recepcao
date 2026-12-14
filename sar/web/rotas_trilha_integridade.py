"""Autorizações (§5.3), consulta da trilha (RNF-625) e integridade (RF-1011, DD-86)."""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Mapping
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

from flask import Blueprint, current_app, redirect, render_template, request, url_for
from werkzeug.wrappers import Response

from sar.modulo_01_acesso.contrato import (
    FORMATOS_TRILHA,
    LIMITE_EXPORTACAO_TRILHA,
    AvisoDiagnostico,
    Conferencia,
    FiltroConsulta,
    PermissionGuard,
    RegistroTrilha,
    UsuarioDaTrilha,
)
from sar.nucleo.contexto import Contexto, Perfil
from sar.nucleo.erros import RegraViolada
from sar.web import contexto_atual
from sar.web import trilha_textos as textos
from sar.web.configuracao import ServicosWeb
from sar.web.rotulos import PERFIS

GUARDA = PermissionGuard()
autorizacoes = Blueprint("autorizacoes", __name__, url_prefix="/autorizacoes")
trilha = Blueprint("trilha", __name__, url_prefix="/trilha")
integridade = Blueprint("integridade", __name__, url_prefix="/integridade")
FUSO = ZoneInfo("America/Sao_Paulo")
LIMITE_FINALIZADAS = 50

ESTADOS = {
    "pendente": "Pendente",
    "executada": "Executada",
    "invalidada": "Invalidada: o registro mudou desde o pedido",
    "recusada": "Negada",
    "cancelada": "Cancelada",
}
RESULTADOS = {
    "executada": "Solicitação aprovada e executada.",
    "invalidada": (
        "O registro mudou desde o pedido: a solicitação foi invalidada sem executar. "
        "Peça de novo, se ainda for preciso."
    ),
    "recusada": "Solicitação negada.",
    "cancelada": "Solicitação cancelada.",
}
ERROS = {
    "autorizacao.ja_decidida": "Esta solicitação já foi decidida.",
    "autorizacao.motivo_obrigatorio": ("Informe o motivo, com até 500 caracteres. Para negar, o motivo é obrigatório."),
    "autorizacao.motivo": "O motivo pode ter até 500 caracteres.",
    "aviso.explicacao_obrigatoria": "Informe a explicação recebida do TI.",
    "aviso.ja_encerrado": "Este aviso já foi encerrado.",
    "atividade.explicacao_obrigatoria": "Informe o que foi apurado sobre o alerta.",
    "atividade.ja_encerrado": "Este alerta já foi encerrado.",
    "ancora.codigo_invalido": "O código tem 16 caracteres, como 7F3A-91C2-4D0B-E58A.",
}
CONFERENCIAS = {
    Conferencia.CONFERE: ("resultado", "O código confere com a trilha atual."),
    Conferencia.NAO_CONFERE: (
        "erro",
        "O código NÃO confere: a trilha atual difere da que existia quando o documento saiu. Avise o TI.",
    ),
    Conferencia.SEM_REGISTRO: ("erro", "Não há mais registro nem âncora com esse número (a trilha guarda 5 anos)."),
}


def _servicos() -> ServicosWeb:
    servicos: ServicosWeb = current_app.config["SAR_SERVICOS"]
    return servicos


# ------------------------------------------------------------------ autorizações
def _pagina_autorizacoes(contexto: Contexto, **dados: Any) -> str:
    servicos = _servicos()
    decide = GUARDA.pode(contexto, "acesso.autorizacao.decidir")
    pede = GUARDA.pode(contexto, "acesso.autorizacao.solicitar")
    return render_template(
        "autorizacoes.html",
        pendentes=servicos.autorizacoes.pendentes(contexto) if decide else [],
        # Quem decide vê a fila e todas as finalizadas; quem pede, as suas pendentes e finalizadas.
        minhas=[s for s in servicos.autorizacoes.minhas(contexto) if s.estado == "pendente"]
        if pede and not decide
        else [],
        finalizadas=servicos.autorizacoes.finalizadas(contexto, LIMITE_FINALIZADAS) if decide or pede else [],
        limite_finalizadas=LIMITE_FINALIZADAS,
        decide=decide,
        estados=ESTADOS,
        fuso=FUSO,
        **dados,
    )


def _pagina_analise(contexto: Contexto, solicitacao_id: str, **dados: Any) -> str:
    """Tela de análise de um pedido: a justificativa e, para quem decide, aprovar ou reprovar com comentário."""
    solicitacao = _servicos().autorizacoes.detalhe(contexto, solicitacao_id)
    decide = GUARDA.pode(contexto, "acesso.autorizacao.decidir") and solicitacao.estado == "pendente"
    return render_template(
        "autorizacao.html", s=solicitacao, decide=decide, estados=ESTADOS, fuso=FUSO,
        propria=solicitacao.solicitante_id == contexto.usuario_id, **dados,
    )  # fmt: skip


@autorizacoes.get("")
def lista() -> str:
    return _pagina_autorizacoes(contexto_atual(), resultado=RESULTADOS.get(request.args.get("resultado", "")))


@autorizacoes.get("/<solicitacao_id>")
def analise(solicitacao_id: str) -> str:
    return _pagina_analise(contexto_atual(), solicitacao_id)


def _decidir(acao: str, solicitacao_id: str) -> Response | str:
    contexto = contexto_atual()
    servico = _servicos().autorizacoes
    motivo = request.form.get("motivo", "")
    try:
        if acao == "aprovar":
            estado = servico.aprovar(contexto, solicitacao_id, motivo or None)
        elif acao == "recusar":
            servico.recusar(contexto, solicitacao_id, motivo)
            estado = "recusada"
        else:
            servico.cancelar(contexto, solicitacao_id)
            estado = "cancelada"
    except RegraViolada as erro:
        decisao = "aprovar" if acao == "aprovar" else "negar"
        return _pagina_analise(
            contexto, solicitacao_id, erro=ERROS.get(erro.codigo, erro.codigo), comentario=motivo, decisao=decisao,
            confirmar=acao != "cancelar",
        )  # fmt: skip
    return redirect(url_for("autorizacoes.lista", resultado=estado))


@autorizacoes.post("/<solicitacao_id>/decidir")
def decidir(solicitacao_id: str) -> Response | str:
    """A decisão da tela de análise, em dois passos: a escolha (aprovar ou negar) e a confirmação, com o motivo.
    Com JavaScript, a confirmação é um diálogo na própria tela; sem ele, a tela volta com o diálogo aberto."""
    contexto = contexto_atual()
    decisao = request.form.get("decisao", "")
    if decisao not in ("aprovar", "negar"):
        return _pagina_analise(contexto, solicitacao_id, erro="Escolha aprovar ou negar antes de confirmar.")
    if request.form.get("confirmado") != "1":
        return _pagina_analise(
            contexto, solicitacao_id, decisao=decisao, confirmar=True, comentario=request.form.get("motivo", "")
        )
    return _decidir("aprovar" if decisao == "aprovar" else "recusar", solicitacao_id)


@autorizacoes.post("/<solicitacao_id>/aprovar")
def aprovar(solicitacao_id: str) -> Response | str:
    return _decidir("aprovar", solicitacao_id)


@autorizacoes.post("/<solicitacao_id>/recusar")
def recusar(solicitacao_id: str) -> Response | str:
    return _decidir("recusar", solicitacao_id)


@autorizacoes.post("/<solicitacao_id>/cancelar")
def cancelar(solicitacao_id: str) -> Response | str:
    return _decidir("cancelar", solicitacao_id)


# ------------------------------------------------------------------ trilha
# Os textos vêm de trilha_textos (RF-1012, DD-136): a tela, o CSV e o texto dizem o mesmo.
ROTULOS_DOWNLOAD = {"csv": "Baixar CSV (Excel)", "txt": "Baixar TXT (texto)", "json": "Baixar JSON (técnico)"}
CAMPOS_FILTRO = ("de", "ate", "operacao", "usuario_id", "entidade", "entidade_id")
ERROS_TRILHA = {
    "auditoria.exportacao_grande": (
        f"Mais de {LIMITE_EXPORTACAO_TRILHA:,} registros com esses filtros: escolha um período menor para baixar."
    ).replace(",", "."),
    "auditoria.formato": "Esse formato de arquivo não está disponível para o seu perfil.",
}


def _inteiro(texto: str | None) -> int | None:
    return int(texto) if texto and texto.strip().isdigit() else None


def _data(texto: str | None) -> date | None:
    return date.fromisoformat(texto) if texto else None


def _filtro(args: Mapping[str, str]) -> FiltroConsulta:
    """Os filtros da tela; ValueError em data mal formada."""
    return FiltroConsulta(
        de=_data(args.get("de")),
        ate=_data(args.get("ate")),
        usuario_id=_inteiro(args.get("usuario_id")),
        operacao=args.get("operacao", "").strip() or None,
        entidade=args.get("entidade", "").strip() or None,
        entidade_id=args.get("entidade_id", "").strip() or None,
        antes_de_id=_inteiro(args.get("antes_de_id")),
    )


def _quem(contexto: Contexto) -> tuple[list[UsuarioDaTrilha], dict[int, str]]:
    """Os usuários ativos para o filtro e, de cada um, o nome com o perfil, para a coluna Quem."""
    ativos = _servicos().auditoria.usuarios_ativos(contexto)
    return ativos, {u.id: f"{u.nome} ({PERFIS.get(u.perfil, u.perfil.value)})" for u in ativos}


def _quem_fez(r: RegistroTrilha, nomes: Mapping[int, str]) -> str:
    if r.usuario_id is None:
        return "Sistema"
    return nomes.get(r.usuario_id) or r.usuario_nome or f"Usuário nº {r.usuario_id}"


def _detalhes(r: RegistroTrilha, nomes: Mapping[int, str]) -> str:
    if r.pseudonimizado:
        return "Oculto para o TI: envolve dado de paciente"  # RNF-625
    return textos.detalhes(r.alteracoes, r.motivo, nomes)


def _linhas(registros: list[RegistroTrilha], nomes: Mapping[int, str]) -> list[dict[str, str]]:
    return [
        {
            "Nº": str(r.id),
            "Quando": textos.quando(r.instante),
            "Quem": _quem_fez(r, nomes),
            "Autorizado por": r.autorizador_nome or "",
            "O que fez": textos.operacao(r.operacao),
            "Sobre": textos.sobre(r.entidade, r.entidade_id),
            "Detalhes": _detalhes(r, nomes),
        }
        for r in registros
    ]


def _formatos(contexto: Contexto) -> list[str]:
    if not GUARDA.pode(contexto, "acesso.auditoria.exportar"):
        return []
    return [f for f in FORMATOS_TRILHA if f != "json" or contexto.perfil is Perfil.TI]


def _pagina_trilha(contexto: Contexto, args: Mapping[str, str], **dados: Any) -> str:
    ativos, nomes = _quem(contexto)
    pagina = dados.pop("pagina", None)
    filtros_atuais = {c: args[c] for c in CAMPOS_FILTRO if args.get(c)}
    return render_template(
        "trilha.html", pagina=pagina, filtros=args, ativos=ativos, perfis=PERFIS,
        linhas=_linhas(pagina.registros, nomes) if pagina else [], registros=pagina.registros if pagina else [],
        operacoes=textos.opcoes_de_operacao(), entidades=sorted(textos.ENTIDADES.items(), key=lambda e: e[1]),
        formatos=[(f, ROTULOS_DOWNLOAD[f]) for f in _formatos(contexto)], filtros_atuais=filtros_atuais,
        link_ficha=GUARDA.pode(contexto, "cadastro.paciente.ver_ficha"), **dados,
    )  # fmt: skip


@trilha.get("")
def consulta() -> str:
    contexto = contexto_atual()
    args = request.args
    try:
        filtro = _filtro(args)
    except ValueError:
        return _pagina_trilha(contexto, args, erro="Informe as datas no formato do calendário.")
    pagina = _servicos().auditoria.consultar(contexto, filtro)
    proxima = {**args.to_dict(), "antes_de_id": pagina.proximo_antes_de_id} if pagina.proximo_antes_de_id else None
    return _pagina_trilha(contexto, args, pagina=pagina, proxima=proxima)


@trilha.get("/exportar/<formato>")
def exportar(formato: str) -> Response | str:
    """O arquivo da trilha com os filtros da tela (RF-1012, DD-136): CSV para o Excel (ponto e vírgula, BOM UTF-8),
    texto com uma linha por registro e, só para o TI, JSON com os códigos. O serviço registra o download."""
    contexto = contexto_atual()
    args = request.args
    try:
        filtro = _filtro(args)
    except ValueError:
        return _pagina_trilha(contexto, args, erro="Informe as datas no formato do calendário.")
    try:
        registros = _servicos().auditoria.exportar(contexto, filtro, formato)
    except RegraViolada as erro:
        return _pagina_trilha(contexto, args, erro=ERROS_TRILHA.get(erro.codigo, "Não foi possível baixar a trilha."))
    _, nomes = _quem(contexto)
    instante = contexto.instante.astimezone(FUSO).strftime("%Y%m%d-%H%M")
    if formato == "json":
        conteudo = json.dumps([_tecnico(r) for r in registros], ensure_ascii=False, indent=2)
        midia = "application/json"
    elif formato == "csv":
        saida = io.StringIO()
        linhas = _linhas(registros, nomes)
        escritor = csv.DictWriter(saida, fieldnames=list(CABECALHO_CSV), delimiter=";", lineterminator="\r\n")
        escritor.writeheader()
        escritor.writerows(linhas)
        conteudo = "\ufeff" + saida.getvalue()  # BOM: o Excel em português abre com os acentos certos
        midia = "text/csv"
    else:
        conteudo = "\r\n".join(" · ".join(v for v in linha.values() if v) for linha in _linhas(registros, nomes))
        midia = "text/plain"
    resposta = Response(conteudo.encode("utf-8"), mimetype=midia)
    resposta.headers["Content-Disposition"] = f'attachment; filename="trilha-auditoria-{instante}.{formato}"'
    return resposta


CABECALHO_CSV = ("Nº", "Quando", "Quem", "Autorizado por", "O que fez", "Sobre", "Detalhes")


def _tecnico(r: RegistroTrilha) -> dict[str, Any]:
    """O registro como está gravado, para o TI (já pseudonimizado pelo serviço)."""
    return {
        "id": r.id, "instante_utc": r.instante.isoformat(), "usuario_id": r.usuario_id,
        "usuario_nome": r.usuario_nome, "autorizador_nome": r.autorizador_nome, "operacao": r.operacao,
        "entidade": r.entidade, "entidade_id": r.entidade_id,
        "alteracoes": json.loads(r.alteracoes) if r.alteracoes else None, "motivo": r.motivo,
        "pseudonimizado": r.pseudonimizado,
    }  # fmt: skip


# ------------------------------------------------------------------ integridade
def _pagina_integridade(contexto: Contexto, **dados: Any) -> str:
    servicos = _servicos()
    ve = GUARDA.pode(contexto, "acesso.aviso_integridade.ver")
    avisos = servicos.integridade.ver_avisos(contexto) if ve else []
    ve_atividade = GUARDA.pode(contexto, "acesso.atividade.ver")
    return render_template(
        "integridade.html",
        avisos=avisos,
        ve_atividade=ve_atividade,
        alertas=servicos.atividade.abertos(contexto) if ve_atividade else [],
        diagnostico=any(isinstance(a, AvisoDiagnostico) for a in avisos),
        encerra=GUARDA.pode(contexto, "acesso.aviso_integridade.encerrar"),
        confere=GUARDA.pode(contexto, "acesso.ancora.conferir"),
        **dados,
    )


@integridade.get("")
def painel() -> str:
    resultado = {"encerrado": "Aviso encerrado.", "alerta_encerrado": "Alerta encerrado."}.get(
        request.args.get("resultado", "")
    )
    return _pagina_integridade(contexto_atual(), resultado=resultado)


@integridade.post("/atividade/<int:alerta_id>/encerrar")
def encerrar_alerta(alerta_id: int) -> Response | str:
    """DD-125: o TI encerra o alerta de atividade incomum com o que apurou."""
    contexto = contexto_atual()
    try:
        _servicos().atividade.encerrar(contexto, alerta_id, request.form.get("explicacao", ""))
    except RegraViolada as erro:
        return _pagina_integridade(contexto, erro=ERROS.get(erro.codigo, erro.codigo))
    return redirect(url_for("integridade.painel", resultado="alerta_encerrado"))


@integridade.post("/avisos/<int:aviso_id>/encerrar")
def encerrar(aviso_id: int) -> Response | str:
    contexto = contexto_atual()
    try:
        _servicos().integridade.encerrar_aviso(contexto, aviso_id, request.form.get("explicacao", ""))
    except RegraViolada as erro:
        return _pagina_integridade(contexto, erro=ERROS.get(erro.codigo, erro.codigo))
    return redirect(url_for("integridade.painel", resultado="encerrado"))


@integridade.post("/conferir")
def conferir() -> str:
    contexto = contexto_atual()
    registro = _inteiro(request.form.get("registro"))
    codigo = request.form.get("codigo", "")
    if registro is None:
        return _pagina_integridade(contexto, erro="Informe o número do registro, que aparece no rodapé do documento.")
    try:
        conferencia = _servicos().integridade.conferir_codigo(contexto, registro, codigo)
    except RegraViolada as erro:
        return _pagina_integridade(contexto, erro=ERROS.get(erro.codigo, erro.codigo))
    tipo, mensagem = CONFERENCIAS[conferencia]
    return _pagina_integridade(contexto, **{tipo: mensagem})
