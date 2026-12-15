re# Transição — Sistema de Apoio à Recepção (SAR)

**Data:** 2026-10-06
**Finalidade:** ponto de partida da Macroentrega IV (Codificação e verificação) em um chat novo ou no
Claude Code. Resume o estado do projeto, o que foi decidido no design e a ordem de construção. Os
documentos completos continuam sendo a referência.

---

## 1. O projeto em uma página

Sistema de apoio à recepção do Centro de Uro-Nefrologia de Jataí-GO, clínica de hemodiálise. Substitui o
cadastro em planilhas Excel. **Não é prontuário eletrônico.** Implantação real, em produção, conduzida
pelo SWEBOK v4.0 e pela legislação brasileira, com atenção central à LGPD: todo o cadastro é dado
pessoal sensível de saúde.

- Cerca de 146 pacientes. Três turnos por dia — primeiro (06:00–10:00), segundo (11:00–15:00) e terceiro
  (16:00–20:00) —, em dois grupos de dias (segunda, quarta e sexta; terça, quinta e sábado), inclusive
  em feriados. Na interface, os turnos se chamam primeiro, segundo e terceiro, e a escala, "Primeiro turno (seg, qua,
  sex)"; os códigos de escala (1-seg a 3-ter) ficam no banco (DD-75, DD-140).
- Cinco perfis: recepção, administração, visualizador, TI e enfermagem.
- Desenvolvido e mantido pelo TI da clínica — uma pessoa só.
- Convive com o Sistema de Controle de Estoque (SCE), que passará para o mesmo servidor dedicado.
- Entrega integral, sem faseamento. A coordenação não tem restrição de prazo.

## 2. Estado das macroentregas

| Macroentrega | Situação | Documento de referência |
|---|---|---|
| I — Requisitos | Concluída. ERS em assinatura, com as decisões DEC-57 a DEC-73 incorporadas antes da assinatura | `fase3-ers-v1_0.md` (ERS-002 v1.0) |
| II — Arquitetura | Aprovada; revisada na Macroentrega III | `DAS_recepcao-v1_1.md` |
| III — Design detalhado | **Concluída e aprovada em 2026-10-06** | `DDS_recepcao-v1_1.md`, `PT_recepcao-v1_1.md` (as v1.0 aprovadas ficam no histórico do Git) |
| IV — Codificação e verificação | **Em andamento:** incrementos 0 a 6 na `main`; o 7 concluído na branch `incremento-7` (§5) | `DDS_recepcao-v1_1.md`, `PT_recepcao-v1_1.md`, `comandos.md` |

## 3. O que a Macroentrega III entregou

### 3.1 Documentos

Registro do que foi entregue. As versões 1.0, o roteiro e o pacote do teste R-34 saíram do repositório depois
de incorporados (estão no histórico do Git); os documentos em uso são os de `docs/`.

| Documento | Conteúdo |
|---|---|
| DDS_recepcao v1.0 | Decisões DD-01 a DD-80; convenções transversais (§3); catálogo de operações e matriz de permissões (§4); design tático de MOD-01 a MOD-11 (§5 a §15); esquema físico (§12.4); protocolo do agente (§8.5); limites de processamento (§10.1) |
| PT_recepcao v1.0 | Estratégia por nível e técnica; cerca de 60 casos por área de risco; corpus hostil; desempenho; recuperação; acessibilidade; integração contínua em 11 etapas; homologação |
| DAS_recepcao v1.1 | Arquitetura atualizada com tudo o que o design mudou |
| ERS-002 v1.0 | Atualizada antes da assinatura: DEC-57 a DEC-73, RF-922 novo, RF-303 removido |
| ROTEIRO_R34 | Teste do agente de captura, executado com sucesso na estação da recepção |

### 3.2 Código já pronto, testado, para o repositório

| Artefato | Destino no repositório | Verificação feita |
|---|---|---|
| `nucleo/*.py` | `sar/nucleo/` | Contexto, erros, eventos, unidade de trabalho, parâmetros e portas; importado e exercitado |
| `importlinter.ini` | `.importlinter` (raiz) | 25 contratos; mantidos no esqueleto; violações de teste detectadas |
| `0001_esquema_inicial.py`, `0002_dados_fixos.py`, `env.py` | `sar/modulo_08_dados/migracoes/` | 40 tabelas; migração, reversão e nova migração em MySQL 8.0 |
| `usuarios_banco.sql` | `sar/modulo_08_dados/` | Usuários por processo, privilégio por tabela e coluna |
| `verificar_esquema.sh` | `scripts/` | 24 verificações de invariantes e privilégios, todas passando |
| `verificar_rastreabilidade.py` | `scripts/` | Lê os 258 itens da ERS; aponta lacunas e requisitos removidos |
| `prototipo-sar.zip` | `docs/prototipo/` (referência) | Telas e guia de componentes; tokens de cor e tipografia em `src/sar.css` |
| `teste-r34.zip` | `agente_captura/` (ponto de partida) | WIA, vidro e alimentador no Brother DCP-1610NW |

## 4. Decisões que mais mudam o código

As DD completas estão no DDS, §2.1. As que um desenvolvedor precisa ter em mente desde o primeiro dia:

| ID | Decisão |
|---|---|
| DD-02 | Portas no núcleo e raiz de composição: um módulo nunca importa outro que dependa dele |
| DD-03, DD-71 | Cadeia de auditoria serializada pela trava da cabeça no banco; id atribuído pela aplicação; serialização canônica |
| DD-12 | Modelos ORM com `lazy="raise"`; regras de negócio em funções puras |
| DD-16 | Fronteiras verificadas pelo `import-linter` a cada alteração |
| DD-22 | CPF e CNS com dígito inválido não são gravados |
| DD-23, DD-24 | Sessão de turno derivada do relógio; presenças só materializadas na confirmação |
| DD-25, DD-29 | Pareamento automático calculado pela `CompensacaoEngine`, função pura testada por propriedades |
| DD-42 | Documentos por modelo .docx com variáveis de lista fechada, convertidos por LibreOffice sem rede |
| DD-58 | Um usuário de banco por processo, com privilégio por tabela e coluna |
| DD-73 | Parâmetros declarados e lidos pelo núcleo |
| DD-76 | Tela inicial integra o ciclo da sessão; presentes e faltantes em quadros de cartões |
| DD-77 | Agente converte a página de BMP para PNG em memória e envia página por página |
| DEC-57 | Mínimo para salvar o paciente: nome, data de início e prontuário |
| DEC-61 | Anulação de cadastro descarta tudo o que está vinculado, na aprovação da administração |
| DEC-67, DEC-68 | Confirmação liberada na última hora do turno; sistema disponível das 05:00 às 20:00 |
| DEC-73 | Instituição que encaminhou o paciente não é registrada |

## 5. Ordem de construção

Incrementos curtos, cada um entregue com seus testes e com o pipeline verde. A ordem segue dependência e
risco: a fundação primeiro; depois o que vira faturamento e o que guarda documento de vinte anos.

| # | Incremento | Conteúdo | Pronto quando |
|---|---|---|---|
| 0 | Fundação | Repositório; Docker Compose de desenvolvimento; núcleo; MOD-08 (unidade de trabalho, repositórios, migrações); relógio e cifra; pipeline de integração contínua; fábrica de dados fictícios; script de rastreabilidade | Pipeline completo verde num serviço vazio; `verificar_esquema.sh` dentro do pipeline |
| 1 | Acesso e auditoria | MOD-01 (login, sessão, matriz de permissões, cadeia de auditoria, autorizações, usuários); valores de parâmetros do MOD-06; layout base das telas | CT-ACE e CT-AUD passando; cadeia íntegra sob 100 operações concorrentes |
| 2 | Cadastro | MOD-02 com rascunho, tríade, CEP, contatos e telefones, eventos, anulação; telas de cadastro | CT-CAD passando; cadastro completo cronometrado com dados fictícios |
| 3 | Operação | MOD-03: primeiro a `CompensacaoEngine` com testes por propriedade; depois escalas da enfermagem e a tela inicial com o ciclo da sessão | CT-FRQ passando; tela inicial no Playwright, inclusive arraste e teclado |
| 4 | Documentos | MOD-04: pipeline, quarentena, cofre, conferência, versões, retenção; agente de captura empacotado | CT-DOC passando, com o corpus hostil; captura real até a conferência dentro de 30 s |
| 5 | Emissão, relatórios e titular | MOD-05 (modelos .docx, conversor, relatórios, exportação) e MOD-11 | CT-EMI e CT-REL passando; modelos iniciais a partir dos formulários em branco da clínica (DEC-76) |
| 6 | Pendências e jobs | MOD-07 e MOD-09; backup pelo sistema operacional registrado como job | Matriz de pendências igual à da ERS (DD-55); jobs com trava e intervalo máximo |
| 7 | Carga inicial | MOD-10 com planilhas sintéticas que reproduzem os defeitos reais | CT-MIG passando; contagem fecha em toda simulação |
| 8 | Homologação e go-live | Servidor provisório ou dedicado; desempenho com base de volume; ensaios de recuperação; ZAP e ASVS; roteiros com as usuárias; carga real; conferência amostral; decisão do R-43 (scanner pela rede ou agente à prova de leigo, DAS §8); ata | Critérios da §9.2 do PT_recepcao |

**Andamento (02/12/2026).** Incrementos 0 a 7 concluídos e na `main` (o 7 pelo PR #8, em 24/11/2026). Atual:
**Incremento 8** (homologação e go-live), na branch `incremento-8`.

- **Incremento 8:** em etapas, cada uma parando para revisão: (1) abertura; (2) telas na largura total e (3) histórico
  de saídas, as duas da próxima rodada de `pendencias.md` (a 3 suspensa em 26/11/2026, à espera da gestão); (4) preparação da
  homologação no código: decisão e implementação do R-43, roteiro e evidência dos requisitos de inspeção, análise e
  demonstração em `testes/verificacao_manual.md`, ZAP e ASVS em desenvolvimento; (5) homologação no ambiente (`pendencias.md`, "Da
  carga inicial"; PT §6.4 e §9), que depende da clínica e do jurídico (PJ-05 e PJ-06 bloqueiam o go-live). **Etapa 1
  concluída:** os cinco requisitos "T" que ainda não tinham teste marcado ganharam as marcas e, onde faltava, o teste:
  RF-110 (sexo gravado, lido, alterado com auditoria e recusado fora de F e M pelo banco), RF-401 (as seis escalas da
  tabela fixa), RF-505 (a classificação de cada sessão só pelos registros), RF-702 (antimalware) e RF-705 (catálogo fixo
  de tipos e documento guardado com o tipo). Rastreabilidade: 174 de 256 requisitos verificados, nenhum "T" sem teste.
  Os 82 sem verificação nenhuma, na maioria de inspeção, análise, demonstração ou medida no ambiente, precisam zerar
  antes da entrada na homologação (PT §11), pela etapa 4. **Etapa 2 concluída** (maquete aprovada em 26/11/2026): as 14
  telas listadas em `pendencias.md`, mais o novo usuário e o cartão de boas-vindas do início, preenchem a largura, com arranjo em
  colunas na tela larga: o pedido ao lado da decisão (autorização) e da ação (anular, pedido do titular); situação,
  perfil e ações lado a lado (usuário); cabeçalho ao lado do logotipo, com os campos em quatro colunas (dados da
  clínica); trocas ao lado das extras (escalas do paciente); o paciente de destino numa coluna à direita (digitalizar,
  foto, conferência) e as páginas lado a lado (conferência, ver documento). No digitalizar, o botão fica numa coluna
  logo depois de "Onde está o papel". `pagina-documento` e `video-camera` perderam o limite de largura. **Eliminação do
  cadastro ao fim da guarda** (pedido da homologação, 30/11/2026; DEC-77, DD-120, RF-112, CT-CAD-08): vencidos os vinte
  anos do último registro, a pendência 21 leva a administração à tela dos cadastros ao fim da guarda, onde ela aprova; o
  job diário `eliminacao_cadastros` (20h45) elimina na execução seguinte, conferindo o prazo de novo, e desfaz a
  aprovação se o paciente voltou. Saem os dados pessoais, contatos, telefones e documentos restantes; períodos, eventos
  e presenças ficam, sem identificação. Migração 0010; o `sar_worker` ganhou UPDATE só nas colunas pessoais do paciente.
  **Relatórios de cadastro por período** (pedido da homologação, 30/11/2026; DEC-78, DD-121, CT-REL-04): cidade,
  convênio, faixa etária e sexo contam, uma vez cada, os pacientes em tratamento em algum dia do período (padrão: o mês
  corrente até hoje), sem data de referência nem modo do convênio; a faixa etária traz a média de idade; o seletor de
  período ganhou "Últimos 7 dias" e "Desde a implantação", que mostra todos os que já passaram pelo sistema. A ocupação
  por escala continua numa data. **Etapa 4, frente A: R-43 encerrado** (02/12/2026; DEC-79, DD-122, CT-DOC-11 a 16): a
  Brother DCP-L2540DW, nova máquina da recepção, digitaliza pela rede por WSD (vidro, uma página em 15,8 s; alimentador,
  duas em 26,8 s; não fala eSCL nem responde à sondagem com o tipo de scanner). O servidor passa a procurar e acionar o
  scanner pelo WSD ou pelo eSCL, e o agente da estação sai. A única configuração é a faixa da rede
  (`SAR_SCANNER_REDE`); a recepção escolhe o aparelho na tela e dá um apelido, ligado ao `urn:uuid` do aparelho, que
  não muda com o IP nem do Wi-Fi para o cabo. Risco do HTTP sem cifra na rede local aceito; o scanner fica no cabo,
  pelo switch. Feito em duas paradas: documentos e servidor (busca, apelidos, captura que alimenta a mesma ingestão,
  migração 0011, permissões `documento.scanner.*`); depois a tela (campo "Scanner" na digitalização, com o último usado
  marcado por cookie e nenhum endereço de rede à vista; tela "Scanners", em que recepção e administração renomeiam e
  recepção, administração e TI removem) e a saída do agente (`agente_captura/`, seus testes, `INSTALACAO_AGENTE.md`,
  `SAR_AGENTE_PORTA` e a exceção da CSP). Fica para a homologação medir a captura em tons de cinza pela rede contra o RNF-208 (§8.5 do DDS).
  **Etapa 4, frente C: ZAP e ASVS em desenvolvimento** (02 a 07/12/2026; DD-123 a DD-125, DEC-80, CT-ACE-08):
  varredura básica do ZAP 2.17.1, sem sessão e com cada um dos cinco perfis, sem nenhum alerta de risco médio ou alto
  (`docs/zap-desenvolvimento.md`); corrigidos `Permissions-Policy`, os cabeçalhos `Cross-Origin-*`, `X-Frame-Options`
  e o cabeçalho `Server` do Waitress (DD-123). Lista do ASVS 4.0.3 nível 2 preenchida (`docs/asvs-nivel2.md`). Os 12
  itens que não atendiam foram decididos com o usuário: senha de 8 caracteres com maiúscula e especial obrigatórios,
  olho e medidor de força, SBOM no CI, e como risco aceito o segundo fator, o aviso ao usuário, o pepper e a memória
  do Python (DD-124); alerta de atividade incomum para o TI, com pendência nova e migração 0012 (DEC-80, DD-125).
  Ficam para a homologação 13 itens do ASVS (TLS, HSTS e `Server` no Caddy, disco cifrado, relógio) e o ZAP de novo
  contra o servidor real (comandos.md, seção 6).
  **Etapa 4, frente B: verificação dos requisitos sem evidência** (07/12/2026; DEC-81): dos 82, 13 ganharam a marca
  em testes que já os cobriam ou em testes novos (INV-10 tentando violar o banco, RN-02 com a captura depois do óbito,
  RF-1001 com os cinco perfis); 20 foram verificados por inspeção ou análise em `testes/verificacao_manual.md`; 48
  ficaram com roteiro pronto para a homologação (desempenho com a base de volume, backup e restauração, rede, TLS,
  estações, nobreak e cronometragem com as usuárias). O `verificar_rastreabilidade.py` passa a contar só a linha com
  evidência: 208 de 257 verificados. A RNF-301 foi emendada para o MySQL 9.7 LTS (DEC-81). A RNF-803, que estava sem
  estrutura, foi implementada (DD-126, migração 0013): o menor de 18 anos tem um contato escolhido como responsável
  legal (o primeiro cadastrado, até a troca explícita), anunciado na ficha, no cadastro e na ficha impressa; remover o
  responsável do menor exige escolher o novo, e o único contato não sai.
  **Otimização da interface, barra superior** (10/12/2026; DD-127): o menu lateral e a faixa branca de identificação
  deram lugar a uma barra superior única, escolhida entre quatro maquetes: navegação do dia a dia com ícones e o número
  de urgências no item Pendências, configuração, acesso e sistema no "Mais", data e hora da clínica e o botão do usuário
  com Trocar senha e Sair; abaixo de 1024 px, menu de três traços. O título da tela desceu para o conteúdo. De passagem,
  os quadros de presentes e faltantes ganharam nome único quando há mais de uma sessão na tela (axe, landmark-unique), e
  o guia de componentes deixou de jogar as últimas seções para fora da coluna (um `</div>` a mais na amostra do mês).
  O TI passou a começar na trilha de auditoria, com os sete itens dele na barra, sem o "Mais" nem o Início (DD-128).
  Na tela de parâmetros, cada perfil vê só os que altera, sem a coluna "Quem altera" (DD-129).
  Nas escalas, a enfermagem marca linhas de "Sem alocação" e as move em lote, arrastando ou pelo "Mover para"; a
  página rola sozinha durante o arraste, e o que não foi salvo fica num rascunho só da aba (DD-130).
  Na lista de pacientes, a busca subiu para a linha do título, e os títulos de Nome, Prontuário e Nascimento ordenam
  a lista inteira, em ordem crescente, no banco (DD-131).
  Na tela inicial, cada sessão ganhou busca por nome ou prontuário na linha do título; o título passou a ser o dia, as
  datas de outros dias levam o dia da semana e a pendência de documento virou "Escanear documento" (DD-132).
  Na tela de relatórios, um painel de indicadores em gráficos, com os mesmos números dos relatórios e as mesmas
  permissões, o detalhe das ausências num pop-up e o PDF para a administração (DEC-82, RF-923, DD-133, CT-REL-05).
  Na navegação, trilha clicável com "Voltar" ao pai em toda tela filha, abas presas na ficha, busca rápida de paciente
  na barra (também pela tecla "/"), "Pular para o conteúdo", aviso padronizado depois de salvar, a lista de pacientes
  que volta onde parou (o Sair apaga) e o título da aba sem o nome do paciente (DD-134).
  No calendário de datas, o mês e o ano do título abrem a lista de meses e a de anos, o que encurta o caminho até uma
  data de nascimento antiga (DD-135).
  Na trilha de auditoria, as operações, os registros e os detalhes em frases, a hora de Brasília, filtros por listas e
  o download em CSV e texto (e JSON para o TI) (DEC-83, RF-1012, DD-136, CT-AUD-07).
  Os textos da tela deixam de citar códigos de requisito, decisão e formulário; os nomes dos tipos de documento mudam
  pela migração 0014 (DD-137).
  A marca do SAR (o símbolo da clínica com o rim em vinho e "SAR") no ícone da aba, na barra, na tela de entrada e no
  cabeçalho dos PDFs de relatório e de indicadores (DD-138).
  O "Mais" da barra mostra só os três pontos (DD-139).
  Na tela de Escalas, os seis turnos em cartões de altura fixa, com a lista de nomes rolando por dentro e carregando
  aos poucos; a busca geral com os achados abaixo do campo; a janela do paciente para mudar de escala, registrar troca e
  extra; a ciência e quem está sem escala no alto, só quando há; o nome da escala por extenso, sem código (DD-140).
  Na ficha do paciente, o cabeçalho no cartão das abas, presas sob a barra; "Dados e tratamento" numa aba só; as
  partes "Documentos digitalizados" e "Imprimir"; telefones e contatos sem as setas (DD-141).
  Em Modelos de documento, a grade de duas colunas com a primeira página da versão em uso em cada cartão e as variáveis
  só pelo nome de uso (DD-142).

- **Incremento 7:** encerrado na `main` (PR #8, mesclado em 24/11/2026). CT-MIG-01 a 05 passando (PT §4.7), RF-1101
  a RF-1108 com teste. MOD-10 com o extrator dirigido por rótulo, a partir do extrator de referência da fase 1
  (`docs/extrator_p1.py`, `docs/fase1-*.md`), a simulação que desfaz tudo e deixa só o relatório, a efetivação única e
  o terminal do TI só com contagens (`sar carga`, comandos.md §10). Na aplicação: relatório de exceções e avisos com o
  tratamento, conferência amostral lado a lado e aceite da administração com o número de ativos contado pela recepção.
  Migração 0009; dependência `openpyxl==3.1.5` (AD-22); planilhas sintéticas com os defeitos reais
  (`scripts/gerar_planilhas_sinteticas.py`). Ensaio em desenvolvimento: 146 fichas simuladas em 2,7 s, numa transação,
  com a conta fechando. Decisões do incremento: DD-113 (TI identificado no terminal, sem sessão) e DD-114 (papel de
  cada planilha, exceção de linha e aviso de campo); no uso, DD-115 (metadados da imagem fora da busca de outros
  formatos no logotipo), DD-116 (CEP único do município confirmado pela recepção), DD-117 (cruzamento da P1 com a P4
  pelo CPF, pelo CNS e pelo nome, completando todo campo vazio), DD-118 (cadastro pela tela a partir da exceção da
  carga, já preenchido, com baixa automática ao salvar) e DD-119 (solução da exceção por seletor, com a tríade do
  cadastro conferida com a da ficha).

- **Incremento 6:** CT-PEN-01 a 05 e CT-JOB-01 a 07 passando (PT §4.10). MOD-07 com a matriz única igual à da ERS
  (DD-55), as 19 fontes ligadas, a tela de pendências, a contagem no início e as pendências de cada paciente nos
  cartões do turno e na ficha. MOD-09 com o APScheduler no worker, trava no banco, registro de cada execução, cursor
  das rotinas da madrugada (migração 0008) e a tela de jobs do TI, só leitura. Backup e cópia para o pen drive pelo
  sistema operacional, registrados como job (`scripts/servidor/`, DD-62). Decisões do incremento: DD-111 (alarme de
  disco por parâmetro, 85%) e DD-112 (execução manual de job só pela linha de comando do servidor).
- **Incremento 5:** CT-EMI-01 a 03 e CT-REL-01 a 03 passando; modelos iniciais (DOC-02, DOC-03, DOC-04, DOC-07 e
  crachá) a partir dos formulários da clínica, embutidos como versão 0 (DD-103). Decisões do incremento: DD-103 a
  DD-110 e a emenda DEC-76.
- **RNF-206, ensaio em desenvolvimento** (10/11/2026, conversor local, cinco emissões de cada): de 0,21 s a 0,36 s
  de mediana por modelo .docx, 0,70 s no pior caso; PDF em leiaute fixo pelo WeasyPrint, 0,13 s. A medição que vale
  é a da homologação, com a base de volume e na rede da clínica (PT §6).
- **Seguem para depois:** a medição dos 30 s da captura na estação (Incremento 4) e a decisão do R-43 sobre o agente
  de captura, ambas na homologação (Incremento 8; o R-43 foi encerrado em 02/12/2026 pela DD-122). O backup real (restic, systemd e Docker no Ubuntu) e o primeiro
  ensaio de restauração também ficam para a homologação (PT §6.4).

**Regra de cada incremento:** nenhum requisito sai do incremento sem teste marcado com
`@pytest.mark.requisito(...)`. O relatório de rastreabilidade mostra o que falta e vai zerando.

## 6. Como começar o repositório

Feito no Incremento 0. Para preparar uma máquina nova, siga `docs/comandos.md` (seções 1 e 2). O arquivo
`dados/municipios_ibge.csv` já está no repositório; para regerá-lo, `comandos.md`, seção 8.

**Ferramenta usada na construção:** Claude Code, trabalhando no repositório, com os documentos de `docs/` como
referência. Um chat no Projeto continua útil para decisões e revisões.

## 7. Pendências abertas

Em `docs/pendencias.md`, o lugar único das pendências do projeto (desde 08/12/2026).

## 8. Como trabalhamos

- Documentos em português, no padrão da casa; o `.md` é a fonte versionada no Git. O `.docx` da ERS e
  da DAS é gerado quando preciso (assinatura, envio) e não fica no repositório; o DDS e o plano de testes ficam só
  em `.md`.
- **Durante o desenvolvimento não se registram versões.** Depois da aprovação, qualquer mudança gera nova
  versão do documento.
- Tecnologias na versão estável mais recente, linha LTS onde existir; versões exatas fixadas no arquivo
  de dependências e nas imagens.
- **Nenhum dado real de paciente em arquivos de trabalho, testes, issues ou capturas de tela.** Dados
  fictícios sempre; planilhas sintéticas para a carga.
- Decisões numeradas e rastreáveis. Mudança em requisito aprovado passa por emenda; mudança de design
  vira DD nova no DDS, e o que afeta a arquitetura entra numa nova versão da DAS.
- O sistema registra o que aconteceu; quem decide é a clínica: alertas e sinalizações, não bloqueios,
  salvo onde a ERS exige.
- Interface: CSP estrita, sem código inline; estado visual só por atributo; componente novo entra
  primeiro no guia de componentes.

## 9. Últimos identificadores em uso

| Família | Último | Família | Último |
|---|---|---|---|
| RF | RF-1012 (e RF-923 e RF-112; RF-303, RF-806 e RF-807 removidos) | DEC | DEC-83 |
| RNF | RNF-628 | AD | AD-27 |
| SEG | SEG-31 | DD | DD-142 |
| QAS | QAS-15 | P (pontos validados) | P-29 |
| INV | INV-15 | R (riscos) | R-43 |
| MOD | MOD-11 | DOC | DOC-07 |
| CT (casos de teste) | por área: CT-FRQ-10, CT-AUD-07, CT-ACE-08, CT-CAD-08, CT-DOC-16, CT-EMI-03, CT-REL-05, CT-MIG-05, CT-PEN-05, CT-JOB-07 | PJ | PJ-08 |
