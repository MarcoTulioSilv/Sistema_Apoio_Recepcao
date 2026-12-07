# ASVS 4.0.3, nível 2 — lista de verificação do SAR

Lista de verificação de segurança da aplicação exigida pelo PT §6.1 antes do go-live, preenchida em desenvolvimento na etapa 4C do Incremento 8 (02 a 07/12/2026), junto com a varredura básica do ZAP. Itens e numeração do OWASP ASVS 4.0.3 (CSV oficial), só os de nível 2; o texto de cada item está resumido em português. A evidência cita a decisão (DD, AD, DEC), o requisito ou o teste; "Na homologação" é o que depende do servidor real e se confere lá.

## Resumo

| **Situação** | **Itens** |
|---|---|
| Atende | 165 |
| Parcial | 31 |
| Risco aceito | 8 |
| Não atende | 0 |
| Na homologação | 13 |
| Não se aplica | 42 |
| **Total** | **259** |

**O que não atende:**

Nenhum item: o que não atendia foi resolvido (DD-123 a DD-125) ou virou risco aceito (DD-124).

**Riscos aceitos** (decisões da DD-124):

- **V2.1.1** — Senha de no mínimo 12 caracteres: Mínimo de 8 mantido (DD-83, DD-124), com maiúscula e especial obrigatórios; compensado por bloqueio progressivo e rede só local.
- **V2.1.9** — Sem regra de composição: Maiúscula e caractere especial obrigatórios, por decisão da clínica (DD-124).
- **V2.2.3** — Aviso ao usuário após mudança de credencial: Só na trilha de auditoria: as usuárias não têm e-mail no sistema (DD-124).
- **V2.3.2** — Suporte a chave física (U2F, FIDO): Sem segundo fator: acesso só pela rede local (DD-124).
- **V2.4.5** — Segunda derivação com sal secreto (pepper): Sem pepper: o segredo ficaria no mesmo servidor do banco, o backup já é cifrado, e perdê-lo obrigaria todas as senhas a serem redefinidas (DD-124).
- **V2.5.5** — Aviso quando o fator de autenticação muda: Só na trilha de auditoria (DD-124).
- **V4.3.1** — Segundo fator nas funções administrativas: Sem MFA: o SAR só é alcançável na rede local da clínica (RF-1007, RNF-619; DD-124).
- **V8.3.6** — Apagar dado sensível da memória: Limitação do Python: texto é imutável e não se zera de forma confiável; a memória é liberada normalmente, sem estouro, e só quem já administra o servidor conseguiria copiá-la (DD-124).

**Varredura do ZAP:** ver `docs/zap-desenvolvimento.md`.

## V1 — Arquitetura, design e modelagem de ameaças

| **Item** | **O que pede** | **Situação** | **Evidência no SAR** |
|---|---|---|---|
| V1.1.1 | Ciclo de desenvolvimento seguro | Atende | Fases ERS → DAS → DDS → PT; CI com ruff, mypy, import-linter, bandit, pip-audit e gitleaks (PT §8) |
| V1.1.2 | Modelagem de ameaças a cada mudança | Parcial | Riscos R-xx no DAS e decisões DD com justificativa; não há modelagem formal por mudança |
| V1.1.3 | Restrições de segurança nas funcionalidades | Atende | Matriz de permissões por operação (DDS §4), com teste que a compara ao documento |
| V1.1.4 | Fronteiras de confiança e fluxos documentados | Atende | DAS §7 (topologia, firewall), DDS §8 (ingestão), DD-104 (conversor isolado), DD-122 (scanner) |
| V1.1.5 | Arquitetura e serviços remotos analisados | Atende | DAS: módulos, AD-01 a AD-25; serviços remotos só CEP (DD-88) e scanners da faixa (DEC-79) |
| V1.1.6 | Controles centralizados e reutilizáveis | Atende | PermissionGuard único, unidade de trabalho com auditoria, conferência de origem no app (DD-84) |
| V1.1.7 | Guia de codificação segura para quem desenvolve | Atende | CLAUDE.md (regras inegociáveis) e DDS §3 (convenções) |
| V1.2.1 | Contas de sistema operacional com privilégio mínimo | Na homologação | Processos em contêiner e serviços systemd próprios (DAS §7); conferir no servidor |
| V1.2.2 | Comunicação entre componentes autenticada, com privilégio mínimo | Atende | Um usuário de banco por processo, com GRANT por tabela e coluna (DD-58), conferido pelo verificar_esquema.sh |
| V1.2.3 | Um mecanismo de autenticação único e conhecido | Atende | Login com senha bcrypt e sessão no servidor (§5.2 do DDS); falhas na trilha |
| V1.2.4 | Mesma força em todos os caminhos de autenticação | Atende | Um só caminho (tela de login); o terminal do TI usa o mesmo serviço (DD-113) |
| V1.4.1 | Controle de acesso no servidor | Atende | Toda operação confere permissão no serviço (regra 8 do CLAUDE.md, AD-20) |
| V1.4.4 | Mecanismo único de controle de acesso | Atende | PermissionGuard sobre a matriz única do DDS §4 |
| V1.4.5 | Permissão por funcionalidade, distribuída por perfil | Atende | Matriz por operação e condição (DDS §4); perfis só agrupam |
| V1.5.1 | Regras de entrada e saída por tipo de dado e lei | Atende | ERS (SEG-01 a SEG-31, LGPD), DD-10 (auditoria minimizada), DD-81 (log por lista permitida) |
| V1.5.2 | Sem serialização com cliente não confiável | Atende | Só formulário e JSON simples; nada de pickle ou objetos serializados |
| V1.5.3 | Validação na camada de serviço | Atende | Toda validação existe no serviço; o JavaScript só adianta o aviso (CLAUDE.md, Interface) |
| V1.5.4 | Codificação de saída perto do interpretador | Atende | Jinja2 com escape automático; docxtpl em ambiente isolado com escape |
| V1.6.1 | Política de gestão de chaves | Parcial | Chave mestra com HKDF e chave por documento (envelope, DAS §5); custódia dupla (DAS §7.4); sem política formal NIST 800-57 |
| V1.6.2 | Chaves e segredos em cofre | Parcial | Segredos em arquivos do Docker secrets, fora do Git; sem cofre dedicado |
| V1.6.3 | Chaves e senhas substituíveis, com recifragem | Parcial | Senhas de banco trocáveis; recifragem do cofre com chave mestra nova não tem rotina pronta |
| V1.6.4 | Nenhum segredo no cliente | Atende | O navegador só recebe o cookie de sessão e o token de uso único da ingestão |
| V1.7.1 | Formato de log comum | Atende | Uma linha JSON por evento, lista permitida de campos (DD-81) |
| V1.7.2 | Logs enviados a sistema remoto | Parcial | Logs do Docker com rotação no servidor; sem envio remoto (servidor único na clínica) |
| V1.8.1 | Dados sensíveis identificados e classificados | Atende | Todo dado de paciente é sensível de saúde (LGPD art. 11); ERS e DDS tratam por classe |
| V1.8.2 | Requisitos de proteção por nível | Atende | Cifra do cofre (RNF-604), retenção (MOD-04, DD-120), minimização na trilha e no log |
| V1.9.1 | Comunicação cifrada entre componentes | Parcial | Estação–servidor por TLS (AD-08); banco, ClamAV e conversor na rede interna do mesmo servidor, sem TLS; scanner por HTTP (risco aceito, DD-122) |
| V1.9.2 | Autenticidade nos dois lados | Parcial | TLS com autoridade interna nas estações (AD-08); componentes internos no mesmo host |
| V1.10.1 | Controle de versão com rastreabilidade | Atende | Git no GitHub, commits citando DD/RF/CT, PR por incremento |
| V1.11.1 | Componentes documentados pela função | Atende | DAS §4 (módulos MOD-01 a MOD-11) e contratos do DDS |
| V1.11.2 | Fluxos críticos sem estado compartilhado fora de sincronia | Atende | Sessão e permissão no banco, por transação; concorrência otimista (DD-17) e travas explícitas (DD-87) |
| V1.12.2 | Arquivos enviados servidos de forma segura | Atende | Documento sempre reconstruído como imagem JPEG, com nosniff e no-store (SEG-19); CSP estrita |
| V1.14.1 | Segregação por firewall e proxy | Na homologação | Caddy como único ponto de entrada, firewall do DAS §7.3, conversor sem saída (DD-104); conferir no servidor |
| V1.14.2 | Binários assinados para dispositivos remotos | Não se aplica | Não há mais software nas estações: o agente saiu (DD-122) |
| V1.14.3 | Pipeline avisa de componente desatualizado ou inseguro | Atende | pip-audit no CI (etapa 4) |
| V1.14.4 | Pipeline verifica a implantação segura | Parcial | CI verifica código e esquema (verificar_esquema.sh); a implantação no servidor é manual, com roteiro |
| V1.14.5 | Isolamento das partes perigosas | Atende | Leitura e reconstrução em subprocesso com limites (SEG-10), conversor em rede sem saída (DD-104), ClamAV separado |
| V1.14.6 | Sem tecnologia de cliente obsoleta | Atende | Só HTML, CSS e JavaScript próprios |

## V2 — Autenticação

| **Item** | **O que pede** | **Situação** | **Evidência no SAR** |
|---|---|---|---|
| V2.1.1 | Senha de no mínimo 12 caracteres | Risco aceito | Mínimo de 8 mantido (DD-83, DD-124), com maiúscula e especial obrigatórios; compensado por bloqueio progressivo e rede só local |
| V2.1.2 | Aceitar ao menos 64 e recusar mais de 128 | Parcial | Aceita até 64 caracteres e 72 bytes (limite do bcrypt): 64 caracteres acentuados podem passar de 72 bytes |
| V2.1.3 | Sem truncar a senha | Atende | Acima de 72 bytes é recusada, não truncada (DD-83) |
| V2.1.4 | Qualquer caractere Unicode imprimível | Atende | Sem regra de caracteres; o limite é só o de tamanho |
| V2.1.5 | O usuário troca a própria senha | Atende | Tela "Trocar senha" (acesso.senha.trocar_propria) |
| V2.1.6 | Troca exige a senha atual | Atende | Campo "Senha atual" obrigatório, conferido no serviço |
| V2.1.7 | Conferir contra senhas vazadas | Parcial | Lista local curta de senhas comuns, sequências e repetições (DD-83); não a lista de 10 mil |
| V2.1.8 | Medidor de força da senha | Atende | Barra de força e exigências com a bola verde na senha nova (DD-124, senha.js) |
| V2.1.9 | Sem regra de composição | Risco aceito | Maiúscula e caractere especial obrigatórios, por decisão da clínica (DD-124) |
| V2.1.10 | Sem troca periódica nem histórico | Atende | Não há |
| V2.1.11 | Colar e gerenciador de senhas permitidos | Atende | Campos comuns com autocomplete current-password e new-password |
| V2.1.12 | Opção de ver a senha digitada | Atende | Olho dentro de cada campo de senha (DD-124, senha.js) |
| V2.2.1 | Defesa contra força bruta (até 100 tentativas por hora) | Atende | Bloqueio progressivo: 5 falhas, 5 min, dobrando até 60 min (§5.2 do DDS); mensagem única; hash fictício para login inexistente |
| V2.2.2 | Autenticadores fracos (SMS, e-mail) só como secundários | Não se aplica | Não há SMS nem e-mail |
| V2.2.3 | Aviso ao usuário após mudança de credencial | Risco aceito | Só na trilha de auditoria: as usuárias não têm e-mail no sistema (DD-124) |
| V2.3.1 | Senha inicial aleatória, de uso curto | Parcial | 12 caracteres de secrets.token_urlsafe e troca obrigatória no primeiro acesso; a provisória não expira por prazo |
| V2.3.2 | Suporte a chave física (U2F, FIDO) | Risco aceito | Sem segundo fator: acesso só pela rede local (DD-124) |
| V2.3.3 | Aviso de renovação de autenticador com prazo | Não se aplica | Não há autenticador com prazo |
| V2.4.1 | Senha guardada com função de hash para senhas, com sal | Atende | bcrypt (DD-83) |
| V2.4.2 | Sal de 32 bits ou mais, único | Atende | bcrypt gera sal de 128 bits por senha |
| V2.4.3 | PBKDF2 com 100 mil iterações | Não se aplica | Usa bcrypt |
| V2.4.4 | bcrypt com custo de no mínimo 10 | Atende | Custo 12, conferido por teste de unidade |
| V2.4.5 | Segunda derivação com sal secreto (pepper) | Risco aceito | Sem pepper: o segredo ficaria no mesmo servidor do banco, o backup já é cifrado, e perdê-lo obrigaria todas as senhas a serem redefinidas (DD-124) |
| V2.5.1 | Senha inicial não enviada em claro | Atende | Mostrada uma vez na tela de quem criou o usuário; não vai por e-mail |
| V2.5.2 | Sem dica de senha nem pergunta secreta | Atende | Não há |
| V2.5.3 | Recuperação não revela a senha atual | Atende | Recuperação é redefinição pelo TI ou pela administração, com nova provisória |
| V2.5.4 | Sem contas compartilhadas ou padrão | Atende | Usuário nominal; o primeiro TI é criado na implantação (DD-85); sem admin padrão |
| V2.5.5 | Aviso quando o fator de autenticação muda | Risco aceito | Só na trilha de auditoria (DD-124) |
| V2.5.6 | Recuperação por mecanismo seguro | Atende | Sem recuperação por e-mail: redefinição presencial pelo TI ou pela administração, com troca obrigatória |
| V2.5.7 | Prova de identidade ao perder fator de MFA | Não se aplica | Não há MFA |
| V2.6.1 | Segredos de consulta de uso único | Não se aplica | Não há segredos de consulta |
| V2.6.2 | Entropia de segredos de consulta | Não se aplica | Não há segredos de consulta |
| V2.6.3 | Segredos de consulta resistentes a ataque offline | Não se aplica | Não há segredos de consulta |
| V2.7.1 | Autenticador fora de banda | Não se aplica | Não há autenticação fora de banda |
| V2.7.2 | Autenticador fora de banda | Não se aplica | Não há autenticação fora de banda |
| V2.7.3 | Autenticador fora de banda | Não se aplica | Não há autenticação fora de banda |
| V2.7.4 | Autenticador fora de banda | Não se aplica | Não há autenticação fora de banda |
| V2.7.5 | Autenticador fora de banda | Não se aplica | Não há autenticação fora de banda |
| V2.7.6 | Autenticador fora de banda | Não se aplica | Não há autenticação fora de banda |
| V2.8.1 | Senhas de uso único (OTP) | Não se aplica | Não há OTP |
| V2.8.2 | Senhas de uso único (OTP) | Não se aplica | Não há OTP |
| V2.8.3 | Senhas de uso único (OTP) | Não se aplica | Não há OTP |
| V2.8.4 | Senhas de uso único (OTP) | Não se aplica | Não há OTP |
| V2.8.5 | Senhas de uso único (OTP) | Não se aplica | Não há OTP |
| V2.8.6 | Senhas de uso único (OTP) | Não se aplica | Não há OTP |
| V2.8.7 | Senhas de uso único (OTP) | Não se aplica | Não há OTP |
| V2.9.1 | Autenticador criptográfico | Não se aplica | Não há autenticador criptográfico |
| V2.9.2 | Autenticador criptográfico | Não se aplica | Não há autenticador criptográfico |
| V2.9.3 | Autenticador criptográfico | Não se aplica | Não há autenticador criptográfico |
| V2.10.1 | Segredos entre serviços sem credencial fixa | Parcial | Usuários de banco por processo com senha em Docker secrets; credencial fixa, trocável na implantação |
| V2.10.2 | Conta de serviço sem credencial padrão | Atende | Usuários sar_web, sar_worker, sar_expurgo e sar_migracao com senhas geradas (criar_segredos_dev.py; produção na implantação) |
| V2.10.3 | Senhas de serviço protegidas | Atende | Arquivos de segredo fora do Git e do backup em claro; backup cifrado pelo restic (AD-25) |
| V2.10.4 | Segredos fora do código e do repositório | Atende | Pasta segredos/ ignorada pelo Git; gitleaks no CI |

## V3 — Gestão de sessão

| **Item** | **O que pede** | **Situação** | **Evidência no SAR** |
|---|---|---|---|
| V3.1.1 | Token de sessão nunca na URL | Atende | Só no cookie |
| V3.2.1 | Token novo a cada login | Atende | Identificador trocado a cada login (DD-19, §5.2 do DDS) |
| V3.2.2 | Token com 64 bits ou mais | Atende | Gerado por secrets com 256 bits |
| V3.2.3 | Token só em cookie seguro | Atende | __Host-sar_sessao, Secure, HttpOnly, SameSite=Strict |
| V3.2.4 | Token gerado por algoritmo aprovado | Atende | Módulo secrets do Python (CSPRNG do sistema) |
| V3.3.1 | Sair e expirar invalidam no servidor | Atende | A sessão é encerrada no banco; Cache-Control no-store impede voltar pela memória do navegador |
| V3.3.2 | Reautenticação periódica | Atende | Inatividade de 10 min e duração máxima de 12 h (parâmetros do TI, DD-19) |
| V3.3.3 | Encerrar as outras sessões após trocar a senha | Atende | Uma sessão ativa por usuário (P-02): o login novo encerra a anterior |
| V3.3.4 | Ver e encerrar as sessões ativas | Parcial | Só uma sessão por usuário; não há tela que a mostre |
| V3.4.1 | Cookie com Secure | Atende | OPCOES_COOKIE (rotas_acesso.py) |
| V3.4.2 | Cookie com HttpOnly | Atende | OPCOES_COOKIE |
| V3.4.3 | Cookie com SameSite | Atende | SameSite=Strict (DD-84) |
| V3.4.4 | Cookie com prefixo __Host- | Atende | __Host-sar_sessao (DD-19) |
| V3.4.5 | Caminho do cookie o mais preciso possível | Atende | Servidor exclusivo do SAR, sem outra aplicação no mesmo nome; Path=/ que o prefixo exige |
| V3.5.1 | Revogar tokens OAuth | Não se aplica | Não há OAuth |
| V3.5.2 | Token de sessão em vez de chave fixa | Atende | Sessão por cookie; a captura pela câmera usa token de uso único por ingestão (DD-94) |
| V3.5.3 | Token sem estado assinado | Não se aplica | A sessão é guardada no servidor |
| V3.7.1 | Sessão válida ou reautenticação para operação sensível | Parcial | Sessão válida em toda operação; operações críticas passam pela aprovação da administração (DEC-42, §5.3); trocar a senha pede a atual; sem nova senha para as demais |

## V4 — Controle de acesso

| **Item** | **O que pede** | **Situação** | **Evidência no SAR** |
|---|---|---|---|
| V4.1.1 | Controle de acesso no servidor | Atende | PermissionGuard no serviço |
| V4.1.2 | Atributos de acesso não manipuláveis pelo usuário | Atende | Perfil vem da sessão no banco; a troca de perfil só existe em desenvolvimento (DD-85) |
| V4.1.3 | Privilégio mínimo | Atende | Matriz por operação; o TI nunca recebe dado de paciente (RF-1004), com teste |
| V4.1.5 | Falha de controle de acesso é segura | Atende | AcessoNegado vira 403; erro inesperado vira página genérica |
| V4.2.1 | Proteção contra IDOR | Atende | Todo acesso por id passa pela permissão no serviço; documentos por id aleatório; dados de pacientes são de toda a equipe com permissão, por desenho |
| V4.2.2 | Proteção contra CSRF | Atende | SameSite=Strict e conferência do Origin em todo POST (DD-84); o ZAP aponta a falta de token, que a DD-84 substitui por desenho |
| V4.3.1 | Segundo fator nas funções administrativas | Risco aceito | Sem MFA: o SAR só é alcançável na rede local da clínica (RF-1007, RNF-619; DD-124) |
| V4.3.2 | Sem listagem de diretório nem metadados expostos | Atende | Flask não lista diretórios; só /static é servido; o ZAP não achou nada |
| V4.3.3 | Segregação de funções nas operações de risco | Atende | Solicitação e aprovação de autorização (DEC-42, §5.3 do DDS) |

## V5 — Validação, sanitização e codificação

| **Item** | **O que pede** | **Situação** | **Evidência no SAR** |
|---|---|---|---|
| V5.1.1 | Defesa contra poluição de parâmetros | Atende | Cada campo é lido de uma origem só (formulário ou caminho), pelo primeiro valor |
| V5.1.2 | Defesa contra atribuição em massa | Atende | Campos copiados um a um para dataclasses do contrato; nada de **request.form no ORM |
| V5.1.3 | Validação positiva de toda entrada | Parcial | Serviços validam formato e domínio (CPF, CNS, datas, listas fechadas); nem todo cabeçalho é validado |
| V5.1.4 | Dados estruturados com tipo e esquema | Atende | Dataclasses tipadas nos contratos, validação no serviço, restrições no banco |
| V5.1.5 | Redirecionamento só para destinos permitidos | Atende | Redirecionamentos por url_for; nenhum destino vindo do usuário |
| V5.2.1 | Sanitizar HTML de editor rico | Não se aplica | Não há editor rico |
| V5.2.2 | Dado livre com caracteres e tamanho limitados | Atende | Limites de tamanho em todo campo livre, no serviço e no banco |
| V5.2.3 | Injeção em e-mail (SMTP, IMAP) | Não se aplica | O SAR não envia e-mail |
| V5.2.4 | Sem eval ou código dinâmico | Atende | Não há; bandit no CI |
| V5.2.5 | Proteção contra injeção de template | Atende | Modelos .docx renderizados em ImmutableSandboxedEnvironment com escape (preenchimento.py) |
| V5.2.6 | Proteção contra SSRF | Atende | Saída só para o CEP (hosts fixos, DD-88) e scanners de IP literal da faixa, sem redirecionamento (DD-122); contrato do import-linter |
| V5.2.7 | SVG do usuário | Atende | SVG é recusado na ingestão e no logotipo (SEG-02, DD-50) |
| V5.2.8 | Conteúdo de linguagem de template do usuário | Atende | Só os modelos .docx da administração, em sandbox (V5.2.5) |
| V5.3.1 | Codificação de saída por contexto | Atende | Escape automático do Jinja2 em HTML; JSON por jsonify; nomes com acento e apóstrofo nos testes da fábrica |
| V5.3.2 | Codificação preserva o conjunto de caracteres | Atende | UTF-8 de ponta a ponta (utf8mb4 no banco) |
| V5.3.3 | Escape contra XSS refletido, guardado e no DOM | Atende | Jinja2 com autoescape; JavaScript usa textContent; CSP sem inline (DD-09) |
| V5.3.4 | Consultas parametrizadas | Atende | SQLAlchemy; SQL textual só com parâmetros (bandit B608 revisado) |
| V5.3.5 | Escape quando não há parametrização | Atende | Não há SQL montado com dado do usuário |
| V5.3.6 | Proteção contra injeção em JSON | Atende | jsonify no servidor; fetch().json() no navegador; sem eval |
| V5.3.7 | Injeção LDAP | Não se aplica | Não há LDAP |
| V5.3.8 | Injeção de comando do sistema | Atende | Subprocessos (Tesseract, reconstrução) com lista de argumentos fixa, sem shell |
| V5.3.9 | Inclusão de arquivo local ou remoto | Atende | Arquivos por id interno; nenhum caminho vindo do usuário |
| V5.3.10 | Injeção XPath e XML | Atende | XML só do scanner, lido sem entidades nem DTD (DD-122); sem XPath com dado do usuário |
| V5.4.1 | Proteção de memória (buffer) | Não se aplica | Python, linguagem com memória gerenciada |
| V5.4.2 | Formato de string constante | Atende | Strings de formato fixas; log por código de evento (DD-81) |
| V5.4.3 | Proteção contra estouro de inteiro | Atende | Python com inteiro sem limite; faixas validadas no serviço e no banco |
| V5.5.1 | Integridade de objetos serializados | Não se aplica | Não há objeto serializado vindo do cliente |
| V5.5.2 | Parser XML restrito (XXE) | Atende | lxml sem entidades, DTD nem rede (rede/comum.py), com teste |
| V5.5.3 | Sem desserialização de dado não confiável | Atende | Só JSON e formulário |
| V5.5.4 | JSON.parse no navegador | Atende | fetch().json(); nenhum eval |

## V6 — Criptografia em repouso

| **Item** | **O que pede** | **Situação** | **Evidência no SAR** |
|---|---|---|---|
| V6.1.1 | Dado pessoal cifrado em repouso | Na homologação | Documentos no cofre com AES-256-GCM (RNF-604); banco no disco do servidor com criptografia nativa (ERS §2.4), a conferir |
| V6.1.2 | Dado de saúde cifrado em repouso | Na homologação | Idem V6.1.1 |
| V6.1.3 | Dado financeiro cifrado em repouso | Não se aplica | O SAR não guarda dado financeiro |
| V6.2.1 | Falha de criptografia segura, sem oráculo de preenchimento | Atende | AES-GCM autenticado; falha de autenticação bloqueia o documento (DD-38) |
| V6.2.2 | Algoritmos e bibliotecas aprovados | Atende | Biblioteca cryptography: AES-256-GCM e HKDF |
| V6.2.3 | Vetor, modo e configuração seguros | Atende | GCM com nonce de 96 bits aleatório por cifragem |
| V6.2.4 | Algoritmos trocáveis | Parcial | AES-256-GCM fixo no armazenamento (armazenamento.py); trocar o algoritmo exigiria recifrar o cofre por migração |
| V6.2.5 | Sem modos e algoritmos fracos | Atende | Nada de ECB, 3DES, MD5 ou SHA-1 para segurança; SHA-256 nos hashes |
| V6.2.6 | Nonce nunca reutilizado com a mesma chave | Atende | Chave por documento e nonce aleatório (coluna nonce, DDS §6.2) |
| V6.3.1 | Aleatórios com gerador criptográfico | Atende | secrets e os.urandom em tokens, ids e chaves |
| V6.3.2 | GUID v4 com gerador seguro | Atende | uuid4 e ids de 128 bits de secrets |
| V6.4.1 | Cofre de segredos | Parcial | Docker secrets e custódia dupla da chave mestra; sem cofre dedicado |
| V6.4.2 | Chave isolada da aplicação | Parcial | A chave mestra é lida pela aplicação (sem HSM), como previsto na ERS §2.4 |

## V7 — Tratamento de erros e registro

| **Item** | **O que pede** | **Situação** | **Evidência no SAR** |
|---|---|---|---|
| V7.1.1 | Sem credencial nem token no log | Atende | Lista permitida de campos (DD-81); teste CT-LOG-01 |
| V7.1.2 | Sem dado sensível no log | Atende | Só ids internos; CT-LOG-01 varre os logs atrás dos dados fictícios |
| V7.1.3 | Eventos de segurança registrados | Atende | Login com sucesso e falha, bloqueio e troca de senha na trilha; acesso negado no log técnico |
| V7.1.4 | Informação suficiente para investigar | Atende | Instante UTC, requisição, usuário, perfil, evento e resultado (DD-81); trilha com origem e sessão |
| V7.2.1 | Toda decisão de autenticação registrada | Atende | Trilha de auditoria (§5.2 do DDS), sem senha nem token |
| V7.2.2 | Decisões de acesso negadas registradas | Atende | web.acesso_negado no log técnico |
| V7.3.1 | Proteção contra injeção no log | Atende | JSON com campos da lista permitida e códigos validados por expressão regular (DD-81) |
| V7.3.3 | Logs de segurança protegidos | Atende | Trilha encadeada por hash, conferida todo dia, e sem UPDATE nem DELETE para a aplicação (DD-58) |
| V7.3.4 | Relógio sincronizado; preferir UTC | Na homologação | Instantes em UTC; sincronização NTP do servidor a conferir |
| V7.4.1 | Mensagem genérica em erro inesperado | Atende | Página genérica com o id da requisição |
| V7.4.2 | Tratamento de exceção em todo o código | Atende | Hierarquia de erros do núcleo e tratadores por tipo |
| V7.4.3 | Tratador de último recurso | Atende | errorhandler(Exception) em sar/web/__init__.py |

## V8 — Proteção de dados

| **Item** | **O que pede** | **Situação** | **Evidência no SAR** |
|---|---|---|---|
| V8.1.1 | Dado sensível fora de cache de servidor | Atende | Sem cache intermediário; Cache-Control no-store |
| V8.1.2 | Cópias temporárias protegidas ou apagadas | Atende | Quarentena cifrada, fora do backup, expirada por job (SEG-29) |
| V8.1.3 | Poucos parâmetros por requisição | Atende | Formulários só com o necessário; nenhum dado em campo escondido além de ids |
| V8.1.4 | Detectar volume anormal de requisições | Atende | Alerta de atividade incomum por usuário e por endereço, em 5 minutos, para o TI (DD-125, DEC-80) |
| V8.2.1 | Cabeçalhos contra cache no navegador | Atende | Cache-Control no-store em toda resposta (RNF-616) |
| V8.2.2 | Sem dado sensível no armazenamento do navegador | Atende | localStorage só guarda o menu recolhido; cookies só de sessão e do id do scanner |
| V8.2.3 | Dado limpo do cliente ao sair | Atende | Ao sair, a sessão acaba no servidor e as telas não ficam em cache (no-store) |
| V8.3.1 | Dado sensível no corpo, não na URL | Atende | Busca com termo de paciente sempre por POST; a URL leva só ids e datas |
| V8.3.2 | Exportar ou apagar os próprios dados | Atende | Pedidos do titular (MOD-11, LGPD art. 18): cópia e eliminação ao fim da guarda |
| V8.3.3 | Informação clara e consentimento | Parcial | Base legal é a tutela da saúde (LGPD art. 11, II, f), não o consentimento; o aviso de privacidade é da clínica (pendência jurídica) |
| V8.3.4 | Política para dado sensível | Atende | ERS e DDS: minimização, retenção, cifra e acesso por perfil |
| V8.3.5 | Acesso a dado sensível auditado | Atende | Leitura registra identificadores na trilha (DD-10) |
| V8.3.6 | Apagar dado sensível da memória | Risco aceito | Limitação do Python: texto é imutável e não se zera de forma confiável; a memória é liberada normalmente, sem estouro, e só quem já administra o servidor conseguiria copiá-la (DD-124) |
| V8.3.7 | Cifra com confidencialidade e integridade | Atende | AES-256-GCM no cofre |
| V8.3.8 | Retenção com eliminação automática | Atende | Descarte ao fim da guarda e eliminação do cadastro por job com aprovação (DD-120) |

## V9 — Comunicação

| **Item** | **O que pede** | **Situação** | **Evidência no SAR** |
|---|---|---|---|
| V9.1.1 | TLS em toda conexão do cliente | Na homologação | Caddy com HTTPS e autoridade interna (AD-08, DD-80); conferir no servidor |
| V9.1.2 | Só suítes fortes | Na homologação | Padrão do Caddy; conferir com testssl na homologação |
| V9.1.3 | Só TLS 1.2 e 1.3 | Na homologação | Padrão do Caddy; conferir na homologação |
| V9.2.1 | Certificados confiáveis, autoridade interna específica | Na homologação | Raiz interna instalada nas estações (AD-08) |
| V9.2.2 | TLS em toda conexão de entrada e saída | Parcial | CEP por HTTPS; banco, ClamAV e conversor na rede interna do servidor, sem TLS; scanner por HTTP (risco aceito, DD-122) |
| V9.2.3 | Conexões externas autenticadas | Atende | CEP por HTTPS com certificado verificado; não envia dado sensível (só o CEP) |
| V9.2.4 | Revogação de certificado (OCSP) | Não se aplica | Autoridade interna de vida longa, sem OCSP; avaliar na homologação |

## V10 — Código malicioso

| **Item** | **O que pede** | **Situação** | **Evidência no SAR** |
|---|---|---|---|
| V10.2.1 | Sem coleta de dados escondida | Atende | Sem telemetria; a única saída é o CEP (RNF-611), conferida pelo import-linter |
| V10.2.2 | Sem permissão excessiva no navegador | Atende | Só a câmera, quando a foto é pedida (AD-18); Permissions-Policy fecha o resto (DD-123) |
| V10.3.1 | Atualização automática assinada | Não se aplica | Não há atualização automática |
| V10.3.2 | Sem código de fonte não confiável | Atende | Nenhum CDN; htmx e fontes servidos pelo próprio SAR (DD-09) |
| V10.3.3 | Tomada de subdomínio | Não se aplica | Acesso por IP na rede local, sem DNS público |

## V11 — Lógica de negócio

| **Item** | **O que pede** | **Situação** | **Evidência no SAR** |
|---|---|---|---|
| V11.1.1 | Passos na ordem | Atende | Máquinas de estado da ingestão e da autorização no serviço |
| V11.1.2 | Passos em tempo humano | Não se aplica | Uso interno por funcionários; nenhum fluxo de risco depende disso |
| V11.1.3 | Limites por usuário nas ações de negócio | Atende | Limites de páginas, tamanho e tentativas; uma captura por scanner |
| V11.1.4 | Defesa contra automação excessiva | Parcial | Bloqueio de login, limites da ingestão e alerta de volume ao TI (DD-125); sem bloqueio automático por taxa |
| V11.1.5 | Limites contra riscos de negócio | Atende | Invariantes INV e regras RN no serviço e no banco |
| V11.1.6 | Sem condição de corrida | Atende | Travas de linha (DD-87), versão otimista (DD-17), reexecução em impasse (DD-59) |
| V11.1.7 | Monitorar atividade incomum | Parcial | Volume anormal, varredura e falhas de entrada viram alerta (DD-125); sem detecção de passos fora de ordem |
| V11.1.8 | Alerta configurável para ataque automatizado | Atende | Limites do alerta de atividade incomum em parâmetros do TI (DD-125) |

## V12 — Arquivos e recursos

| **Item** | **O que pede** | **Situação** | **Evidência no SAR** |
|---|---|---|---|
| V12.1.1 | Recusar arquivo grande | Atende | Limite de tamanho lido em blocos (SEG-06) |
| V12.1.2 | Arquivo compactado conferido antes de abrir | Atende | ZIP e DOCX recusados na ingestão; bomba de descompressão em imagem barrada pelo limite de pixels (corpus hostil) |
| V12.1.3 | Cota por usuário | Parcial | Limites por arquivo e por documento; alerta de ocupação de disco (RNF-621); sem cota por usuário |
| V12.2.1 | Tipo conferido pelo conteúdo | Atende | Assinatura binária e reconstrução (SEG-02, SEG-10) |
| V12.3.1 | Nome do arquivo do usuário não vai ao sistema de arquivos | Atende | Arquivo gravado por id aleatório |
| V12.3.2 | Nome do arquivo não permite LFI | Atende | Nome ignorado |
| V12.3.3 | Nome do arquivo não permite RFI ou SSRF | Atende | Nome ignorado |
| V12.3.4 | Proteção contra download refletido | Atende | Download com Content-Type e nome fixados pelo servidor |
| V12.3.5 | Metadado não chega a comando do sistema | Atende | Subprocessos sem metadado do arquivo |
| V12.3.6 | Sem código de fonte não confiável | Atende | Dependências fixadas no pyproject e nas imagens; nenhum CDN |
| V12.4.1 | Arquivo fora da raiz web, com permissão limitada | Atende | Quarentena e cofre fora de static/, cifrados |
| V12.4.2 | Antivírus no arquivo recebido | Atende | ClamAV na ingestão, com assinaturas em dia (SEG-09) |
| V12.5.1 | Servir só extensões previstas | Atende | Só /static com os arquivos do SAR; nada de backup ou temporário |
| V12.5.2 | Arquivo enviado nunca executa como HTML | Atende | Página sempre JPEG reconstruído, com nosniff |
| V12.6.1 | Lista permitida de destinos do servidor | Atende | CEP e faixa de scanners, conferidos pelo import-linter; firewall do DAS §7.3 |

## V13 — API e serviços web

| **Item** | **O que pede** | **Situação** | **Evidência no SAR** |
|---|---|---|---|
| V13.1.1 | Mesmos codificadores e parsers em todos os componentes | Atende | Uma só aplicação Flask |
| V13.1.3 | URL sem segredo | Atende | Token da captura vai no cabeçalho Authorization (DD-94) |
| V13.1.4 | Autorização na rota e no recurso | Atende | Permissão no serviço, por operação e recurso |
| V13.1.5 | Recusar tipo de conteúdo inesperado | Parcial | Rotas de formulário leem só o formulário; a de página aceita o corpo cru e o valida pelo conteúdo; sem 415 explícito |
| V13.2.1 | Métodos HTTP adequados | Atende | Cada rota declara os métodos; o resto dá 405; GET nunca altera (DD-84) |
| V13.2.2 | Validação de esquema JSON | Parcial | Só o concluir da captura recebe JSON, com o campo conferido por tipo |
| V13.2.3 | CSRF em serviços com cookie | Atende | Conferência do Origin e SameSite=Strict (DD-84) |
| V13.2.5 | Conferir o Content-Type | Parcial | Ver V13.1.5 |
| V13.2.6 | Mensagens íntegras em trânsito | Na homologação | TLS (AD-08) |
| V13.3.1 | Validação XSD | Não se aplica | O SAR não recebe XML de cliente |
| V13.3.2 | WS-Security | Não se aplica | O SAR não oferece serviço SOAP |
| V13.4.1 | Limites em GraphQL | Não se aplica | Não há GraphQL |
| V13.4.2 | Autorização em GraphQL | Não se aplica | Não há GraphQL |

## V14 — Configuração

| **Item** | **O que pede** | **Situação** | **Evidência no SAR** |
|---|---|---|---|
| V14.1.1 | Construção e implantação seguras e repetíveis | Parcial | CI no GitHub; implantação por roteiro (comandos.md), não automatizada |
| V14.1.2 | Proteções do compilador | Não se aplica | Python, sem compilação nativa própria |
| V14.1.3 | Servidor endurecido | Na homologação | Waitress atrás do Caddy, banco sem log binário (DD-82); conferir o servidor |
| V14.1.4 | Reimplantação e restauração em tempo razoável | Na homologação | Backup restic e roteiro de restauração (QAS-04); ensaio na homologação (PT §6.4) |
| V14.2.1 | Componentes atualizados | Atende | pip-audit no CI; versões estáveis mais recentes (CLAUDE.md) |
| V14.2.2 | Sem recurso, exemplo ou documentação desnecessária no ar | Atende | Só a aplicação; o superusuário existe só em desenvolvimento (DD-85) |
| V14.2.3 | SRI para recurso externo | Não se aplica | Nenhum recurso externo |
| V14.2.4 | Componentes de repositórios confiáveis | Atende | PyPI e imagens oficiais, com versão fixa |
| V14.2.5 | Lista de componentes (SBOM) | Atende | CycloneDX das dependências de produção, gerado pelo pip-audit a cada CI (DD-124; comandos.md, seção 6) |
| V14.2.6 | Bibliotecas de terceiros isoladas | Parcial | Leitura de arquivo e conversão em subprocesso ou contêiner; o resto no processo |
| V14.3.2 | Modo de depuração desligado em produção | Atende | Produção pelo Waitress, sem debug; SAR_AMBIENTE padrão é produção (DD-85) |
| V14.3.3 | Sem versão de componente nos cabeçalhos | Parcial | Waitress sem o cabeçalho Server (DD-123); o Caddy manda "Server: Caddy" e deve tirá-lo na homologação |
| V14.4.1 | Content-Type em toda resposta, com charset | Atende | Flask com text/html; charset=utf-8; imagens image/jpeg |
| V14.4.2 | API com Content-Disposition attachment | Parcial | Respostas JSON curtas da própria tela, sem o cabeçalho |
| V14.4.3 | CSP contra XSS | Atende | CSP estrita sem inline (DD-09), com teste |
| V14.4.4 | X-Content-Type-Options: nosniff | Atende | Em toda resposta, com teste |
| V14.4.5 | Strict-Transport-Security | Na homologação | No Caddy, na homologação (DD-123) |
| V14.4.6 | Referrer-Policy adequado | Atende | same-origin (DD-84) |
| V14.4.7 | Sem embutir em outro site | Atende | frame-ancestors 'none' e X-Frame-Options: DENY (DD-123) |
| V14.5.1 | Só os métodos usados, com registro dos inválidos | Parcial | 405 para método não previsto; sem alerta |
| V14.5.2 | Origin não decide autenticação | Atende | O Origin só confere CSRF (DD-84); quem decide é a sessão |
| V14.5.3 | CORS com lista estrita, sem null | Atende | Nenhum cabeçalho de CORS |
| V14.5.4 | Cabeçalhos do proxy autenticados | Atende | X-Forwarded-For só do número de proxies configurado (SAR_PROXIES) |
