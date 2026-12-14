"""A trilha de auditoria em linguagem de quem usa o sistema (RF-1012, DD-136).

Traduz o código da operação numa frase no passado, a entidade num nome e as alterações gravadas (`{campo: [antes,
depois]}`, DD-10) em frases curtas. Funções puras, sem banco: a tela, o CSV e o texto usam as mesmas. Código sem
tradução aparece como está; um teste obriga toda operação da matriz (DDS §4) a ter frase aqui.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

FUSO = ZoneInfo("America/Sao_Paulo")  # o horário de Brasília da clínica

# Áreas, na ordem da lista "O que foi feito": o prefixo do código, o nome e a opção que pega a área inteira.
AREAS: tuple[tuple[str, str, str], ...] = (
    ("acesso", "Acesso e usuários", "Qualquer ação de acesso e usuários"),
    ("cadastro", "Pacientes", "Qualquer ação em pacientes"),
    ("operacao", "Turnos e escalas", "Qualquer ação em turnos e escalas"),
    ("documento", "Documentos digitalizados", "Qualquer ação em documentos digitalizados"),
    ("emissao", "Emissão de documentos", "Qualquer emissão de documento"),
    ("relatorio", "Relatórios", "Qualquer relatório"),
    ("config", "Configuração", "Qualquer ação de configuração"),
    ("pendencia", "Pendências", "Qualquer ação em pendências"),
    ("agendamento", "Rotinas do sistema", "Qualquer rotina do sistema"),
    ("carga", "Carga inicial", "Qualquer ação da carga inicial"),
    ("titular", "Pedidos do titular", "Qualquer ação em pedidos do titular"),
)

OPERACOES: dict[str, str] = {
    # Acesso e usuários
    "acesso.sessao.entrar": "Entrou no sistema",
    "acesso.sessao.sair": "Saiu do sistema",
    "acesso.senha.trocar_propria": "Trocou a própria senha",
    "acesso.usuario.consultar": "Consultou os usuários",
    "acesso.usuario.criar": "Criou um usuário",
    "acesso.usuario.alterar_perfil": "Alterou o perfil de um usuário",
    "acesso.usuario.inativar": "Inativou um usuário",
    "acesso.usuario.reativar": "Reativou um usuário",
    "acesso.usuario.redefinir_senha": "Redefiniu a senha de um usuário",
    "acesso.usuario.registrar_termo_ciencia": "Registrou o termo de ciência de um usuário",
    "acesso.auditoria.consultar": "Consultou a trilha de auditoria",
    "acesso.auditoria.exportar": "Baixou a trilha de auditoria",
    "acesso.cadeia.verificar": "Verificou a integridade da trilha",
    "acesso.trilha.expurgar": "Apagou a trilha com mais de 5 anos",
    "acesso.aviso_integridade.ver": "Viu o aviso de integridade da trilha",
    "acesso.aviso_integridade.encerrar": "Encerrou o aviso de integridade da trilha",
    "acesso.ancora.conferir": "Conferiu o código de integridade de um documento",
    "acesso.atividade.registrar": "Registrou um alerta de atividade incomum",
    "acesso.atividade.ver": "Viu os alertas de atividade incomum",
    "acesso.atividade.encerrar": "Encerrou um alerta de atividade incomum",
    "acesso.autorizacao.solicitar": "Pediu autorização à administração",
    "acesso.autorizacao.decidir": "Decidiu um pedido de autorização",
    "acesso.autorizacao.cancelar_propria": "Cancelou o próprio pedido de autorização",
    # Pacientes
    "cadastro.paciente.buscar": "Buscou pacientes",
    "cadastro.paciente.ver_identificacao": "Viu a identificação do paciente",
    "cadastro.paciente.ver_ficha": "Abriu a ficha do paciente",
    "cadastro.paciente.criar": "Cadastrou paciente",
    "cadastro.paciente.atualizar": "Alterou os dados do paciente",
    "cadastro.paciente.descartar_duplicidade": "Confirmou que não é o mesmo paciente",
    "cadastro.paciente.anular": "Anulou o cadastro do paciente",
    "cadastro.paciente.aprovar_eliminacao": "Aprovou a eliminação do cadastro ao fim da guarda",
    "cadastro.paciente.eliminar_fim_guarda": "Eliminou o cadastro ao fim da guarda",
    "cadastro.paciente.eliminacao_desfeita": "Desfez a eliminação aprovada (o paciente voltou)",
    "cadastro.paciente.listar_fim_guarda": "Viu os cadastros ao fim da guarda",
    "cadastro.contato.gerir": "Incluiu ou alterou um contato",
    "cadastro.telefone.gerir": "Incluiu ou alterou um telefone",
    "cadastro.periodo.abrir": "Abriu um período de tratamento",
    "cadastro.cobertura.registrar": "Registrou a cobertura do período",
    "cadastro.evento.registrar": "Registrou o encerramento do tratamento",
    "cadastro.evento.corrigir": "Corrigiu o encerramento do tratamento",
    "cadastro.evento.remover": "Removeu o encerramento do tratamento",
    "cadastro.rascunho.salvar": "Salvou o rascunho do cadastro",
    "cadastro.rascunho.retomar": "Retomou o rascunho do cadastro",
    "cadastro.rascunho.descartar": "Descartou o rascunho do cadastro",
    "cadastro.rascunho.descartar_expirados": "Descartou rascunhos vencidos",
    "cadastro.cep.consultar": "Consultou o CEP",
    # Turnos e escalas
    "operacao.escala.consultar": "Consultou as escalas",
    "operacao.alocacao.registrar": "Alocou o paciente numa escala",
    "operacao.alocacao.registrar_em_lote": "Alocou pacientes nas escalas (em lote)",
    "operacao.alocacao.registrar_retroativa": "Alocou o paciente numa escala com data passada",
    "operacao.troca.registrar": "Registrou uma troca de sessão",
    "operacao.troca.cancelar": "Cancelou uma troca de sessão",
    "operacao.troca.cancelar_realizada": "Cancelou uma troca de sessão já realizada",
    "operacao.extra.registrar": "Registrou uma sessão extra",
    "operacao.extra.cancelar": "Cancelou uma sessão extra",
    "operacao.sessao.ver": "Viu a sessão do turno",
    "operacao.sessao.preparar": "Preparou a sessão do turno",
    "operacao.frequencia.marcar_ausencia": "Marcou presença ou ausência",
    "operacao.frequencia.acrescentar_paciente": "Acrescentou paciente à sessão",
    "operacao.sessao.confirmar": "Confirmou a sessão do turno",
    "operacao.sessao.registrar_nao_realizada": "Registrou que a sessão não aconteceu",
    "operacao.sessao.reabrir": "Reabriu a sessão do turno",
    "operacao.presenca.alterar_confirmada": "Alterou presença de sessão já confirmada",
    "operacao.pareamento.refazer": "Refez o pareamento das ausências",
    "operacao.presenca.dar_ciencia": "Deu ciência da alteração de presença",
    "operacao.balanco.consultar": "Consultou o balanço do mês",
    "operacao.paciente.descartar": "Descartou a frequência do cadastro anulado",
    # Documentos digitalizados
    "documento.ingestao.abrir": "Começou a digitalizar um documento",
    "documento.ingestao.conferir": "Conferiu um documento digitalizado",
    "documento.ingestao.incorporar": "Guardou um documento digitalizado",
    "documento.ingestao.rejeitar": "Rejeitou um documento digitalizado",
    "documento.ingestao.processar": "Processou um documento digitalizado",
    "documento.ingestao.expirar": "Descartou digitalização não conferida",
    "documento.ingestao.varrer_orfaos": "Limpou arquivos de digitalização sem uso",
    "documento.nova_versao": "Guardou nova versão de um documento",
    "documento.listar": "Viu a lista de documentos do paciente",
    "documento.ver": "Abriu um documento",
    "documento.baixar": "Baixou um documento",
    "documento.revincular": "Passou um documento para outro paciente",
    "documento.descartar_fim_retencao": "Descartou documento ao fim do prazo de guarda",
    "documento.desbloquear": "Desbloqueou um documento",
    "documento.paciente.descartar": "Descartou os documentos do cadastro anulado",
    "documento.scanner.procurar": "Procurou scanners na rede",
    "documento.scanner.apelidar": "Deu apelido a um scanner",
    "documento.scanner.remover": "Removeu um scanner",
    "documento.scanner.digitalizou": "Digitalizou pelo scanner",
    "documento.scanner.falhou": "Tentou digitalizar, sem sucesso",
    "documento.integridade.verificar": "Verificou a integridade dos documentos",
    "documento.integridade.rescan": "Verificou de novo os documentos contra vírus",
    # Emissão
    "emissao.documento.emitir": "Emitiu um documento",
    "emissao.cracha.emitir": "Emitiu o crachá",
    "emissao.modelo.enviar": "Enviou um modelo de documento",
    "emissao.modelo.ativar": "Ativou uma versão de modelo de documento",
    "emissao.modelo.reverter": "Voltou a uma versão anterior de modelo",
    # Relatórios
    "relatorio.operacional.ver": "Gerou relatório de frequência",
    "relatorio.gerencial.ver": "Gerou relatório gerencial",
    "relatorio.indicadores.cadastro.ver": "Viu os indicadores de cadastro",
    "relatorio.aniversariantes.ver": "Viu os aniversariantes",
    "relatorio.exportar": "Exportou relatório",
    # Configuração
    "config.parametro.alterar": "Alterou um parâmetro",
    "config.institucional.alterar": "Alterou os dados da clínica",
    "config.logotipo.enviar": "Enviou o logotipo da clínica",
    "config.convenio.gerir": "Incluiu ou alterou um convênio",
    "config.consultar": "Consultou a configuração",
    "config.municipio.incluir": "Incluiu um município",
    # Pendências, rotinas, carga e titular
    "pendencia.ver": "Viu as pendências",
    "agendamento.execucoes.ver": "Viu as execuções das rotinas",
    "agendamento.job.executar_agora": "Executou uma rotina fora de hora",
    "agendamento.backup.registrar": "Registrou a cópia de segurança",
    "carga.simular": "Simulou a carga inicial",
    "carga.efetivar": "Efetivou a carga inicial",
    "carga.excecoes.ver": "Viu o relatório da carga inicial",
    "carga.conferencia.registrar": "Registrou a conferência da carga",
    "carga.aceitar": "Aceitou a carga inicial",
    "titular.requisicao.registrar": "Registrou um pedido do titular",
    "titular.requisicao.consultar": "Consultou os pedidos do titular",
    "titular.requisicao.atender": "Concluiu um pedido do titular",
    "titular.requisicao.negar": "Negou um pedido do titular",
    "titular.copia.gerar": "Gerou a cópia dos dados ao titular",
}

ENTIDADES: dict[str, str] = {
    "paciente": "Paciente",
    "usuario": "Usuário",
    "auditoria": "Trilha de auditoria",
    "auditoria_ancora": "Código de integridade",
    "aviso_integridade": "Aviso de integridade",
    "alerta_atividade": "Alerta de atividade",
    "solicitacao_autorizacao": "Pedido de autorização",
    "contato": "Contato",
    "telefone": "Telefone",
    "periodo_tratamento": "Período de tratamento",
    "cobertura": "Cobertura",
    "rascunho_cadastro": "Rascunho de cadastro",
    "sessao_turno": "Sessão do turno",
    "alocacao": "Alocação na escala",
    "troca_pontual": "Troca de sessão",
    "extra_planejada": "Sessão extra",
    "ingestao": "Digitalização",
    "documento": "Documento",
    "modelo_documento": "Modelo de documento",
    "relatorio": "Relatório",
    "parametro": "Parâmetro",
    "instituicao": "Dados da clínica",
    "convenio": "Convênio",
    "municipio": "Município",
    "job_execucao": "Rotina do sistema",
    "carga_lote": "Carga inicial",
    "carga_linha": "Linha da carga",
    "requisicao_titular": "Pedido do titular",
}

# Rótulos dos campos das alterações e dos filtros.
CAMPOS: dict[str, str] = {
    "nome": "nome", "prontuario": "prontuário", "data_nascimento": "nascimento", "nascimento": "nascimento",
    "sexo": "sexo", "nome_mae": "nome da mãe", "cpf": "CPF", "cns": "CNS", "rg": "RG", "rg_orgao": "órgão do RG",
    "naturalidade_municipio": "naturalidade", "logradouro": "logradouro", "numero": "número",
    "complemento": "complemento", "bairro": "bairro", "municipio": "município", "cep": "CEP", "uf": "UF",
    "endereco": "endereço", "telefone": "telefone", "telefones": "telefones", "convenio": "convênio",
    "cep_verificado": "CEP conferido", "periodo_inicio": "início do tratamento", "inicio": "início",
    "fim": "fim", "tipo": "tipo", "ddd": "DDD", "parentesco": "parentesco", "responsavel": "responsável",
    "ativo": "ativo", "valor": "valor", "perfil": "perfil", "login": "login", "escala": "escala",
    "vigencia_inicio": "desde", "presente": "presença", "modelo": "modelo", "versao_modelo": "versão do modelo",
    "versao": "versão", "estado": "situação", "logotipo_sha256": "logotipo", "hash_sha256": "conferência do arquivo",
    "excecao_tratada": "exceção tratada", "aberta_no_cadastro": "aberta no cadastro", "carteirinha": "carteirinha",
    "data": "data", "competencia": "mês", "de": "de", "ate": "até", "evento": "evento", "local": "local",
    "decisao": "decisão", "comentario": "comentário", "motivo": "motivo",
}  # fmt: skip
# Campos que guardam o número de outro registro: aparecem como "paciente nº 12".
REFERENCIAS: dict[str, str] = {
    "paciente_id": "paciente", "periodo_id": "período", "contato_id": "contato", "usuario_id": "usuário",
    "ingestao": "digitalização", "sessao_id": "sessão",
}  # fmt: skip
# Campos que contam algo: "12 resultados".
CONTAGENS: dict[str, tuple[str, str]] = {
    "resultados": ("resultado", "resultados"), "quantidade": ("resultado", "resultados"),
    "linhas": ("linha", "linhas"), "linhas_p1": ("linha da planilha", "linhas da planilha"),
    "importados": ("paciente importado", "pacientes importados"), "excecoes": ("exceção", "exceções"),
    "presentes": ("presente", "presentes"), "ausentes": ("ausente", "ausentes"),
    "descartados": ("rascunho", "rascunhos"),
}  # fmt: skip
CRIACOES_SO_NOMES = 4  # a partir de tantos campos novos, a criação lista só os nomes dos campos, sem os valores
MAXIMO_NOMES = 7
MAXIMO_VALOR = 80
_DATA = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_INSTANTE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")


def operacao(codigo: str) -> str:
    """A frase da operação; o código, se não houver tradução."""
    return OPERACOES.get(codigo, codigo)


def area_da_operacao(codigo: str) -> str:
    prefixo = codigo.split(".", 1)[0]
    return next((nome for chave, nome, _ in AREAS if chave == prefixo), "Outras")


def opcoes_de_operacao() -> list[tuple[str, list[tuple[str, str]]]]:
    """A lista "O que foi feito": por área, a opção da área inteira (o prefixo) e as operações, em ordem de frase."""
    grupos = []
    for prefixo, nome, qualquer in AREAS:
        itens = sorted(((c, f) for c, f in OPERACOES.items() if c.startswith(prefixo + ".")), key=lambda i: i[1])
        grupos.append((nome, [(prefixo, qualquer), *itens]))
    return grupos


def entidade(nome: str) -> str:
    return ENTIDADES.get(nome, nome.replace("_", " ").capitalize())


def sobre(nome_entidade: str, entidade_id: str | None) -> str:
    """'Paciente nº 213', 'Trilha de auditoria'."""
    rotulo = entidade(nome_entidade)
    return f"{rotulo} nº {entidade_id}" if entidade_id else rotulo


def quando(instante: datetime) -> str:
    """No horário de Brasília (o instante é gravado em UTC, §12.2)."""
    return instante.astimezone(FUSO).strftime("%d/%m/%Y %H:%M:%S")


def _data_curta(texto: str) -> str:
    m = _DATA.match(texto)
    return f"{m.group(3)}/{m.group(2)}/{m.group(1)}" if m else texto


def valor(v: Any) -> str:
    """Um valor gravado, em texto de gente: vazio, sim/não, datas dd/mm/aaaa, listas pela quantidade."""
    if v is None or v == "":
        return "vazio"
    if isinstance(v, bool):
        return "sim" if v else "não"
    if isinstance(v, int | float):
        return str(v)
    if isinstance(v, list):
        return ", ".join(valor(i) for i in v) if len(v) <= 3 else f"{len(v)} itens"
    if isinstance(v, dict):
        return ", ".join(f"{CAMPOS.get(k, k)}: {valor(i)}" for k, i in v.items())
    texto = str(v)
    if _DATA.match(texto):
        return _data_curta(texto)
    if _INSTANTE.match(texto):
        try:
            return quando(datetime.fromisoformat(texto.replace("Z", "+00:00")))
        except ValueError:
            return texto
    if texto.upper() == texto and len(texto) <= 2 and texto.isalpha():  # sexo e afins: F, M
        return {"F": "feminino", "M": "masculino"}.get(texto, texto)
    return texto if len(texto) <= MAXIMO_VALOR else texto[: MAXIMO_VALOR - 1] + "…"


def _quantidade(v: Any, singular: str, plural: str) -> str:
    n = len(v) if isinstance(v, list | dict) else v
    if not isinstance(n, int):
        return f"{plural}: {valor(v)}"
    return f"{n} {singular if n == 1 else plural}"


def filtros(f: Mapping[str, Any], nomes_usuarios: Mapping[int, str] | None = None) -> str:
    """'Nenhum filtro' ou os filtros por extenso: período, quem, o que foi feito, sobre o quê."""
    if not f:
        return "Nenhum filtro"
    partes = []
    de, ate = f.get("de") or f.get("inicio"), f.get("ate") or f.get("fim")
    if de and ate:
        partes.append(f"período: {_data_curta(str(de))} a {_data_curta(str(ate))}")
    elif de:
        partes.append(f"a partir de {_data_curta(str(de))}")
    elif ate:
        partes.append(f"até {_data_curta(str(ate))}")
    for chave, v in f.items():
        if chave in ("de", "ate", "inicio", "fim") or v in (None, "", [], {}):
            continue
        if chave == "usuario_id":
            nome = (nomes_usuarios or {}).get(int(v)) if str(v).isdigit() else None
            partes.append(f"quem: {nome or f'usuário nº {v}'}")
        elif chave == "operacao":
            codigo = str(v)
            area = next((q for p, _, q in AREAS if p == codigo), None)
            partes.append(f"o que foi feito: {(area or operacao(codigo)).lower()}")
        elif chave == "entidade":
            partes.append(f"sobre: {entidade(str(v)).lower()}")
        elif chave == "entidade_id":
            partes.append(f"nº do registro: {v}")
        else:
            partes.append(f"{CAMPOS.get(chave, chave.replace('_', ' '))}: {valor(v)}")
    return "Filtros: " + "; ".join(partes)


def detalhes(alteracoes: str | None, motivo: str | None = None, nomes_usuarios: Mapping[int, str] | None = None) -> str:
    """As alterações `{campo: [antes, depois]}` em frases, separadas por ' · '. Na criação com muitos campos, só os
    nomes dos campos preenchidos; na mudança, 'campo: antes → depois'."""
    partes: list[str] = []
    dados: dict[str, Any] = {}
    if alteracoes:
        try:
            carregado = json.loads(alteracoes)
            dados = carregado if isinstance(carregado, dict) else {}
        except ValueError:
            partes.append(alteracoes)
    pares = {k: (p if isinstance(p, list) and len(p) == 2 else [None, p]) for k, p in dados.items()}
    if "formato" in pares:
        partes.append(f"formato {str(pares.pop('formato')[1]).upper()}")
    if "filtros" in pares:
        f = pares.pop("filtros")[1]
        partes.append(filtros(f if isinstance(f, dict) else {}, nomes_usuarios))
    for chave in list(pares):
        if chave in CONTAGENS:
            antes, depois = pares.pop(chave)
            partes.append(_quantidade(depois if depois is not None else antes, *CONTAGENS[chave]))
    referencias = [
        f"{REFERENCIAS[k]} nº {pares.pop(k)[1]}" for k in list(pares) if k in REFERENCIAS and pares[k][1] is not None
    ]
    novos = [k for k, (antes, _) in pares.items() if antes is None]
    if len(novos) >= CRIACOES_SO_NOMES and len(novos) == len(pares):
        nomes = [CAMPOS.get(k, k.replace("_", " ")) for k in novos]
        lista = ", ".join(nomes[:MAXIMO_NOMES])
        resto = f" e mais {len(nomes) - MAXIMO_NOMES}" if len(nomes) > MAXIMO_NOMES else ""
        partes.append(f"Preencheu {len(nomes)} campos: {lista}{resto}")
    else:
        for chave, (antes, depois) in pares.items():
            rotulo = CAMPOS.get(chave, chave.replace("_", " "))
            if antes is None:
                partes.append(f"{rotulo}: {valor(depois)}")
            else:
                partes.append(f"{rotulo}: {valor(antes)} → {valor(depois)}")
    partes.extend(referencias)
    if motivo:
        partes.append(f"Motivo: {motivo}")
    texto = " · ".join(partes)
    return texto[:1].upper() + texto[1:] if texto else ""
