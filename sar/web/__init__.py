"""Interface web (Flask). Rotas chamam só os contratos dos módulos; nunca o banco (DD-16)."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from flask import Flask, Response, abort, g, redirect, render_template, request, url_for
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.wrappers import Response as RespostaWerkzeug

from sar.modulo_01_acesso.contrato import PermissionGuard, SessaoEncerrada
from sar.modulo_02_cadastro.contrato import NASCIMENTO_MINIMO
from sar.nucleo.contexto import Contexto, Perfil
from sar.nucleo.erros import AcessoNegado, NaoEncontrado
from sar.nucleo.logs import campos_do_erro, encerrar_requisicao, identificar_usuario, iniciar_requisicao
from sar.nucleo.portas import Prioridade
from sar.web import formatos
from sar.web.configuracao import ConfigWeb, ServicosWeb
from sar.web.rotulos import PERFIS

# DD-09: nenhum recurso de fora do servidor, nenhum código ou estilo inline, nenhuma conexão além do próprio servidor
# (o scanner é acionado pelo servidor, DD-122).
POLITICA_CONTEUDO = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob:; media-src 'self' blob:; "
    "connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
)
# DD-123 (ZAP e ASVS, etapa 4C): só a câmera, e só na própria origem (AD-18); nada de microfone, localização,
# pagamento ou USB. Isolamento entre origens: nenhuma janela, recurso ou moldura de outro site se mistura com o SAR.
POLITICA_PERMISSOES = "camera=(self), microphone=(), geolocation=(), payment=(), usb=()"
ISOLAMENTO = {
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cross-Origin-Embedder-Policy": "require-corp",
    "X-Frame-Options": "DENY",  # o mesmo que o frame-ancestors 'none' da CSP, para navegador que não o leia
}
CABECALHO_REQUISICAO = "X-Requisicao-Id"
CABECALHO_AUTOMATICA = "X-SAR-Automatica"  # requisição da própria tela, que não renova a inatividade (DD-57)
COOKIE_SESSAO = "__Host-sar_sessao"  # DD-19: Secure, Path=/ e sem Domain, que o prefixo exige
COOKIE_PERFIL_DEV = "__Host-sar_perfil_dev"  # só vale para o superusuário, em desenvolvimento (DD-85)
METODOS_QUE_ALTERAM = frozenset({"POST", "PUT", "PATCH", "DELETE"})
PUBLICOS = frozenset({"saude.saude", "static", "acesso.entrar", "acesso.entrar_enviar"})
BLUEPRINT_CAPTURA = "captura"  # blueprint das rotas autenticadas pelo token da ingestão, sem cookie nem Origin (DD-94)

ROTULOS_PERFIL = PERFIS

GUARDA = PermissionGuard()
log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ItemMenu:
    rotulo: str
    endpoint: str
    permissoes: tuple[tuple[str, str | None], ...] = ()  # (operação, condição); vazio: todo perfil autenticado
    enquanto: Callable[[ServicosWeb, Contexto], bool] | None = None  # item que só existe numa fase (a carga)
    secao: str | None = None  # blueprint cujas telas todas marcam o item como atual (as várias telas da carga)
    icone: str | None = None  # nome do ícone em _icones.html; os itens da barra têm ícone (DD-127)
    grupo: str | None = None  # com grupo, o item vai para o "Mais" da barra superior, sob esse título (DD-127)

    def visivel(self, contexto: Contexto) -> bool:
        return not self.permissoes or any(GUARDA.pode(contexto, op, cond) for op, cond in self.permissoes)


# Cada item aparece só para quem pode a operação da tela (AD-20). Os do dia a dia ficam na barra superior, com ícone;
# os de configuração, acesso e sistema vão para o "Mais", nos grupos abaixo, nessa ordem (DD-127).
GRUPOS_MENU = ("Configuração", "Acesso", "Sistema")
MENU: tuple[ItemMenu, ...] = (
    ItemMenu("Início", "acesso.inicio", icone="inicio"),
    ItemMenu("Pendências", "pendencias.lista", (("pendencia.ver", None),), icone="pendencias"),
    ItemMenu("Pacientes", "pacientes.busca", (("cadastro.paciente.buscar", None),), icone="pacientes"),
    ItemMenu("Novo cadastro", "cadastro.novo", (("cadastro.paciente.criar", None),), icone="novo_cadastro"),
    ItemMenu("Escalas", "escalas.geral", (("operacao.escala.consultar", None),), icone="escalas"),
    ItemMenu("Conferência", "documentos.fila", (("documento.ingestao.conferir", None),), icone="conferencia"),
    ItemMenu(
        "Relatórios",
        "relatorios.lista",
        (
            ("relatorio.operacional.ver", None),
            ("relatorio.gerencial.ver", None),
        ),
        icone="relatorios",
    ),
    ItemMenu(
        "Autorizações",
        "autorizacoes.lista",
        (
            ("acesso.autorizacao.decidir", None),
            ("acesso.autorizacao.solicitar", None),
        ),
        icone="autorizacoes",
    ),
    # Só enquanto houver carga simulada ou efetivada e não aceita (DDS §14.3); depois do aceite, o item some.
    ItemMenu(
        "Carga inicial",
        "carga.relatorio",
        (("carga.excecoes.ver", None),),
        lambda s, c: s.carga.em_revisao(c),
        "carga",
        icone="carga",
    ),
    ItemMenu("Convênios", "convenios.lista", (("config.convenio.gerir", None),), grupo="Configuração"),
    ItemMenu("Dados da clínica", "instituicao.ver", (("config.institucional.alterar", None),), grupo="Configuração"),
    ItemMenu("Modelos de documento", "emissao.modelos", (("emissao.modelo.enviar", None),), grupo="Configuração"),
    ItemMenu(
        "Scanners",
        "documentos.scanners",
        (("documento.scanner.remover", None),),
        icone="scanners",
        grupo="Configuração",
    ),
    ItemMenu("Usuários", "usuarios.lista", (("acesso.usuario.consultar", None),), icone="usuarios", grupo="Acesso"),
    ItemMenu("Pedidos do titular", "titular.lista", (("titular.requisicao.consultar", None),), grupo="Acesso"),
    ItemMenu(
        "Trilha de auditoria",
        "trilha.consulta",
        (("acesso.auditoria.consultar", None),),
        icone="trilha",
        grupo="Acesso",
    ),
    ItemMenu(
        "Parâmetros",
        "parametros.lista",
        (
            ("config.parametro.alterar", "operacionais"),
            ("config.parametro.alterar", "técnicos"),
        ),
        icone="parametros",
        grupo="Sistema",
    ),
    ItemMenu("Jobs", "agendamento.lista", (("agendamento.execucoes.ver", None),), icone="jobs", grupo="Sistema"),
    ItemMenu(
        "Integridade",
        "integridade.painel",
        (
            ("acesso.aviso_integridade.ver", None),
            ("acesso.ancora.conferir", None),
        ),
        icone="integridade",
        grupo="Sistema",
    ),
)

# O TI tem uma barra própria (DD-128): todos os itens dele na barra, sem o "Mais", nesta ordem, e sem o Início, porque
# a tela inicial dele é a trilha de auditoria (INICIO_POR_PERFIL; a rota do início o desvia para lá).
BARRA_POR_PERFIL: dict[Perfil, tuple[str, ...]] = {
    Perfil.TI: (
        "trilha.consulta",
        "pendencias.lista",
        "integridade.painel",
        "usuarios.lista",
        "agendamento.lista",
        "parametros.lista",
        "documentos.scanners",
    ),
}
INICIO_POR_PERFIL: dict[Perfil, str] = {Perfil.TI: "trilha.consulta"}


def dividir_menu(perfil: Perfil, itens: list[ItemMenu]) -> tuple[list[ItemMenu], list[tuple[str, list[ItemMenu]]]]:
    """Os itens visíveis do perfil entre a barra e os grupos do "Mais" (DD-127, DD-128)."""
    ordem = BARRA_POR_PERFIL.get(perfil)
    if ordem is not None:
        por_endpoint = {i.endpoint: i for i in itens}
        barra = [por_endpoint[e] for e in ordem if e in por_endpoint]
        # Item que a matriz der ao perfil e a lista não previr vai para o "Mais", em vez de sumir.
        sobra = [i for i in itens if i.endpoint not in ordem and i.endpoint != "acesso.inicio"]
        return barra, ([("Outros", sobra)] if sobra else [])
    barra = [i for i in itens if i.grupo is None]
    grupos = [(g, [i for i in itens if i.grupo == g]) for g in GRUPOS_MENU if any(i.grupo == g for i in itens)]
    return barra, grupos


def contexto_atual() -> Contexto:
    contexto: Contexto | None = g.get("contexto")
    if contexto is None:
        raise AcessoNegado()
    return contexto


def criar_app(servicos: ServicosWeb | None = None, config: ConfigWeb | None = None) -> Flask:
    """Sem serviços, só a página de saúde funciona: é o que os testes de unidade da web usam."""
    config = config or ConfigWeb(origem="https://localhost")
    app = Flask(__name__, template_folder="modelos", static_folder="static")
    app.config["SAR"] = config
    app.jinja_env.filters["telefone"] = formatos.telefone  # telas: 99999-0001 e 3631-0002; banco: só dígitos
    app.jinja_env.filters["cep"] = formatos.cep  # telas: 75800-000
    app.jinja_env.filters["data_hora"] = formatos.data_hora  # telas: 13/10/2026 10:05, na hora da clínica
    app.jinja_env.filters["dia_semana"] = formatos.dia_semana  # "16/10 (SEX)" na tela inicial (DD-132)
    app.jinja_env.filters["iniciais"] = formatos.iniciais  # o botão do usuário na barra superior (DD-127)
    app.config["SAR_SERVICOS"] = servicos
    if config.proxies_confiaveis:
        n = config.proxies_confiaveis
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=n, x_proto=n, x_host=n)  # type: ignore[method-assign]

    from sar.web.rotas_acesso import bp as acesso
    from sar.web.rotas_agendamento import bp as agendamento
    from sar.web.rotas_cadastro import bp as cadastro
    from sar.web.rotas_captura import bp as captura
    from sar.web.rotas_carga import bp as carga
    from sar.web.rotas_convenios import bp as convenios
    from sar.web.rotas_documentos import bp as documentos
    from sar.web.rotas_emissao import bp as emissao
    from sar.web.rotas_escalas import bp as escalas
    from sar.web.rotas_fim_guarda import bp as fim_guarda
    from sar.web.rotas_instituicao import bp as instituicao
    from sar.web.rotas_pacientes import bp as pacientes
    from sar.web.rotas_parametros import bp as parametros
    from sar.web.rotas_pendencias import bp as pendencias
    from sar.web.rotas_relatorios import bp as relatorios
    from sar.web.rotas_saude import bp as saude
    from sar.web.rotas_titular import bp as titular
    from sar.web.rotas_trilha_integridade import autorizacoes, integridade, trilha
    from sar.web.rotas_turnos import bp as turnos
    from sar.web.rotas_usuarios import bp as usuarios

    app.register_blueprint(saude)
    if servicos is not None:
        for blueprint in (
            acesso,
            cadastro,
            fim_guarda,  # antes de pacientes: o prefixo /pacientes/fim-da-guarda é mais específico
            pacientes,
            usuarios,
            parametros,
            convenios,
            autorizacoes,
            trilha,
            integridade,
            turnos,
            escalas,
            documentos,
            captura,
            emissao,
            instituicao,
            relatorios,
            titular,
            pendencias,
            agendamento,
            carga,
        ):
            app.register_blueprint(blueprint)

    @app.before_request
    def abrir_requisicao() -> None:
        g.requisicao_id = iniciar_requisicao()  # DD-81: liga log técnico e auditoria da mesma requisição
        g.inicio = time.perf_counter()

    @app.before_request
    def conferir_origem() -> None:
        """DD-84: além do cookie SameSite=Strict, todo POST precisa vir de uma página do próprio SAR."""
        if request.blueprint == BLUEPRINT_CAPTURA:
            return
        if request.method in METODOS_QUE_ALTERAM and request.headers.get("Origin") != config.origem_normalizada:
            log.warning("web.origem_recusada")
            abort(403)

    @app.before_request
    def autenticar() -> RespostaWerkzeug | None:
        if servicos is None or request.endpoint in PUBLICOS or request.blueprint == BLUEPRINT_CAPTURA:
            return None
        token = request.cookies.get(COOKIE_SESSAO)
        if not token:
            return redirect(url_for("acesso.entrar"))
        automatica = request.headers.get(CABECALHO_AUTOMATICA) == "1"
        try:
            contexto = servicos.sessoes.validar(token, request.remote_addr or "desconhecida", automatica)
        except SessaoEncerrada as erro:
            resposta = redirect(url_for("acesso.entrar", motivo=erro.motivo or "sessao"))
            resposta.delete_cookie(COOKIE_SESSAO, path="/", secure=True, httponly=True, samesite="Strict")
            return resposta
        g.superusuario = config.desenvolvimento and contexto.usuario_id in config.superusuarios
        if g.superusuario:
            escolhido = request.cookies.get(COOKIE_PERFIL_DEV)
            if escolhido in {p.value for p in ROTULOS_PERFIL}:
                contexto = replace(contexto, perfil=Perfil(escolhido))
        g.contexto = contexto
        identificar_usuario(contexto.usuario_id, contexto.perfil.value)  # DD-81: id e perfil, nunca o nome
        return None

    @app.context_processor
    def dados_do_layout() -> dict[str, Any]:
        contexto: Contexto | None = g.get("contexto")
        if contexto is None:
            return {}
        servicos_app: ServicosWeb | None = app.config["SAR_SERVICOS"]
        itens = [
            i
            for i in MENU
            if i.visivel(contexto)
            and (i.enquanto is None or (servicos_app is not None and i.enquanto(servicos_app, contexto)))
        ]

        barra, grupos = dividir_menu(contexto.perfil, itens)

        def nome_usuario() -> str:
            """Só no layout, uma vez por página inteira: os fragmentos htmx não pagam essa leitura."""
            return servicos_app.usuarios.nome_proprio(contexto) if servicos_app is not None else ""

        def urgencias() -> int | None:
            """O número do item Pendências na barra (DD-127): None para quem não vê pendências."""
            if servicos_app is None or not GUARDA.pode(contexto, "pendencia.ver"):
                return None
            return servicos_app.pendencias.resumo(contexto).totais.get(Prioridade.URGENCIA, 0)

        return {
            "menu_barra": barra,
            "menu_grupos": grupos,
            "nome_usuario": nome_usuario,
            "urgencias": urgencias,
            "relogio": formatos.relogio(contexto.instante),
            "perfil_rotulo": ROTULOS_PERFIL.get(contexto.perfil, contexto.perfil.value),
            "superusuario": g.get("superusuario", False),
            "perfis": ROTULOS_PERFIL,
            "perfil_atual": contexto.perfil,
            "trocar_senha": GUARDA.pode(contexto, "acesso.senha.trocar_propria"),  # no menu do usuário, na barra
            "pode_busca_rapida": GUARDA.pode(contexto, "cadastro.paciente.buscar"),  # a lupa da barra (DD-134)
            "data_hoje": contexto.instante.astimezone(formatos.FUSO).date().isoformat(),  # limite de campo de data
            "nascimento_minimo": NASCIMENTO_MINIMO.isoformat(),
        }

    @app.after_request
    def cabecalhos_e_registro(resposta: Response) -> Response:
        resposta.headers["Content-Security-Policy"] = POLITICA_CONTEUDO
        resposta.headers["X-Content-Type-Options"] = "nosniff"
        resposta.headers["Permissions-Policy"] = POLITICA_PERMISSOES
        resposta.headers.update(ISOLAMENTO)
        # same-origin, e não no-referrer: com no-referrer o navegador manda "Origin: null" até no formulário da
        # própria página, e a conferência da DD-84 recusaria tudo. Para outros sites, nada vaza.
        resposta.headers["Referrer-Policy"] = "same-origin"
        resposta.headers["Cache-Control"] = "no-store"  # nenhuma tela com dado fica no cache da estação (RNF-616)
        if "requisicao_id" in g:
            resposta.headers[CABECALHO_REQUISICAO] = g.requisicao_id
            # Sem caminho nem parâmetros: o acesso com caminho é registrado pelo Caddy, sem a query (DD-81).
            duracao = (time.perf_counter() - g.inicio) * 1000
            log.info("web.requisicao", extra={"resultado": str(resposta.status_code), "duracao_ms": duracao})
        if servicos is not None and request.endpoint != "static":
            # DD-125: conta para o alerta de atividade incomum; o arquivo estático não conta. Rota inexistente conta
            # como negada mesmo sem sessão, quando a resposta é o desvio para a entrada, e não o 404.
            quem: Contexto | None = g.get("contexto")
            servicos.atividade.observar_requisicao(
                request.remote_addr or "desconhecida",
                quem.usuario_id if quem is not None else None,
                resposta.status_code in (403, 404) or request.endpoint is None,
                request.headers.get(CABECALHO_AUTOMATICA) == "1",
            )
        return resposta

    @app.teardown_request
    def fechar_requisicao(_erro: BaseException | None) -> None:
        encerrar_requisicao()

    @app.errorhandler(AcessoNegado)
    def acesso_negado(_erro: AcessoNegado) -> tuple[str, int]:
        log.warning("web.acesso_negado")
        return render_template("proibido.html"), 403

    @app.errorhandler(NaoEncontrado)
    def nao_encontrado(_erro: NaoEncontrado) -> tuple[str, int]:
        return render_template("erro.html", titulo="Não encontrado"), 404

    @app.errorhandler(Exception)
    def erro_inesperado(erro: Exception) -> Response | HTTPException | tuple[str, int]:
        if isinstance(erro, HTTPException):
            return erro
        # Nunca str(erro) nem traceback: só o tipo e, em erro de banco, a restrição (DD-81, RNF-624).
        log.error("web.erro_inesperado", extra=campos_do_erro(erro))
        return render_template("erro.html"), 500

    return app
