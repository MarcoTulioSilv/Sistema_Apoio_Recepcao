"""Relatórios (DDS §9.3, §9.4, DD-44, DD-45, DD-47): cada relatório é uma consulta que produz o modelo tabular único,
com os filtros aplicados e as marcas; a tela, o PDF e o XLSX são renderizações dele. Ver é auditado com os filtros;
exportar, com os filtros e o formato (RNF-607). E os aniversariantes do dia da tela inicial (RF-909)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import date, timedelta

from sar.modulo_01_acesso.contrato import AuditService, PermissionGuard
from sar.modulo_02_cadastro.contrato import LeituraCadastro, PacienteRelatorio, TipoEvento
from sar.modulo_03_operacao.contrato import ROTULOS_TURNO, LeituraOperacao
from sar.modulo_05_emissao import comum, consultas, exportacao, graficos, pdf, regras
from sar.modulo_05_emissao.contrato import (
    CADASTRAIS,
    TITULO_CADASTRAIS,
    ArquivoRelatorio,
    Bloco,
    Composto,
    FaixaPiramide,
    Filtros,
    FormatoExportacao,
    Indicadores,
    IndicadoresCadastro,
    IndicadoresFrequencia,
    Marca,
    Relatorio,
    Tabela,
)
from sar.modulo_06_configuracao.contrato import Referencias
from sar.nucleo.contexto import Contexto
from sar.nucleo.erros import AcessoNegado, RegraViolada
from sar.nucleo.parametros import LeitorParametros
from sar.nucleo.uow import ExecutorDeOperacao, UnidadeDeTrabalho

GUARDA = PermissionGuard()
COMPETENCIA = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
SERIES = frozenset({Relatorio.ENTRADAS, Relatorio.EVENTOS, Relatorio.RECORTE_LIVRE})  # RF-907
DE_FREQUENCIA = frozenset({Relatorio.FREQUENCIA_MENSAL, Relatorio.PREVIA,
                           Relatorio.RECORTE_LIVRE})  # RF-915, P-21  # fmt: skip
MENSAIS = frozenset({Relatorio.FREQUENCIA_MENSAL})  # RF-913
CURTOS = {Relatorio.CIDADE: "cidade", Relatorio.CONVENIO: "convênio", Relatorio.FAIXA_ETARIA: "faixa etária",
          Relatorio.SEXO: "sexo"}  # fmt: skip


def operacao_de_ver(relatorio: Relatorio) -> str:
    return "relatorio.operacional.ver" if relatorio.operacional else "relatorio.gerencial.ver"


def _mes(competencia: str) -> str:
    return f"{competencia[5:]}/{competencia[:4]}"


def _doze_meses(fim: date) -> list[str]:
    """Os doze meses (AAAA-MM) que terminam no mês da data, do mais antigo para o mais novo."""
    ano, mes = fim.year, fim.month
    meses = []
    for _ in range(12):
        meses.append(f"{ano:04d}-{mes:02d}")
        ano, mes = (ano - 1, 12) if mes == 1 else (ano, mes - 1)
    return meses[::-1]


def _competencias(inicio: date, fim: date) -> list[str]:
    meses, atual = [], inicio.replace(day=1)
    while atual <= fim:
        meses.append(atual.strftime("%Y-%m"))
        atual = (atual + timedelta(days=32)).replace(day=1)
    return meses


class ServicoRelatorios:
    def __init__(
        self,
        executar: ExecutorDeOperacao,
        leitura: LeituraCadastro,
        auditoria: AuditService | None = None,
        operacao: LeituraOperacao | None = None,
        referencias: Referencias | None = None,
        parametros: LeitorParametros | None = None,
    ) -> None:
        self._executar = executar
        self._leitura = leitura
        self._auditoria = auditoria
        self._operacao = operacao
        self._referencias = referencias
        self._parametros = parametros

    # ---------------------------------------------------------------- contrato
    def disponiveis(self, contexto: Contexto) -> list[Relatorio]:
        return [r for r in Relatorio if GUARDA.pode(contexto, operacao_de_ver(r))]

    def gerar(self, contexto: Contexto, relatorio: Relatorio, filtros: Filtros) -> Tabela:
        GUARDA.exigir(contexto, operacao_de_ver(relatorio))
        self._validar(contexto, relatorio, filtros)

        def operacao(uow: UnidadeDeTrabalho) -> Tabela:
            tabela = self._montar(uow, contexto, relatorio, filtros)
            self._servicos()[0].registrar(uow, contexto, operacao_de_ver(relatorio), "relatorio", relatorio.value,
                                          {"filtros": (None, _filtros_auditados(relatorio, filtros))})  # fmt: skip
            return tabela

        return self._executar(operacao)

    def exportar(
        self, contexto: Contexto, relatorio: Relatorio, filtros: Filtros, formato: FormatoExportacao
    ) -> ArquivoRelatorio:
        GUARDA.exigir(contexto, operacao_de_ver(relatorio))
        GUARDA.exigir(contexto, "relatorio.exportar")
        self._validar(contexto, relatorio, filtros)
        tabela = self._executar(lambda uow: self._montar(uow, contexto, relatorio, filtros))
        arquivo = exportacao.para_pdf(tabela) if formato is FormatoExportacao.PDF else exportacao.para_xlsx(tabela)

        def registrar(uow: UnidadeDeTrabalho) -> None:  # RNF-607: relatório, filtros e formato
            self._servicos()[0].registrar(
                uow, contexto, "relatorio.exportar", "relatorio", relatorio.value,
                {"formato": (None, formato.value), "filtros": (None, _filtros_auditados(relatorio, filtros))},
            )  # fmt: skip

        self._executar(registrar)
        return arquivo

    def gerar_cadastrais(self, contexto: Contexto, relatorios: Sequence[Relatorio], filtros: Filtros) -> Composto:
        escolhidos = self._cadastrais(contexto, relatorios, filtros)

        def operacao(uow: UnidadeDeTrabalho) -> Composto:
            tabelas = []
            for relatorio in escolhidos:
                tabelas.append(self._montar(uow, contexto, relatorio, filtros))
                self._servicos()[0].registrar(uow, contexto, operacao_de_ver(relatorio), "relatorio", relatorio.value,
                                              {"filtros": (None, _filtros_auditados(relatorio, filtros))})  # fmt: skip
            return _composto(tabelas, escolhidos, filtros, self._serie())

        return self._executar(operacao)

    def exportar_cadastrais(
        self, contexto: Contexto, relatorios: Sequence[Relatorio], filtros: Filtros, formato: FormatoExportacao
    ) -> ArquivoRelatorio:
        GUARDA.exigir(contexto, "relatorio.exportar")
        escolhidos = self._cadastrais(contexto, relatorios, filtros)
        tabelas = self._executar(lambda uow: [self._montar(uow, contexto, r, filtros) for r in escolhidos])
        composto = _composto(tabelas, escolhidos, filtros, self._serie())
        pdf = formato is FormatoExportacao.PDF
        arquivo = exportacao.para_pdf(composto) if pdf else exportacao.para_xlsx(composto)

        def registrar(uow: UnidadeDeTrabalho) -> None:  # RNF-607: cada relatório, com os filtros e o formato
            for relatorio in escolhidos:
                self._servicos()[0].registrar(
                    uow, contexto, "relatorio.exportar", "relatorio", relatorio.value,
                    {"formato": (None, formato.value), "filtros": (None, _filtros_auditados(relatorio, filtros))},
                )  # fmt: skip

        self._executar(registrar)
        return arquivo

    def _cadastrais(self, contexto: Contexto, relatorios: Sequence[Relatorio], filtros: Filtros) -> list[Relatorio]:
        if any(r not in CADASTRAIS for r in relatorios):
            raise RegraViolada("relatorio.selecao.invalida")
        escolhidos = [r for r in CADASTRAIS if r in relatorios]
        if not escolhidos:
            raise RegraViolada("relatorio.selecao.vazia")
        for relatorio in escolhidos:
            GUARDA.exigir(contexto, operacao_de_ver(relatorio))
            self._validar(contexto, relatorio, filtros)
        return escolhidos

    def indicadores(self, contexto: Contexto, inicio: date, fim: date) -> Indicadores:
        cadastro, frequencia = self._grupos(contexto, inicio, fim)
        periodo = f"inicio={inicio.isoformat()}; fim={fim.isoformat()}"

        def operacao(uow: UnidadeDeTrabalho) -> Indicadores:
            indicadores = self._indicadores(uow, contexto, inicio, fim, cadastro, frequencia)
            vistos = (("relatorio.indicadores.cadastro.ver", cadastro), ("relatorio.operacional.ver", frequencia))
            for ver, visto in vistos:
                if visto:  # como cada relatório: quem viu, o quê e com que período (sem dado de paciente)
                    self._servicos()[0].registrar(uow, contexto, ver, "relatorio", "indicadores",
                                                  {"filtros": (None, periodo)})  # fmt: skip
            return indicadores

        return self._executar(operacao)

    def exportar_indicadores(self, contexto: Contexto, inicio: date, fim: date) -> ArquivoRelatorio:
        GUARDA.exigir(contexto, "relatorio.exportar")
        cadastro, frequencia = self._grupos(contexto, inicio, fim)
        auditoria, _, referencias, _ = self._servicos()

        def montar(uow: UnidadeDeTrabalho) -> tuple[Indicadores, comum.Comuns]:
            indicadores = self._indicadores(uow, contexto, inicio, fim, cadastro, frequencia)
            return indicadores, comum.ler(uow, referencias, auditoria, contexto.instante)

        indicadores, comuns = self._executar(montar)
        conteudo = pdf.para_pdf(pdf.html("indicadores.html", {
            "i": indicadores, "g": graficos, "periodo": f"{regras.data_curta(inicio)} a {regras.data_curta(fim)}",
            "gerado_em": contexto.instante.astimezone(regras.FUSO).strftime("%d/%m/%Y %H:%M"),
            "codigo_integridade": comuns.valores["codigo_integridade"],
            "clinica_nome": comuns.valores["clinica_nome"],  # o cabeçalho, como o dos documentos (RF-802)
            "marca": pdf.marca_sar(),  # DD-138: a marca do SAR, e não o logotipo da clínica
        }))  # fmt: skip
        periodo = f"inicio={inicio.isoformat()}; fim={fim.isoformat()}"

        def registrar(uow: UnidadeDeTrabalho) -> None:  # RNF-607: o quê, o período e o formato
            auditoria.registrar(uow, contexto, "relatorio.exportar", "relatorio", "indicadores",
                                {"formato": (None, "pdf"), "filtros": (None, periodo)})  # fmt: skip

        self._executar(registrar)
        nome = f"indicadores-{regras.hoje(contexto.instante).isoformat()}.pdf"
        return ArquivoRelatorio(conteudo, nome, exportacao.PDF)

    def implantacao(self, contexto: Contexto) -> date | None:
        if not self.disponiveis(contexto):
            raise AcessoNegado()
        valor = self._servicos()[3].valor("data_implantacao")
        return valor if isinstance(valor, date) else None

    def aniversariantes(self, contexto: Contexto, data: date) -> list[str]:
        GUARDA.exigir(contexto, "relatorio.aniversariantes.ver")
        return [i.nome for i in self._executar(lambda uow: self._leitura.aniversariantes(uow, data))]

    # ---------------------------------------------------------------- indicadores (RF-923, DD-133)
    @staticmethod
    def _grupos(contexto: Contexto, inicio: date, fim: date) -> tuple[bool, bool]:
        """Os grupos que o perfil vê: o de frequência com os relatórios operacionais (§4.5); o de cadastro, só
        contagens, com a operação própria, que a enfermagem também tem sem ver os relatórios gerenciais (DD-133). O TI
        não vê nenhum (RF-1004)."""
        cadastro = GUARDA.pode(contexto, "relatorio.indicadores.cadastro.ver")
        frequencia = GUARDA.pode(contexto, "relatorio.operacional.ver")
        if not (cadastro or frequencia):
            raise AcessoNegado()
        if inicio > fim:
            raise RegraViolada("relatorio.filtro.periodo")  # RF-901
        return cadastro, frequencia

    def _indicadores(
        self, uow: UnidadeDeTrabalho, contexto: Contexto, inicio: date, fim: date, cadastro: bool, frequencia: bool
    ) -> Indicadores:
        hoje = regras.hoje(contexto.instante)
        return Indicadores(
            inicio, fim,
            self._indicadores_cadastro(uow, inicio, fim, hoje) if cadastro else None,
            self._indicadores_frequencia(uow, contexto, inicio, fim, hoje) if frequencia else None,
        )  # fmt: skip

    def _indicadores_cadastro(self, uow: UnidadeDeTrabalho, inicio: date, fim: date, hoje: date) -> IndicadoresCadastro:
        referencias = self._servicos()[2]
        base = self._leitura.base_relatorios(uow)
        codigos = sorted({p.municipio for p in base if p.municipio})
        municipios = {c: f"{m.nome}-{m.uf}" for c in codigos if (m := referencias.municipio(uow, c))}
        ids = sorted({p.convenio_id for pac in base for p in pac.periodos if p.convenio_id is not None})
        convenios = {i: c.nome for i in ids if (c := referencias.convenio(uow, i))}
        linhas_piramide, media, media_m, media_f, fora = consultas.piramide(
            base, inicio, fim, referencias.faixas_etarias(uow)
        )
        saidas = consultas.saidas_por_tipo(base, inicio, fim)
        sexo = [p for p in consultas.partes(consultas.por_sexo(base, inicio, fim)[1], 3, "Outros")
                if p.valor or p.rotulo != consultas.NAO_INFORMADO]  # fmt: skip
        return IndicadoresCadastro(
            em_tratamento_hoje=consultas.em_tratamento_em(base, hoje),
            entradas=len(consultas.entradas(base, inicio, fim)[1]),
            saidas=sum(p.valor for p in saidas),
            saidas_por_tipo=tuple(saidas),
            media_idade=media, media_masculino=media_m, media_feminino=media_f,
            sexo=tuple(sexo),
            convenio=tuple(consultas.partes(consultas.convenio_no_periodo(base, inicio, fim, convenios)[1], 4,
                                            "Outros")),
            piramide=tuple(FaixaPiramide(*linha) for linha in linhas_piramide),
            fora_da_piramide=fora,
            cidades=tuple(consultas.partes(consultas.por_cidade(base, inicio, fim, municipios)[1], 6, "Outras ({})")),
        )  # fmt: skip

    def _indicadores_frequencia(
        self, uow: UnidadeDeTrabalho, contexto: Contexto, inicio: date, fim: date, hoje: date
    ) -> IndicadoresFrequencia:
        operacao = self._servicos()[1]
        referencia = min(fim, hoje)  # o futuro não tem frequência nem ocupação para contar
        escalas = operacao.escalas(uow)
        ocupacao, sem_alocacao = consultas.ocupacao_por_escala(escalas, operacao.distribuicao(uow, referencia))
        meses_grafico = _doze_meses(referencia)
        no_periodo = _competencias(inicio, referencia) if inicio <= referencia else []
        ausencias = [
            ausencia
            for mes in sorted(set(meses_grafico) | set(no_periodo))
            for pareamento in operacao.frequencia_do_mes(uow, mes, contexto.instante).values()
            for ausencia in consultas.ausencias_do_mes(pareamento)
        ]
        total, nao_compensadas, por_mes, por_turno = consultas.resumo_ausencias(
            ausencias, inicio, referencia, meses_grafico, escalas
        )
        feitas = sum(operacao.realizadas(uow, inicio, referencia).values()) if inicio <= referencia else 0
        pendentes = (
            operacao.sessoes_nao_confirmadas(uow, inicio, referencia, contexto.instante) if inicio <= referencia else []
        )
        return IndicadoresFrequencia(
            realizadas=feitas, ausencias=total, nao_compensadas=nao_compensadas, sem_confirmacao=len(pendentes),
            ocupacao=tuple(ocupacao), sem_alocacao=sem_alocacao, ausencias_por_mes=tuple(por_mes),
            mes_em_curso=referencia.strftime("%Y-%m") == hoje.strftime("%Y-%m"), ausencias_por_turno=tuple(por_turno),
        )  # fmt: skip

    # ---------------------------------------------------------------- filtros
    def _validar(self, contexto: Contexto, relatorio: Relatorio, filtros: Filtros) -> None:
        pede = relatorio.filtros
        if "periodo" in pede and (filtros.inicio is None or filtros.fim is None or filtros.inicio > filtros.fim):
            raise RegraViolada("relatorio.filtro.periodo")  # RF-901
        if "data_referencia" in pede and filtros.data_referencia is None:
            raise RegraViolada("relatorio.filtro.data_referencia")
        if "competencia" in pede and not COMPETENCIA.match(filtros.competencia or ""):
            raise RegraViolada("relatorio.filtro.competencia")
        if "tipo_evento" in pede and filtros.tipo_evento not in (None, *(t.value for t in TipoEvento)):
            raise RegraViolada("relatorio.filtro.tipo_evento")

    def _rotulos(
        self, uow: UnidadeDeTrabalho, contexto: Contexto, relatorio: Relatorio, f: Filtros
    ) -> list[tuple[str, str]]:
        pede, rotulos = relatorio.filtros, []
        if "periodo" in pede and f.inicio and f.fim:
            rotulos.append(("Período", f"{regras.data_curta(f.inicio)} a {regras.data_curta(f.fim)}"))
        if "data_referencia" in pede and f.data_referencia:
            rotulos.append(("Data de referência", regras.data_curta(f.data_referencia)))
        if "competencia" in pede and f.competencia:
            rotulos.append(("Competência", _mes(f.competencia)))
        if relatorio is Relatorio.PREVIA:
            rotulos.append(("Competência", _mes(regras.competencia(contexto.instante))))
        if "tipo_evento" in pede:
            tipo = consultas.EVENTOS[TipoEvento(f.tipo_evento)] if f.tipo_evento else "Todos"
            rotulos.append(("Tipo de evento", tipo))
        if "paciente_id" in pede and f.paciente_id is not None:
            identificacao = self._leitura.identificacao(uow, f.paciente_id)
            rotulos.append(("Paciente", identificacao.nome if identificacao else "—"))
        return rotulos

    # ---------------------------------------------------------------- montagem
    def _servicos(self) -> tuple[AuditService, LeituraOperacao, Referencias, LeitorParametros]:
        if self._auditoria is None or self._operacao is None or self._referencias is None or self._parametros is None:
            raise RuntimeError("ServicoRelatorios montado só para os aniversariantes")
        return self._auditoria, self._operacao, self._referencias, self._parametros

    def _montar(self, uow: UnidadeDeTrabalho, contexto: Contexto, relatorio: Relatorio, f: Filtros) -> Tabela:
        auditoria, operacao, referencias, parametros = self._servicos()
        hoje = regras.hoje(contexto.instante)
        blocos: list[Bloco] = []
        total_geral = ""
        marcas: list[Marca] = []
        competencias: list[str] = []
        notas: list[str] = []

        def base() -> list[PacienteRelatorio]:
            return self._leitura.base_relatorios(uow)

        if relatorio is Relatorio.ENTRADAS:
            colunas, linhas = consultas.entradas(base(), _d(f.inicio), _d(f.fim))
        elif relatorio is Relatorio.EVENTOS:
            tipo = TipoEvento(f.tipo_evento) if f.tipo_evento else None
            colunas, linhas = consultas.eventos(base(), _d(f.inicio), _d(f.fim), tipo)
        elif relatorio is Relatorio.CIDADE:
            pacientes = base()
            codigos = sorted({p.municipio for p in pacientes if p.municipio})
            municipios = {c: f"{m.nome}-{m.uf}" for c in codigos if (m := referencias.municipio(uow, c))}
            colunas, linhas = consultas.por_cidade(pacientes, _d(f.inicio), _d(f.fim), municipios)
        elif relatorio is Relatorio.CONVENIO:
            pacientes = base()
            ids = sorted({p.convenio_id for pac in pacientes for p in pac.periodos if p.convenio_id is not None})
            convenios = {i: c.nome for i in ids if (c := referencias.convenio(uow, i))}
            colunas, linhas = consultas.convenio_no_periodo(pacientes, _d(f.inicio), _d(f.fim), convenios)
        elif relatorio is Relatorio.FAIXA_ETARIA:
            colunas, linhas, media = consultas.por_faixa_etaria(
                base(), _d(f.inicio), _d(f.fim), referencias.faixas_etarias(uow)
            )
            notas.append(media)
        elif relatorio is Relatorio.SEXO:
            colunas, linhas = consultas.por_sexo(base(), _d(f.inicio), _d(f.fim))
        elif relatorio is Relatorio.OCUPACAO:
            distribuicao = operacao.distribuicao(uow, _d(f.data_referencia))
            colunas, blocos, total_geral = consultas.ocupacao(operacao.escalas(uow), distribuicao)
            linhas = [linha for bloco in blocos for linha in bloco.linhas]
        elif relatorio is Relatorio.RECORTE_LIVRE:
            inicio, fim = _d(f.inicio), _d(f.fim)
            colunas, linhas = consultas.recorte_livre(base(), inicio, fim, operacao.realizadas(uow, inicio, fim))
            pendentes = operacao.sessoes_nao_confirmadas(uow, inicio, fim, contexto.instante)
            if pendentes:  # RF-914
                marcas.append(Marca("nao_confirmadas", f"{len(pendentes)} sessão(ões) não confirmada(s) no intervalo: "
                                                       "os números podem mudar com a confirmação."))  # fmt: skip
            competencias = _competencias(inicio, fim)
        else:  # frequência mensal (com o balanço) e prévia (RF-906, RF-916, DD-47, DD-107)
            competencia = regras.competencia(contexto.instante) if relatorio is Relatorio.PREVIA else str(f.competencia)
            if relatorio in MENSAIS:
                situacao = operacao.mes_fechado(uow, competencia, hoje)
                if not situacao.fechado:  # RF-913: bloqueio, com quantas e quais faltam
                    faltam = [(regras.data_curta(s.data), ROTULOS_TURNO[s.escala.turno]) for s in situacao.pendentes]
                    raise RegraViolada("relatorio.mes_incompleto", {"quantidade": len(faltam), "pendentes": faltam})
            pareamentos = operacao.frequencia_do_mes(uow, competencia, contexto.instante)
            if f.paciente_id is not None:
                pareamentos = {pid: p for pid, p in pareamentos.items() if pid == f.paciente_id}
            identificados = {pid: (i.nome, i.prontuario)
                             for pid, i in self._leitura.identificacoes(uow, sorted(pareamentos)).items()}  # fmt: skip
            colunas, linhas = consultas.frequencia_mensal(pareamentos, identificados)
            if relatorio is Relatorio.PREVIA:
                marcas.append(Marca("previa", "PRÉVIA — mês em aberto: os números mudam até o fechamento do mês."))
            competencias = [competencia]

        if relatorio in SERIES:
            marcas.insert(0, self._inicio_serie(parametros))
        if relatorio in DE_FREQUENCIA:
            for marca in operacao.marcas_alteracao(uow, competencias):  # RF-915, P-21
                quando = regras.data_curta(regras.hoje(marca.instante))
                marcas.append(Marca("mes_alterado", f"Mês {_mes(marca.competencia)} alterado após o fechamento em "
                                                    f"{quando}. Motivo: {marca.motivo}"))  # fmt: skip
        comuns_ = comum.ler(uow, referencias, auditoria, contexto.instante)
        return Tabela(relatorio, relatorio.titulo, tuple(self._rotulos(uow, contexto, relatorio, f)), colunas,
                      tuple(linhas), tuple(marcas), contexto.instante,
                      comuns_.valores["codigo_integridade"], tuple(blocos), total_geral, tuple(notas),
                      str(comuns_.valores.get("clinica_nome") or ""))  # fmt: skip

    def _serie(self) -> str:
        """O início da série (RF-907) no alto do relatório de cadastro: uma vez só, para as quatro tabelas."""
        implantacao = self._servicos()[3].valor("data_implantacao")
        return (
            f"a partir de {regras.data_curta(implantacao)}"
            if isinstance(implantacao, date)
            else "sem data de implantação"
        )

    @staticmethod
    def _inicio_serie(parametros: LeitorParametros) -> Marca:
        implantacao = parametros.valor("data_implantacao")
        if isinstance(implantacao, date):
            return Marca("inicio_serie", f"Série histórica a partir de {regras.data_curta(implantacao)}, data de "
                                         "implantação do sistema.")  # fmt: skip
        return Marca("inicio_serie", "Série histórica sem data de implantação definida.")


def _d(valor: date | None) -> date:
    if valor is None:  # _validar garante; aqui só para o tipo
        raise RegraViolada("relatorio.filtro.periodo")
    return valor


def _composto(tabelas: Sequence[Tabela], escolhidos: Sequence[Relatorio], f: Filtros, serie: str) -> Composto:
    """Os filtros comuns no alto (DD-109, DD-121): o período, o início da série e os incluídos; cada tabela segue com
    as suas marcas e notas."""
    rotulos: list[tuple[str, str]] = []
    if f.inicio and f.fim:
        rotulos.append(("Período", f"{regras.data_curta(f.inicio)} a {regras.data_curta(f.fim)}"))
    rotulos.append(("Série histórica", serie))  # RF-907
    rotulos.append(("Incluídos", ", ".join(CURTOS[r] for r in escolhidos)))
    primeira = tabelas[0]
    return Composto(TITULO_CADASTRAIS, tuple(rotulos), tuple(tabelas), primeira.gerado_em,
                    primeira.codigo_integridade, primeira.clinica)  # fmt: skip


def _filtros_auditados(relatorio: Relatorio, f: Filtros) -> str:
    """Só os filtros do relatório, em texto estável; nunca nome de paciente, só o id (DD-10)."""
    valores = {
        "inicio": f.inicio, "fim": f.fim, "data_referencia": f.data_referencia, "competencia": f.competencia,
        "tipo_evento": f.tipo_evento,
        "paciente_id": f.paciente_id,
    }  # fmt: skip
    return "; ".join(f"{chave}={valor}" for chave, valor in valores.items() if valor is not None)
