**DOCUMENTO DE DESIGN DE SOFTWARE**

Sistema de Apoio à Recepção — SAR

DDS_recepcao · Versão 1.1

*Elaborado com base no SWEBOK 4.0 e na ISO/IEC/IEEE 1016*

Data: 2026-10-06 · Classificação: Confidencial — uso interno

## Controle de revisões

| **Versão** | **Data** | **Autor** | **Descrição** |
|---|---|---|---|
| 1.0 | 2026-10-06 | Equipe de desenvolvimento | Versão inicial aprovada. Decisões DD-01 a DD-80, convenções, catálogo de operações e matriz de permissões, design tático de MOD-01 a MOD-11, esquema físico implementado, contratos, protocolo do agente de captura, protótipos e guia de componentes. Baseado na ERS-002 v1.0 e na DAS v1.1. |
| 1.1 | 2026-10-06 | Equipe de desenvolvimento | DD-81: logs técnicos estruturados e minimizados, correlação entre auditoria e log (migração 0003), buscas por POST, erros sem mensagem nem valor, MySQL sem logs de instrução, guarda de 90 dias e verificação automática do RNF-624. Linhas alternadas em telefones e contatos (componente `lista-zebrada`). DD-82: log binário do MySQL desligado. Emenda à DD-81: campos `erro` e `restricao` na lista permitida. DD-83 (senha), DD-84 (CSRF), DD-85 (superusuário de desenvolvimento e primeiro TI) e DD-86 (âncora no rodapé dos documentos, DEC-74). Operação `acesso.trilha.expurgar` acrescentada ao §4.1, que não tinha o job de expurgo. DD-87: sempre ao menos um TI ativo. |

---

## 1. Introdução

### 1.1 Propósito

Este documento detalha o design do SAR a partir da arquitetura aprovada no DAS_recepcao v1.0. Define,
por módulo, agregados, entidades, regras, serviços públicos e eventos de domínio; os contratos entre
módulos; o esquema físico do banco; a matriz de permissões; o design das telas, do pipeline de
ingestão, do agente de captura e dos jobs; e o plano de testes.

### 1.2 Escopo

Cobre os módulos MOD-01 a MOD-11. As decisões arquiteturais do DAS não são rediscutidas aqui; quando
o design exige ajuste no DAS, o ajuste é listado na §2.2 e incorporado numa nova versão do DAS ao fim
da Macroentrega III.

### 1.3 Referências

- ERS-002 v1.0 — Especificação de Requisitos de Software do SAR
- DAS_recepcao v1.0 — Documento de Arquitetura de Software do SAR
- Fase 2 — Modelo de domínio v1.0 e Casos de uso
- Modelagem de ameaças e de privacidade (STRIDE e LINDDUN)
- SWEBOK v4.0 — Software Design, Software Construction e Software Testing
- ISO/IEC/IEEE 1016:2009 — Software design descriptions
- Lei nº 13.709/2018 (LGPD); Lei nº 13.787/2018; Decreto nº 10.278/2020

### 1.4 Organização pelos pontos de vista da ISO/IEC/IEEE 1016

| **Ponto de vista** | **Seção** |
|---|---|
| Contexto e composição | DAS §4, e §3 e §5 deste documento |
| Lógico (agregados, entidades, regras) | §5 a §15 |
| Dependências e interfaces | §3.3 e contratos de cada módulo |
| Informação (esquema físico) | Convenções na §12; tabelas no esquema de cada módulo; migração completa a elaborar (§16) |
| Interação e estado | Sequências e máquinas de estado de cada módulo |
| Algoritmo | Regras puras de cada módulo |
| Recursos | Jobs e pipeline — a elaborar |

### 1.5 Convenções

- Decisões de design numeradas como **DD-nn**, distintas das AD do DAS e das DEC da clínica.
- Pontos que dependem de validação com a clínica numerados como **P-nn** (§17).
- Nenhum dado real de paciente neste documento. Exemplos são fictícios.

---

## 2. Decisões de design

### 2.1 Registro

| **ID** | **Decisão** | **Motivo** |
|---|---|---|
| DD-01 | **Retenção derivada.** Nenhuma coluna de prazo no documento. Com período de tratamento aberto, não há prazo. Encerrado o último período, o marco é a data mais recente entre o evento de encerramento e o último documento incorporado do paciente; o prazo é o marco somado aos anos de retenção do tipo. Novo período anula o prazo. Ao fim do prazo, o documento fica **elegível** para descarte (DD-04), nunca é descartado automaticamente | Lei nº 13.787/2018, art. 6º: vinte anos a contar do último registro. ERS §3.5, RF-709, RNF-610. Coerente com "nada derivado é armazenado" (DAS §6.3) |
| DD-02 | **Portas definidas pelo consumidor, implementadas pelo provedor, ligadas na raiz de composição.** Quando um módulo-base precisa de algo de um módulo que depende dele, o módulo-base define uma interface (`Protocol`) e um registro; o outro módulo implementa e é registrado em `sar/composicao.py`. Aplica-se à execução de autorizações (Command), aos impedimentos de encerramento de período, à fonte do marco de retenção e aos eventos de domínio | Elimina os ciclos MOD-01 ↔ MOD-02/03/04. SWEBOK, Software Design: princípio de inversão de dependência |
| DD-03 | **Cadeia de auditoria serializada no banco e com formato canônico.** Tabela de linha única `auditoria_cabeca` travada com `SELECT … FOR UPDATE`, como última operação antes do commit. Hash sobre serialização canônica versionada (§3.10) | Web multithread e worker em processos separados: trava em memória não serializa. Serialização canônica impede falsa divergência após atualização de biblioteca |
| DD-04 | **Descarte ao fim da retenção por destruição da chave.** A proibição de exclusão física (DAS §6.3) vale antes do prazo. Após o prazo, o descarte é operação autorizada pela administração (DEC-42) e auditada: destrói a chave do documento e remove o arquivo; o hash e o registro do descarte permanecem. A política de retenção do restic tem horizonte declarado, após o qual o documento descartado deixa de existir também no backup | LGPD, art. 16. INV-13 continua valendo antes do prazo |
| DD-05 | **Tokens gravados só como hash.** Sessão de usuário e token de captura: 256 bits aleatórios (`secrets.token_urlsafe(32)`); o banco guarda apenas o SHA-256 | Um dump do banco, presente no backup e no pen drive, não entrega sessões válidas |
| DD-06 | **Telefone com duas chaves estrangeiras e verificação.** `paciente_id` e `contato_id`, anuláveis, com `CHECK` de exatamente um preenchido. Confirmada (P-07) | INV-12 garantida pelo banco, como exige o §6 do modelo de domínio |
| DD-07 | **Cifragem por finalidade.** Componente `Cifra` no núcleo compartilhado, AES-256-GCM (biblioteca `cryptography`), com chaves derivadas da chave mestra por HKDF-SHA256, uma por finalidade (`documentos`, `rascunhos`). O identificador do registro entra como dado associado, impedindo a troca de cifrados entre registros. O CofreDocumentos usa a finalidade `documentos` em envelope; o rascunho usa `rascunhos` | Rascunho cifrado (DAS §6.2) sem expor a chave de documentos ao MOD-02 |
| DD-08 | **Recuperação de jobs.** Cada job declara agrupamento de execuções perdidas, tolerância de atraso e se roda na partida do worker. A abertura de sessões roda na partida e a cada hora do período de funcionamento, apoiada na idempotência. Fuso `America/Sao_Paulo` via `zoneinfo`, com `tzdata` atualizado na imagem | Servidor fora do ar às 06:00 não pode deixar o dia sem sessão (R-38) |
| DD-09 | **Política de segurança de conteúdo estrita.** `default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'`. htmx sem avaliação de código e sem estilos injetados; nenhum atributo de evento inline. Alpine no build CSP: toda lógica em componentes registrados com `Alpine.data()`, sem expressões nos atributos. Os nomes exatos das opções da série 4 do htmx são confirmados na construção ~~Exceção única: nas telas de captura, `connect-src` inclui o endereço de loopback do agente (DD-39)~~ Sem exceção desde a DD-122: a digitalização não passa pelo navegador | Condiciona o guia de componentes e os protótipos |
| DD-10 | **Auditoria minimizada.** Escrita registra só os campos alterados (`{campo: [antes, depois]}`). Leitura registra só identificadores. Busca registra a quantidade de resultados, nunca o termo buscado | LGPD, art. 6º, III. A trilha é dado sensível guardado por cinco anos |
| DD-11 | **Metadados mínimos do Decreto nº 10.278/2020** gravados em cada documento desde a captura | O papel continua sendo o registro de origem (DEC-04); os metadados mantêm aberto, a baixo custo, o caminho para um eventual descarte do papel |
| DD-12 | **Modelos ORM sem carregamento implícito.** Modelos SQLAlchemy em MOD-08, com relacionamentos `lazy="raise"`; repositórios carregam explicitamente o que cada caso precisa. Regras de domínio em funções puras (`regras.py` de cada módulo), testáveis sem banco | Garante na prática a regra "só MOD-08 acessa o banco": um objeto não dispara consulta escondida fora do repositório. Atende RNF-705 |
| DD-13 | **Evento embutido no período de tratamento.** A relação é 0..1; os campos do evento ficam em `periodo_tratamento`. INV-02 garantida por coluna gerada e índice único (§6.4) | Invariante estrutural sem gatilho. Correção de evento é atualização auditada da mesma linha |
| DD-14 | **Cobertura em tabela própria, com vigência.** Corrige o DAS §6.2, que trazia a cobertura como colunas do período | Modelo de domínio §3.1 e §7.1, RF-302, INV-09 |
| DD-15 | **Eventos de domínio síncronos, na mesma transação.** Barramento em processo, no núcleo compartilhado. Manipuladores registrados na raiz de composição; falha no manipulador desfaz a operação inteira. Manipuladores não produzem efeito fora do banco | Monólito pequeno: consistência imediata sem fila externa |
| DD-16 | **Fronteiras verificadas automaticamente.** Contratos do `import-linter` (`lint-imports`) no pipeline: módulos só importam `contrato` de outros módulos; regras do DAS §4.2 como contratos proibitivos | Regra de dependência que só vive em documento se degrada |
| DD-17 | **Concorrência otimista.** Coluna `versao` nos agregados editáveis por tela (paciente, usuário); conflito informa quem alterou e pede recarga | Duas estações editando o mesmo cadastro |
| DD-18 | **Prazo do pedido de titular derivado.** Removida a coluna `prazo`; prazo = data de recebimento + parâmetro (15 dias por padrão) | LGPD, art. 19, II. "Nada derivado é armazenado" |
| DD-19 | **Sessão encerrada por inatividade.** Após o prazo configurável, a sessão é encerrada no servidor; a próxima ação exige login e é atribuída a quem entrar. Requisições automáticas da tela (atualização de pendências) não renovam a inatividade. Cookie `__Host-sar_sessao`; identificador trocado a cada login; limite absoluto de duração; uma sessão ativa por usuário (P-02) | QAS-09, RNF-602. O rascunho no servidor garante a retomada |
| DD-20 | **Atendimento ao titular em módulo orquestrador próprio: MOD-11.** Depende de MOD-01, MOD-02, MOD-04, MOD-05 e MOD-08; só o MOD-07 o consulta | O pedido de acesso precisa de cadastro e documentos; no MOD-01 criaria ciclo |
| DD-21 | **Alcance da INV-01.** Nenhum fato datado pode ter data posterior ao óbito: presença, alocação, troca de turno, evento e período de tratamento. A captura de documento não é fato datado e é permitida após o óbito, inclusive a certidão que o comprova e documentos de cadastro que ainda faltavam. Os contratos do MOD-03 consultam `data_obito`; o MOD-04 não a usa para recusar captura | A certidão de óbito é emitida dias depois do óbito (DEC-50, RF-607); a leitura literal do critério do UC-07 impediria anexá-la. Resolve P-05; incorporada à ERS (DEC-62) |
| DD-22 | **CPF e CNS inválidos não são gravados.** O dígito verificador é conferido na digitação e no serviço; CPF ou CNS inválido impede salvar o paciente e a atualização. O campo vazio continua permitido, como pendência. **Na carga inicial (MOD-10), todo dado inválido da planilha segue a mesma regra:** o valor não é importado, o campo fica vazio, o caso vai ao relatório de exceções e o paciente é cadastrado com a pendência correspondente | Evita a entrada de cadastros com identificador errado, que depois seriam difíceis de encontrar e de corrigir. A carga não trava por dado ruim da planilha, e nenhum dado ruim entra na base. Incorporada à ERS antes da assinatura (DEC-58); prevalece sobre o UC-01 A4 pela regra de precedência da ERS |
| DD-23 | **Sessão de turno derivada do calendário.** A sessão de cada data e escala existe por definição, a partir da data de implantação (RN-05). A linha em `sessao_turno` só é gravada na primeira marcação ou na confirmação, com unicidade por data e escala. Não há job de abertura nem job de lembrete: a tela inicial calcula as sessões devidas e não confirmadas | Cumpre RF-501 e DEC-54 — a sessão "abre sozinha" — sem depender de o worker rodar na hora certa. Elimina o modo de falha do DD-08 para a abertura e reduz o R-38 aos demais jobs |
| DD-24 | **Presença materializada na confirmação.** Antes da confirmação, gravam-se só as exceções: ausência marcada e paciente acrescentado. Na confirmação, a lista esperada é resolvida e todas as presenças são gravadas, na mesma transação | O padrão "todos presentes" não vira dado antes de alguém afirmá-lo (modelo §7.5). Mudança de alocação ou de evento antes da confirmação não exige sincronização |
| DD-25 | **Pareamento automático derivado; só a escolha humana é gravada.** O pareamento cronológico (RF-918) é recalculado a cada consulta pela função pura `CompensacaoEngine`. Gravam-se apenas as ligações escolhidas pela recepção (ao acrescentar o paciente ou ao refazer o pareamento) e as trocas pontuais | Pareamento gravado teria de ser refeito a cada ausência nova, e divergiria da regra. "Nada derivado é armazenado" |
| DD-26 | **Fechamento do mês derivado.** O mês está fechado quando terminou e todas as suas sessões estão confirmadas. A marca de alteração após o fechamento (RF-915) é fato gravado, criada automaticamente por toda operação autorizada que alcance mês fechado | Sem ato de fechamento a esquecer. Reabrir sessão reabre o mês; reconfirmar fecha de novo; a marca permanece |
| DD-27 | **Alocação só com data de início.** O fim é derivado da alocação seguinte ou do encerramento do período. Alocação com escala nula registra "sem alocação a partir de" | Um único valor a manter por vigência. RF-403: ficar sem escala é fato explícito, nunca omissão |
| DD-28 | **Troca pontual e extra planejada são intenções registradas pela enfermagem**, que alteram a lista esperada das sessões. O termo assinado (DOC-03 ou DOC-07) é ligado por evento de domínio, como o comprovante de evento (§6.5) | RF-406, RF-809, DEC-48. A pendência de termo encerra por derivação |
| DD-29 | **`CompensacaoEngine` testada por propriedades.** Além dos casos da regra, testes com geração aleatória (Hypothesis) verificam as propriedades do §7.6: cada ausência e cada presença em no máximo um par; pares só no mesmo mês; número de pares automáticos igual ao menor dos dois conjuntos livres; resultado independente da ordem de entrada | É o cálculo mais sensível do sistema e alimenta o relatório de faturamento. RNF-705 |
| DD-30 | **Preparação do turno (RF-922, DEC-64).** A sessão entra em "preparação" a partir do início do turno menos a antecedência configurada no MOD-06 (60 minutos por padrão). A tela mostra a lista esperada, com as pendências de cada paciente obtidas do MOD-07 e filtradas pelo perfil de quem consulta. Continua derivada do relógio, sem job | A sala é limpa nessa hora e a recepção separa fichas e crachás. A composição usa só contratos de leitura: MOD-03 fornece a lista, MOD-07 as pendências |
| DD-31 | **Evento de encerramento e fatos posteriores (P-08, DEC-65).** Trocas e extras planejadas depois da data do evento são canceladas automaticamente, na mesma transação, com registro. Presença em data posterior impede o evento; ocorre só com evento de data retroativa, e a tela oferece a solicitação de autorização para corrigir as presenças | Coerente com a INV-01 e com a regra de que sessão confirmada só se altera por autorização (RF-1008) |
| DD-32 | **Confirmação na última hora do turno (DEC-67).** A confirmação é liberada a partir do fim do turno menos a antecedência configurada no MOD-06 (60 minutos por padrão), igual para os três turnos; o pedido de confirmação aparece nesse momento. Terminado o turno sem confirmação, a sessão vira pendência de urgência. Janela de disponibilidade 05:00–20:00, de segunda a sábado (DEC-68); backups, verificação da cadeia e manutenção rodam entre 20:00 e 05:00 | Com três horas de diálise, ninguém chega na última hora: quem veio já está definido. A recepção encerra o expediente às 20:00, e a confirmação do turno 3 precisa caber nele |
| DD-33 | **Fila de ingestão no próprio banco.** O estado da ingestão é a fila; o worker toma trabalho com `SELECT … FOR UPDATE SKIP LOCKED`. Sem broker de mensagens | Um contêiner a menos para manter; a fila herda backup e transação do banco |
| DD-34 | **Quarentena cifrada e com prazo.** O arquivo recebido é gravado cifrado (finalidade `quarentena`, DD-07), fora do backup (SEG-29). Ingestão não concluída em 24 h expira, e o arquivo é apagado | A quarentena guarda imagem de documento de paciente; RNF-604 vale para ela também |
| DD-35 | **Processamento isolado e limitado.** Validação, reconstrução e extração rodam em subprocesso do worker, com limite de memória e de CPU, tempo máximo, limite de pixels e de páginas (SEG-30). O contêiner do worker só alcança o banco e o ClamAV | Arquivo hostil derruba no máximo o subprocesso, nunca o worker nem a interface |
| DD-36 | **Documento imutável; versão e vínculo como metadados.** Nova versão é nova linha que aponta a anterior (`substitui_id`); a vigente é derivada. A revinculação (RF-713) altera só o paciente do documento, com motivo e auditoria, e publica `DocumentoRevinculado` | INV-06, RF-708. Arquivo e hash nunca mudam |
| DD-37 | **Incorporação em duas fases.** O arquivo cifrado é gravado em temporário e renomeado antes do commit; a prova de encadeamento é preenchida na fase de commit da auditoria (DD-03). Uma varredura noturna remove arquivo sem linha correspondente | R-41. Falha entre gravar e confirmar deixa no máximo um arquivo órfão, nunca uma linha sem arquivo |
| DD-38 | **Toda leitura confere o hash.** Divergência bloqueia a exibição e abre aviso de integridade para a administração e o TI | SEG-15. Detecta alteração do arquivo no disco no momento em que importa |
| DD-39 | ~~**Agente de captura fechado.**~~ **Revisada pela DD-122: o agente saiu.** O endereço do servidor e o certificado raiz estão na configuração do agente, nunca na requisição. O agente só aceita chamadas da origem do servidor (cabeçalho `Origin` e CORS restrito) e responde à verificação de acesso à rede local do navegador. Recebe do navegador só a ingestão e o token de uso único | Impede que uma página qualquer use o agente para escanear e enviar a outro destino. A chamada de página em rede local para o próprio computador é restringida pelos navegadores atuais; o teste do R-34 confirma o comportamento no navegador da recepção |
| DD-40 | **Extração por tipo e confirmação campo a campo.** Cada tipo define os campos candidatos (por exemplo, CNS no cartão do SUS, CEP no comprovante de endereço). A conferência mostra cada campo ao lado do valor atual do cadastro; só o que a recepcionista confirmar vai ao MOD-02, pelo contrato de atualização, com a mesma validação da digitação (SEG-26). O documento é incorporado mesmo que algum campo seja recusado | RF-703, RF-704, SEG-31. Os candidatos esperam a conferência gravados cifrados na ingestão (finalidade `quarentena`) e são apagados ao concluir, rejeitar ou expirar, no máximo em 24 h (P-18) |
| DD-41 | **Verificações periódicas na janela noturna.** Varredura antimalware do acervo toda semana (SEG-22) e conferência de hash de todo o acervo todo mês, entre 20:00 e 05:00 | Não disputa recursos com a operação (DEC-68) |
| DD-42 | **Modelos de documento em .docx, enviados pela administração.** Cada documento (DOC-01 a DOC-07 e crachá) tem um modelo .docx com variáveis `{{ nome }}`, `{{ cpf }}`, `{{ data_extenso }}`…, de uma lista fechada por documento. O envio passa pela validação da §9.2; o modelo só vale depois de prévia com dados fictícios e ativação. Preenchimento com docxtpl em ambiente Jinja2 isolado (*sandbox*), com escape e erro para variável desconhecida. O .docx preenchido é convertido em PDF por serviço de conversão com LibreOffice, em contêiner próprio sem acesso à rede; a estação recebe só o PDF | RNF-703 em sua forma mais forte: a clínica muda texto **e** leiaute no Word, sem programador. A validação e o isolamento impedem que um modelo enviado execute código ou busque recurso externo |
| DD-43 | **Emissão sem guardar o arquivo nem o texto livre.** Cada emissão gera o PDF de novo, a partir do cadastro atual (RNF-903), e o entrega em memória. Registra-se só modelo, paciente, referência (troca ou competência), instante e autor. Texto livre da carta de recusa e dados digitados do profissional não são gravados: a versão assinada volta pela digitalização | Minimização (LGPD, art. 6º, III); o texto livre pode descrever o que foi recusado. Nenhum PDF antigo para reaproveitar por engano |
| DD-44 | **Relatório como tabela única com três saídas.** Cada relatório é uma consulta que produz um modelo tabular — colunas, linhas, filtros aplicados e marcas (início da série, sessões não confirmadas, mês alterado, prévia). Tela, PDF e XLSX são renderizadores do mesmo modelo (Strategy) | RF-912: o arquivo tem exatamente as colunas da tela, por construção. As marcas aparecem nas três saídas |
| DD-45 | **Exportação segura e auditada.** XLSX escrito só com valores (texto como texto, sem fórmulas), o que impede injeção de fórmula; PDF pelo mesmo leiaute da tela. Toda exportação registra relatório, filtros e formato (RNF-607). Arquivo gerado em memória, entregue com `Cache-Control: no-store` | Relatório agregado é dado pessoal (DEC-44) |
| DD-46 | **Geradores de PDF sem acesso externo.** Nos relatórios, o WeasyPrint recebe um buscador de recursos que só aceita dados embutidos — logotipo, foto e fontes locais. Qualquer URL é recusada Nos documentos, o conversor roda sem rede, e o modelo .docx com referência externa é recusado no envio | Nenhum dado sai por gerador de PDF (RNF-611, RNF-627); impede que configuração ou modelo faça o servidor buscar endereço externo |
| DD-47 | **Prévia do mês corrente separada do relatório mensal.** A prévia usa o mesmo cálculo, mas carrega a marca "PRÉVIA — mês em aberto" logo abaixo do título (que é "Prévia do mês corrente") e no alto de cada página, e nunca é oferecida como relatório mensal | Modelo §7.12: o relatório mensal só existe com o mês completo (RF-913) |
| DD-48 | **Parâmetros tipados, declarados no código.** Cada parâmetro é declarado num registro em código: nome, tipo, unidade, mínimo, máximo, padrão e perfil que pode alterá-lo. O banco guarda só o valor alterado. Valor fora dos limites é recusado; parâmetro não declarado não existe. Leitura por operação, sem cache entre processos | Configuração errada é causa comum de falha; limites no código impedem, por exemplo, inatividade de zero minuto. Web e worker sempre leem o mesmo valor |
| DD-49 | **Dados de referência são inativados, nunca excluídos.** Convênio em uso por cobertura fica no histórico; inativado, deixa de ser oferecido em novo registro | O histórico de cobertura e os relatórios de períodos passados continuam corretos (RF-302, RF-905) |
| DD-50 | **Logotipo tratado como arquivo não confiável.** Só PNG ou JPEG, conferidos por assinatura binária, com limite de tamanho e de pixels, reencodados em subprocesso com limites antes de gravar | Mesmo princípio do SEG-10, aplicado ao único arquivo de configuração |
| DD-51 | **Data de implantação imutável após o uso.** Definida pelo TI na implantação; travada a partir da primeira sessão confirmada | Ela define o início das séries (RF-907, RN-05) e das sessões devidas (DD-23); alterá-la depois reescreveria o passado |
| DD-52 | **Municípios: inclusão pela tela, sem alteração nem exclusão.** A tabela nacional do IBGE, já com códigos de 7 dígitos, é carregada na implantação. Município criado depois é incluído pelo TI, com código de 7 dígitos e UF; código cujo dígito verificador não confere gera alerta com confirmação, não bloqueio, porque a tabela oficial tem exceções à regra do dígito. Nome e código de município existente não mudam | Um município novo não deve exigir nova versão do sistema. Mudar ou apagar um existente alteraria cadastros, relatórios por cidade e documentos já emitidos, e duplicar criaria divergência de grafia (modelo §7.8) |
| DD-53 | **Conversão de 6 para 7 dígitos por consulta à tabela, não por cálculo (RF-1104).** Código de 6 dígitos (formato usado no DATASUS e nas planilhas) é convertido procurando na tabela do IBGE o código de 7 dígitos que começa por ele; os seis primeiros dígitos identificam o município de forma única. Código sem correspondência vai ao relatório de exceções da carga (RF-1106, DEC-58). O cálculo do dígito verificador serve só de conferência | A regra do dígito tem exceções na tabela oficial; calcular erraria justamente nesses municípios, enquanto a consulta acerta todos. Vale para a carga inicial (MOD-10) e para qualquer entrada de 6 dígitos |
| DD-54 | **Pendências por fontes registradas.** Cada módulo que origina pendência implementa a porta `FontePendencia` (código, prioridade, listar, listar por pacientes) e é registrado na raiz de composição. O MOD-07 agrega, filtra pela matriz de perfis e ordena; não importa nenhum módulo (DD-02) | Pendência nova não altera o MOD-07. Cada regra de pendência fica no módulo dono do dado, testada ali |
| DD-55 | **Matriz de pendências única, em código, espelho da ERS §3.2.13.** Um teste compara a matriz do código com a tabela da ERS | A matriz é requisito assinado; divergência entre código e ERS vira falha de teste, não surpresa na homologação |
| DD-56 | **Sem descarte manual de pendência.** Pendência some quando a causa é resolvida. As decisões que encerram pendência sem mudar o dado — duplicidade descartada, ciência da enfermagem, aviso de integridade encerrado — são fatos gravados no módulo dono, com autor | Lista confiável (modelo §7.4): o que está nela é o que falta fazer |
| DD-57 | **Atualização automática sem renovar a sessão.** A tela inicial atualiza as contagens a cada 60 segundos, com a marca de requisição automática (DD-19), que não conta como atividade | Pendência nova aparece sem recarregar a página, e a estação desatendida continua encerrando a sessão por inatividade |
| DD-58 | **Um usuário de banco por processo, com privilégio por tabela e por coluna.** Uma operação precisa de uma só conexão, para que o dado de negócio e a auditoria fiquem na mesma transação; por isso o isolamento é por processo (`sar_web`, `sar_worker`, `sar_expurgo`, `sar_migracao`), não por módulo. Em cada tabela, só o privilégio necessário: auditoria só com inserção e leitura; `documento` sem exclusão e com atualização restrita às colunas de vínculo, descarte e bloqueio | SEG-14 e RNF-609 garantidos pelo próprio banco. Mesmo com falha na aplicação, o arquivo e o hash de um documento não mudam, e a trilha não é alterada |
| DD-59 | **Isolamento de transação READ COMMITTED e repetição em impasse.** A unidade de trabalho repete a operação inteira, até três vezes, em impasse ou tempo de trava esgotado. Por isso, nenhuma operação produz efeito fora do banco antes do commit, exceto a gravação em duas fases do documento (DD-37) | Menos travas de intervalo que o padrão do MySQL; a serialização que importa já é explícita (DD-03, travas de agregado) |
| DD-60 | **Migrações só para frente depois da implantação.** Alembic com geração revisada à mão; convenção de nomes de restrições; cargas de tabelas fixas como migrações de dados; migração executada por contêiner próprio, antes de web e worker subirem. Reversão só até o go-live | AD-10. Em produção, voltar atrás é restaurar backup, nunca desfazer migração |
| DD-61 | **Jobs com trava exclusiva e registro de execução.** Cada job obtém trava nomeada no banco antes de rodar; uma segunda instância do worker não executa o mesmo job em paralelo. Toda execução grava início, fim, resultado e quantidade de itens em `job_execucao`, sem dado pessoal. Cada job declara o intervalo máximo entre sucessos; passar dele gera a pendência 17 | R-38 e §7.5 do DAS |
| DD-62 | **Backup fora do worker, registrado como job.** Dump e restic rodam por agendamento do sistema operacional do servidor, que alcança os volumes, o disco local e o pen drive. Ao terminar, o script registra a execução em `job_execucao` pela linha de comando do SAR; backup atrasado vira pendência do TI como qualquer job | O worker não precisa de acesso ao Docker nem aos discos. A falha silenciosa mais cara, a do backup, fica visível |
| DD-63 | **Consumidor da fila de ingestão contínuo, fora do agendador.** Laço próprio no worker, consultando a fila a cada 2 segundos, uma ingestão por vez | RNF-208: até 30 s da captura à conferência. O agendador fica para as rotinas de horário |
| DD-64 | **Rotinas pesadas escalonadas e em série, com limite de horário (P-26).** Início às 02:00, com 10 minutos entre uma chamada e a seguinte. As rotinas pesadas do worker compartilham uma trava: se a anterior ainda estiver rodando, a seguinte espera. Rescan e conferência de hash trabalham com cursor e param às 04:30; a execução seguinte continua de onde parou, até percorrer o acervo inteiro | Evita sobrecarga no servidor e garante que nada pesado alcance a janela de operação das 05:00 (DEC-68), mesmo com o acervo crescendo ao longo de 20 anos |
| DD-65 | **Carga executada pelo TI sem ver dado de paciente.** O TI coloca as planilhas numa pasta protegida do servidor e roda o comando de carga. O terminal mostra só contagens. O relatório de exceções e a conferência amostral ficam dentro da aplicação, para a recepção e a administração | UC-17 tem o TI como ator, e o RF-1004 impede o TI de ver dado de paciente. Os dois se conciliam separando quem executa de quem confere |
| DD-66 | **Simulação antes da efetivação.** A carga roda quantas vezes for preciso em modo de simulação, que faz tudo numa transação e desfaz no fim, deixando só o relatório de exceções. A efetivação é única, em uma transação, e o sistema recusa uma segunda | As exceções são corrigidas nas planilhas e a simulação é repetida até o relatório ficar aceitável, sem sujar o banco |
| DD-67 | **Carga pelas mesmas regras da tela.** Pacientes são criados pelo contrato do MOD-02, com as mesmas validações: mínimo da P-03, CPF e CNS (DEC-58, DEC-59), tríade como pendência. Nenhum atalho de gravação direta | O paciente migrado é indistinguível do cadastrado pela tela; regra nova vale para os dois |
| DD-68 | **CEP da carga classificado localmente, sem consulta em massa.** Formato conferido; CEP ausente ou malformado vai às exceções; todo CEP importado entra como não verificado e vira pendência. A verificação é feita depois, um a um, pela recepção | A §3.1 da ERS proíbe validação em massa no serviço de CEP. RF-1105 atendido pela classificação e pela pendência |
| DD-69 | **Área de trabalho da carga descartada no aceite.** As linhas lidas das planilhas ficam cifradas numa área de trabalho, só enquanto duram a revisão das exceções e a conferência amostral. O aceite da administração encerra a carga e apaga a área de trabalho | O lado a lado da conferência precisa da linha original; depois do aceite, ela é só uma cópia a mais de dado pessoal |
| DD-70 | ~~**Cobertura só com data de início.**~~ **Revisada pela DD-101.** Como na alocação (DD-27), o fim de uma cobertura é o início da seguinte. A INV-09 (sem sobreposição) passa a valer por construção, com unicidade de período e início | Uma regra a menos para o serviço garantir; revisa a DD-14, que previa vigência com fim |
| DD-71 | **Id da auditoria atribuído pela aplicação.** O próximo id vem da cabeça da cadeia, lida sob trava (DD-03), porque o próprio id entra no hash (§3.10). A coluna não é autoincremento | Com autoincremento, o id só existiria depois da inserção, e o hash teria de ser gravado numa segunda escrita, que o usuário de banco não pode fazer |
| DD-72 | **"No máximo um ativo" por coluna gerada.** Sessão ativa por usuário (P-02), período aberto por paciente (INV-02), troca e extra não canceladas, modelo ativo por documento e efetivação da carga usam a mesma técnica: coluna gerada que vale 1 quando a linha está ativa e nulo quando não, com índice único | O banco garante a regra mesmo sob concorrência, sem gatilho |
| DD-73 | **Parâmetros declarados e lidos pelo núcleo.** A declaração dos parâmetros (DD-48) e a porta `LeitorParametros` ficam no núcleo; o MOD-06 só guarda e altera os valores. Nenhum módulo importa o MOD-06 para ler parâmetro | O MOD-01 precisa dos parâmetros de sessão e de bloqueio, e o MOD-06 precisa do MOD-01 para auditar e autorizar; ler pelo MOD-06 criaria ciclo |
| DD-74 | **Evento só com consumidor; ordem explícita por porta.** Ficam quatro eventos (§3.11). Encerramento de período e anulação, cujos efeitos precisam de ordem e de resposta (impedimentos, impacto), usam portas chamadas diretamente | Evento sem consumidor é código morto; efeito por evento não devolve resposta a quem publica |
| DD-75 | **Na interface, primeiro, segundo e terceiro turno.** A recepção vê os turnos pelo nome do dia a dia. Os códigos de escala (1-seg, 1-ter…) aparecem só nas telas de escala da enfermagem (alocação, trocas e extras). Banco, código e contratos não mudam: é só o rótulo exibido. **Ajustada pela DD-140:** nenhuma tela mostra mais o código; a escala aparece como "Primeiro turno (seg, qua, sex)" | Linguagem de quem usa a tela o dia inteiro; o código de escala continua sendo a definição da enfermagem |
| DD-76 | **Sessão de turno integrada à tela inicial.** Não há tela separada de turno. A tela inicial mostra as sessões que pedem ação, no ciclo em preparação → aberta → confirmação liberada → confirmada; confirmada uma sessão, a seguinte assume a tela. Sessão terminada sem confirmação aparece em urgência, ao lado da próxima em preparação. Presentes e faltantes em dois quadros de cartões; o paciente troca de quadro por clique, pelo botão do cartão ou arrastando. Antes do início, faltante é ausência avisada (P-13) | Um só lugar e um só gesto para o turno inteiro. Mantém RF-922 (preparação com pendências) e a confirmação da DD-32 |
| DD-77 | ~~**O agente converte a página para PNG antes de enviar.**~~ **Revisada pela DD-122: o scanner da rede entrega JPEG.** O driver do scanner entrega sempre BMP sem compressão, qualquer que seja o formato pedido (8,7 MB por página em cinza). O agente converte em memória para PNG, sem perda, e envia página por página, enquanto digitaliza a seguinte | A lista de tipos aceitos pelo servidor continua PDF, JPEG, PNG e TIFF (SEG-02). PNG fica 2 a 12 vezes menor que o BMP e evita perda antes da reconstrução |
| DD-78 | **Documento só em tons de cinza.** A captura de documento não oferece cor; a foto da webcam é colorida | DC-07. Página colorida tem três vezes o tamanho e é mais lenta no scanner (teste do R-34) |
| DD-79 | ~~**Scanner escolhido pelo nome configurado.**~~ **Revisada pela DD-122: identidade do aparelho, com apelido.** O agente procura o scanner pelo nome no arquivo de configuração, nunca pela posição na lista do WIA | A estação tem outro equipamento de imagem instalado (Epson L365); ligar ou desligar outro aparelho não pode trocar o scanner usado |
| DD-80 | **Página do SAR sempre em HTTPS, com origem exata.** A câmera só funciona em contexto seguro, e a proteção do agente é a origem exata configurada | Teste do R-34: webcam bloqueada na página em HTTP; Chrome 154 não pediu permissão de rede local |
| DD-81 | **Logs técnicos estruturados, minimizados e correlacionados.** Uma linha JSON por evento, só com campos de uma lista permitida: instante, nível, processo, módulo, código do evento, id da requisição, id interno do usuário, perfil, duração, resultado, tipo do erro e nome da restrição — o que não está na lista não é escrito. Exceção registrada pelo tipo (campo `erro`, nome da classe), módulo e nome da restrição violada (campo `restricao`, só em erro de banco), nunca pela mensagem nem pelos argumentos. *Emenda de 2026-10-06: campos `erro` e `restricao` acrescentados à lista, para que o registro da exceção exigido acima tenha campo próprio.* Acesso HTTP registrado sem parâmetros de URL; **toda busca com termo de paciente é POST**; o Caddy descarta a query. MySQL de produção sem log geral e sem log de consultas lentas; diagnóstico pelo `performance_schema`, que agrupa sem valores. Saída padrão dos contêineres com rotação do Docker; guarda de 90 dias, fora do backup; acesso só do TI. Firewall registra conexões recusadas (QAS-12); o agente guarda só metadados. A auditoria ganha a sessão e o id da requisição (migração 0003), que entram no hash | RNF-624. O comportamento padrão de servidor web, banco e Python grava URL com busca, valor de chave duplicada e instruções com literais — todos com dado de paciente. A correlação por requisição e por sessão completa a rastreabilidade: da ação auditada às linhas técnicas da mesma requisição, e de um registro à linha do tempo da sessão |
| DD-82 | **Log binário do MySQL desligado.** O banco do SAR roda com `--disable-log-bin`; log geral e log de consultas lentas também desligados. `verificar_esquema.sh` confere as três configurações | Não há réplica, e o RPO é atendido pelo dump diário (QAS-04: 24 h) e pela cópia semanal (QAS-15: 7 dias); recuperação a um ponto no tempo não é requisito. A recuperação após queda do InnoDB usa o redo log, não o binlog. Ligado, o binlog guardaria cópia das linhas alteradas, com dado de paciente, inclusive de cadastro anulado (DEC-61), sem a proteção e o horizonte já definidos para o backup (DD-04). Se um dia houver réplica ou exigência de ponto no tempo, religar com cifragem do binlog e guarda curta, por nova decisão |
| DD-83 | **Senha sem complexidade, só contra as muito fracas.** *Revista em parte pela DD-124: passam a ser obrigatórias uma maiúscula e um caractere especial.* Revisa o item 4 do §5.2: de 8 a 64 caracteres, e no máximo 72 bytes em UTF-8 (limite do bcrypt, que 64 caracteres acentuados podem ultrapassar); sem regra de composição. Recusada se constar de uma lista local curta de senhas comuns, se for sequência ou repetição (`12345678`, `abcdefgh`, `aaaaaaaa`) ou se contiver o login ou uma parte do nome do usuário (`marco123`). Hash bcrypt com custo 12 | Regra de composição atrapalha o uso no balcão e leva a senha anotada ao lado do monitor. O bloqueio progressivo (§5.2) e a rede só local (RF-1007) limitam a adivinhação; o que se bloqueia é o que um atacante tentaria primeiro |
| DD-84 | **Proteção contra requisição forjada (CSRF) por SameSite e origem.** Cookie de sessão `SameSite=Strict`, e todo POST confere o cabeçalho `Origin` contra a origem configurada do SAR (a mesma da DD-80), recusando com 403 se divergir ou faltar. Ação que muda estado é sempre POST; GET nunca altera nada. Sem token de formulário. A página vai com `Referrer-Policy: same-origin`: com `no-referrer`, o navegador envia `Origin: null` até nos formulários do próprio SAR | O navegador anexa o cookie a requisições vindas de outro site; `Strict` impede isso, e a origem cobre navegador que ignore o atributo. Com navegador atualizado na estação (RNF-616), dá a mesma proteção do token, sem obrigar cada formulário e cada chamada do htmx a carregá-lo |
| DD-85 | **Superusuário só em desenvolvimento; primeiro TI pela linha de comando.** Em desenvolvimento (`SAR_AMBIENTE=desenvolvimento`), um superusuário escolhe no cabeçalho com qual dos cinco perfis age; cada ação passa pela matriz do §4 com o perfil escolhido, e o log técnico registra o perfil. Fora do desenvolvimento a troca de perfil não existe, a linha de comando recusa criar superusuário e o servidor recusa subir se houver superusuário configurado. O ambiente padrão é produção. Na implantação, o primeiro usuário TI é criado por `sar criar-usuario-ti`, pelo mesmo serviço da tela, com senha provisória, troca obrigatória e auditoria | Acesso a todas as telas durante a construção sem um sexto perfil, que contrariaria o RF-1001 e o RF-1004. Inserir o primeiro usuário direto no banco deixaria a criação fora da trilha e sem a validação do serviço |
| DD-86 | **Âncora no rodapé dos documentos, sem anotação manual (DEC-74).** Revisa o §13.2 e o item 3 do DAS, A.2. O código de integridade — os 16 primeiros caracteres hexadecimais do hash da âncora mais recente, em quatro blocos, com o número do registro e a data — sai automaticamente no rodapé de todo relatório (tela, PDF e XLSX) e de todo documento emitido (DOC-01 a DOC-07). Não há pendência nem anotação. Numa investigação, o TI ou a administração conferem o código de qualquer documento guardado contra a trilha (`acesso.ancora.conferir`); a conferência é auditada. As colunas `anotada_em` e `anotada_por` foram removidas pela migração 0004, e o `sar_web` não tem mais privilégio de alteração na `auditoria_ancora` | A anotação mensal era uma tarefa a mais, fácil de esquecer. Os documentos já saem e ficam guardados com outras pessoas — arquivo da administração, convênios, secretaria, pacientes —, fora do alcance de quem controla o servidor: alterar a trilha exigiria alterar todas essas cópias. Com 64 bits, forjar uma trilha reescrita com o mesmo começo de hash é inviável. O backup diário continua levando a âncora |
| DD-87 | **Sempre ao menos um TI ativo.** O último usuário TI ativo não pode ser inativado nem ter o perfil trocado, por ninguém, nem por ele mesmo; redefinir a senha e registrar o termo continuam possíveis. A verificação trava as linhas dos TIs ativos antes de contar, para que duas inativações simultâneas não deixem o sistema sem TI | Sem TI ativo, ninguém administra usuários nem parâmetros técnicos; a recuperação dependeria da linha de comando no servidor (`sar criar-usuario-ti`). Em produção, é um transtorno evitável |
| DD-88 | **Consulta de CEP: ViaCEP e, na falha, BrasilAPI.** Concretiza a fonte alternativa da AD-23. O cliente consulta o ViaCEP (`viacep.com.br`) e só recorre à BrasilAPI (`brasilapi.com.br`) quando o principal não responde, responde com erro ou com conteúdo ilegível; CEP declarado inexistente pelo principal não é reconsultado. Cada fonte tem tempo limite de 3 segundos, só HTTPS, sem seguir redirecionamento, e a requisição leva apenas o CEP de 8 dígitos no caminho — nenhum cabeçalho, cookie ou parâmetro identifica a clínica ou o paciente. As duas fontes fora do ar resultam em `IndisponivelExterno`: o cadastro grava com o CEP não verificado e a pendência aparece (QAS-03). CEP que as fontes não conhecem tem o mesmo tratamento, sem bloquear a gravação: a base dos Correios demora a incluir logradouro novo. A consulta é feita antes da transação, e só quando o CEP muda; na resolução da pendência, a recepção pede a verificação de novo. Os dois domínios entram na lista de destinos de saída (RNF-611). Só `sar.modulo_02_cadastro.cep` importa o httpx | Fonte única cai sem aviso e, sem limite publicado, um bloqueio do ViaCEP pode durar tempo indeterminado. Tempo limite somado de 6 segundos no pior caso mantém o cadastro usável |
| DD-89 | **Anulação apaga os dados pessoais do cadastro.** Na aprovação da anulação (RF-1008, §6.9), a linha do paciente fica só com o id, a data da anulação, a de criação e a versão: prontuário, nome, nascimento, sexo, nome da mãe, CPF, CNS, RG, naturalidade, endereço e CEP passam a nulo, e os contatos e telefones são excluídos. Prontuário, CPF e CNS ficam livres para o cadastro correto. A migração 0005 torna `prontuario` e `nome` anuláveis, com verificação no banco de que só o paciente anulado pode ficar sem eles; para os demais, o mínimo da P-03 continua valendo. Períodos e coberturas permanecem, sem dado pessoal, porque outros registros apontam para eles. A trilha de auditoria guarda os valores nas operações anteriores de criação e edição; o registro da anulação não os repete | O cadastro criado por engano, em geral com o número de outra pessoa, não pode bloquear o cadastro certo nem manter dado pessoal visível no banco; a trilha continua íntegra (DD-03) e responde quem cadastrou, quem anulou e o que havia |
| DD-90 | **Busca de paciente auditada pela ação, não pela tecla.** Na lista de pacientes com filtro enquanto se digita, a trilha registra `cadastro.paciente.buscar` (só a quantidade, DD-10) uma vez ao abrir a tela e uma vez a cada busca confirmada pelo botão Buscar ou pela tecla Enter. As filtragens intermediárias, feitas pelo htmx a cada pausa na digitação, e as páginas trazidas pela rolagem não geram registro. A filtragem só começa com 3 caracteres e meio segundo depois da última tecla; com 1 ou 2, a lista fica como está. O acesso ao dado de um paciente continua auditado na abertura da ficha (DEC-55) | Em uso, uma busca simples gerou oito registros em oito segundos, e a trilha é encadeada e guardada por cinco anos. O registro da busca não identifica pacientes, só a quantidade: registrar cada tecla polui a trilha sem acrescentar quem viu o quê, que a ficha já responde |
| DD-91 | **Sem data de implantação, nenhuma sessão é devida.** Complementa a DD-23 e a DD-51. Enquanto o parâmetro `data_implantacao` estiver vazio, o calendário não produz sessão devida nem vaga prevista: a tela inicial não mostra turno e avisa que o TI precisa definir a data; marcar ausência, acrescentar paciente e confirmar são recusados; o balanço do mês fica sem previstas. Escalas, trocas e extras da enfermagem continuam podendo ser registradas, porque preparam a operação. Sessão anterior à data de implantação também não é devida | A RN-05 faz as séries começarem na implantação, e nenhuma data suposta serve: tomar o dia de hoje apagaria o passado a cada dia, e tomar a data do primeiro registro criaria urgências falsas para todas as sessões anteriores. Com a data vazia, o sistema ainda não está em operação, e o aviso leva quem pode corrigir a fazê-lo |
| DD-92 | **Aniversariantes do dia: só quem está em tratamento.** O lembrete da tela inicial (RF-909) lista os pacientes não anulados com período que cobre a data e nascidos nesse dia e mês. Quem nasceu em 29/02 aparece em 28/02 nos anos que não são bissextos. Só nome, só na tela inicial, sem registro na trilha (§4.5, §10) | O lembrete serve para a recepção cumprimentar quem vem à sessão; listar quem teve alta, foi transferido ou faleceu seria constrangedor e inútil. Sem a regra do 29/02, essas pessoas nunca apareceriam em três de cada quatro anos |
| DD-93 | **Tela inicial: atualização que não atrapalha e sessões antigas em lista.** Complementa a DD-57 e a DD-76. A atualização automática de cada minuto espera o minuto seguinte enquanto há campo com foco ou formulário aberto no painel (busca para acrescentar, motivo da sessão não realizada). As sessões de dias anteriores sem confirmação aparecem com os quadros até duas, as mais antigas; as demais, numa lista com o link de cada uma | A atualização troca o painel inteiro e apagaria o que a recepcionista está digitando. Sem limite, o começo da operação (todas as sessões desde a implantação sem confirmar) empurraria o turno do momento para o fim da tela |
| DD-94 | **Rotas de captura autenticadas só pelo token da ingestão.** As rotas `/captura/ingestoes/<id>/…`, chamadas pelo módulo de câmera (foto; até a DD-122, também pelo agente da estação), não usam o cookie de sessão: cada chamada traz o token de uso único da ingestão no cabeçalho `Authorization`, conferido pelo hash (DD-05), com o prazo do token e o estado da ingestão. Por não dependerem do cookie, ficam fora da conferência de `Origin` da DD-84, que existe contra requisição forjada com a sessão de quem está logado. O token deixa de valer na conclusão, no cancelamento ou no prazo | O agente não é uma página e não manda `Origin`; exigir cookie obrigaria o agente a guardar a sessão da recepcionista. O token de uso único, ligado a uma ingestão de um paciente e de um tipo, limita o estrago de um vazamento a uma digitalização aberta por no máximo 10 minutos (SEG-01) |
| DD-95 | **Antimalware fora do ar: a ingestão espera, nunca segue sem varredura.** Se o clamd não responde ou responde fora do protocolo na etapa 4 (§8.3), o worker devolve a ingestão a "recebida" e tenta de novo no laço seguinte (DD-63), sem gravar nada fora da quarentena; o motivo vai só ao log técnico, sem dado do paciente. A espera termina pela própria varredura ou pela expiração de 24 h (DD-34). Detecção e assinaturas vencidas (SEG-21) continuam rejeitando, como na §8.3 | A §8.3 trata a detecção e a base vencida, mas não a indisponibilidade do serviço. Rejeitar por falha de infraestrutura obrigaria a recepcionista a digitalizar de novo por um problema que não é do papel; seguir sem varredura quebraria a SEG-09. Esperar preserva as duas coisas, e a fila parada aparece na pendência 14 |
| DD-96 | **A varredura roda mesmo quando a validação recusa, e a detecção prevalece.** Complementa a §8.3: o worker submete ao ClamAV todos os arquivos recebidos, tal como chegaram, inclusive quando a etapa 3 já os recusou. Se houver detecção, o motivo gravado é `malware.detectado`, com o nome da assinatura só na trilha (SEG-24), no lugar do motivo da validação | O antimalware reconhece a maior parte das ameaças pelo arquivo inteiro, a começar pelo próprio EICAR, que só é detectado no início do arquivo. Um executável com extensão permitida seria recusado pela validação como tipo não permitido e a detecção nunca ficaria registrada, frustrando o CT-DOC-02 e a evidência da SEG-24. Varrer o original custa uma chamada ao clamd por arquivo e não muda o desfecho, que continua sendo a rejeição |
| DD-97 | **Assinaturas do antimalware consultadas na hora.** A pendência 18 (§11.1) pergunta ao clamd a data da base de assinaturas a cada contagem, pelo comando VERSION, com tempo máximo de 2 s, em vez de guardar a data no banco. Base mais velha que `antimalware_idade_maxima` ou clamd sem resposta aparecem como a mesma pendência, para o TI, sem dado de paciente | Não há tabela para o estado do antimalware, e uma data gravada pelo worker envelheceria justamente quando o worker para. A consulta é local, no loopback do servidor, e dura milissegundos; o clamd fora do ar é o caso mais grave de assinaturas indisponíveis (SEG-21) e precisa aparecer |
| DD-98 | ~~**Agente de captura em porta fixa do loopback, a única exceção da CSP.**~~ **Revisada pela DD-122: sem agente, sem exceção.** O agente escuta em `http://127.0.0.1:47830` (porta mudável pelo TI, nos dois lados: `SAR_AGENTE_PORTA` no servidor e a configuração do agente na estação). A política de conteúdo da página (DD-09) ganha `connect-src 'self' http://127.0.0.1:47830`, e nada mais; a foto pela câmera não precisa de exceção, porque vai ao próprio servidor. A tela de digitalização chama o agente em `POST /capturar` com o id da ingestão, o token e a origem do papel (§8.5) e acompanha a ingestão pelo servidor | O endereço `127.0.0.1` é contexto confiável para o navegador, sem conteúdo misto mesmo com a página em HTTPS, e não é alcançável de outra máquina. Porta fixa, fora da faixa dinâmica do Windows e de serviços conhecidos, deixa a CSP exata em vez de liberar qualquer porta local |
| DD-99 | **Base vencida: recarregar antes de recusar.** Complementa a §8.3 (etapa 4) e a SEG-21. Quando a base de assinaturas carregada no clamd passa de `antimalware_idade_maxima`, o worker pede a recarga (comando RELOAD) e devolve a ingestão à fila, como na DD-95. Se a base continuar vencida dois minutos depois da recarga, a ingestão é recusada com `antimalware.assinaturas_vencidas`, e a pendência 18 segue para o TI. Enquanto a base estiver vencida, nova recarga é pedida a cada hora | Visto no uso: o atualizador do contêiner baixou a base nova no mesmo instante em que o clamd subia, depois de o computador ficar desligado, e o clamd continuou com a base antiga em memória ("Clamd was NOT notified"). A foto foi recusada por um problema que uma recarga resolvia. Recarregar não enfraquece a SEG-21: a idade é conferida de novo depois, e a base realmente desatualizada continua recusando |
| DD-100 | ~~**Agente com servidor HTTP só na homologação, por chave explícita.**~~ **Revisada pela DD-122: sem agente.** Complementa a DD-80 e o §8.5. A configuração do agente exige servidor `https://` e o certificado raiz da clínica; com `"desenvolvimento": true`, e só com esse valor, aceita `http://` sem certificado e registra o aviso no log da estação. A configuração de produção não tem a chave, e o arquivo só é editável pelo TI (DD-39) | O "pronto" do Incremento 4 inclui medir a captura real na estação (RNF-208), e o HTTPS com a autoridade interna só chega com a implantação (Incremento 8). Sem a chave, a medição exigiria montar a autoridade antes da hora. Exigir o valor `true`, e não qualquer texto, evita ligar o modo por engano |
| DD-101 | **Uma cobertura por período.** Revisa a DD-70 e a DD-14, pela DEC-75 (emenda à RF-302 e à INV-09). A cobertura vale do início ao fim do período de tratamento e não tem data própria: a coluna `vigencia_inicio` sai e a unicidade passa a ser do período (`uq_cobertura__periodo`, migração 0006). Registrar cobertura só é aceito no período aberto que ainda não tem (`INV-09`; período encerrado: `cobertura.periodo_encerrado`); a cobertura informada no cadastro ou no retorno já entra assim. Trocar de cobertura é registrar o evento que encerra o período e abrir outro com a cobertura nova; o histórico de cobertura é o histórico dos períodos. A migração recusa rodar com período que ainda tenha mais de uma cobertura | Visto no uso: o "Registrar nova cobertura" deixava acumular vigências no mesmo período (inclusive repetidas e com início futuro), lidas na ficha como dois tratamentos abertos ao mesmo tempo. Com a cobertura presa ao período, a regra fica no banco, e não há vigência para conferir |
| DD-102 | **Parentesco do contato em lista fechada.** Detalha a RF-201. O parentesco, opcional, só aceita um destes valores: Cônjuge, Filho ou filha, Pai ou mãe, Irmão ou irmã, Outro parente, Vizinho ou amigo (`PARENTESCOS`, no contrato do MOD-02). A regra fica no serviço (`contato.parentesco`), para o novo cadastro e a ficha, que passam a oferecer a mesma lista. A migração 0007 converte o que estava gravado fora da lista em "Outro parente", sem guardar o texto antigo e sem registro de auditoria, por ser ajuste de dado de desenvolvimento antes da implantação | Visto no uso: o novo cadastro oferecia a lista, mas a ficha aceitava texto livre ao incluir e ao editar o contato, e o dado ficava diferente para a mesma relação |
| DD-103 | **Modelos iniciais embutidos como versão 0.** Os cinco modelos .docx iniciais (DOC-02, DOC-03, DOC-04, DOC-07 e crachá), feitos a partir dos formulários em branco da clínica (DEC-76), vêm no pacote do sistema. Sem versão enviada pela administração, ou depois de reverter a ela, a emissão usa o arquivo do pacote e registra `versao_modelo = 0`. A versão 0 passa pela mesma validação da §9.2, num teste da integração contínua, e pode ser baixada como qualquer versão | A emissão funciona desde a implantação sem um envio manual por documento; `modelo_documento` exige quem enviou, e a versão de fábrica não tem autor no sistema |
| DD-104 | **Conversor em rede interna sem saída.** O conversor (Gotenberg, só com o LibreOffice) fica numa rede Docker `internal`, sem rota para fora; em produção só o web o alcança. Download, webhook, rotas de PDF e métricas desligados, e o LibreOffice recusa endereços públicos e privados. No desenvolvimento e no CI, em que a aplicação roda fora do Docker, uma ponte (socat) ligada às duas redes publica a porta só no loopback, sem dar saída ao conversor. A aplicação o chama por `SAR_CONVERSOR` | Concretiza o contêiner "isolado, sem saída" da DAS §7.2 e a DD-46 com uma imagem mantida, em vez de um servidor de conversão escrito no projeto |
| DD-105 | **Declaração de atendimento ao titular em leiaute fixo.** A declaração que acompanha a cópia ao titular (§15, RF-1009) é HTML convertido pelo WeasyPrint, com o cabeçalho institucional e o rodapé da DD-86; não é um modelo .docx | Documento do sistema, não um formulário da clínica; mantém os modelos .docx nos documentos que a clínica já usa (DEC-76) |
| DD-106 | **Ficha de cadastro (DOC-01) em leiaute fixo, só com o preenchido.** Revisa a linha do DOC-01 da §9.1. Cabeçalho institucional e uma lista rótulo–valor só dos campos preenchidos, na ordem da ficha, com contatos, telefones e períodos em qualquer quantidade; campo vazio não aparece. Gerada pelo WeasyPrint, com o rodapé da DD-86, e fora dos modelos .docx | DEC-76. A lista fechada sem laços nem condições (DD-42) não comporta lista de tamanho variável nem omitir o campo vazio; o conteúdo é só dado do cadastro, sem texto da clínica a editar (RNF-703) |
| DD-107 | **Frequência e balanço mensal num relatório só, chamado "Frequência mensal".** Revisa o catálogo da §9.3 (decidido em 05/11/2026, no uso das telas): a frequência mensal (RF-906) e o balanço mensal (RF-916) mostravam quase o mesmo. Um relatório, por competência e paciente opcional, com previstas, realizadas, ausências, reposições, ausências não compensadas e extras; a prévia do mês corrente (DD-47) usa as mesmas colunas. O bloqueio do mês incompleto (RF-913) e a marca de mês alterado (RF-915) continuam | As duas RF ficam atendidas sem repetir colunas; menos um relatório a escolher |
| DD-108 | **Recorte de datas num seletor só, e calendário próprio em português.** Onde a tela pede um intervalo (início e fim), as duas datas são escolhidas no mesmo calendário: o primeiro clique marca o início, o segundo o fim, com atalhos de mês e o teclado (setas, Page Up e Page Down, Enter e Esc). Os campos enviados continuam dois; sem script, a tela mostra os dois campos de data como antes. Vale para o período dos relatórios e para a trilha de auditoria. **Os demais campos de data usam o mesmo calendário, em português**, e não o do navegador, que segue o idioma dele: a data avulsa (relatórios, escalas, ficha, cadastro, parâmetros, titular) é digitada como dd/mm/aaaa ou escolhida no calendário (atalho "Hoje"; "Limpar" se não for obrigatória; dias fora do mínimo e do máximo indisponíveis); o mês (competência) sai de um quadro com os doze meses, com as setas trocando o ano e os atalhos "Mês passado" e "Este mês". O valor enviado continua no formato ISO (`aaaa-mm-dd`, `aaaa-mm`); sem script, voltam os campos do navegador | Pedido do uso (05/11/2026): escolher o recorte sem abrir dois calendários, e calendário em português em qualquer navegador. O servidor continua conferindo as datas e o intervalo |
| DD-109 | **Dados de cadastro escolhidos e gerados num relatório só.** Revisa a apresentação da §9.3 (decidido em 09/11/2026, no uso das telas): cidade (RF-903), convênio (RF-905), faixa etária (RF-910) e sexo (RF-911) deixam de ser escolhidos um a um. Na lista de relatórios, a seção "Pacientes e cadastro" é um formulário com uma caixa de seleção por dado, a data de referência comum e o modo do convênio (com o período quando é a cobertura no período); o resultado traz as tabelas escolhidas, como são, na ordem do catálogo, com os filtros comuns no alto e as marcas de cada uma junto dela. Na tela, cada tabela é um quadro numa matriz (quatro lado a lado na tela larga, dois na média, um na estreita), com a lista rolando por dentro e o total no rodapé; nos quadros que rolam (mais de oito linhas), o rodapé traz também uma pesquisa, que filtra as linhas enquanto se digita, sem diferenciar maiúsculas nem acentos, e mostra quantas estão à vista, sem mudar o total. Vale também para os blocos da ocupação por escala (paciente ou prontuário). Só na tela; sem script, fica só o total. O PDF e o XLSX são um arquivo só, com as mesmas tabelas na mesma ordem (na planilha, na mesma aba). Entradas (RF-902) e eventos (RF-904) passam para a seção "Frequência e escalas" só na tela. Os quatro dados de cadastro não têm mais tela própria nem exportação avulsa: saem só por esse relatório. As permissões não mudam (§4.5, P-20): cada dado continua gerencial, e cada um é auditado ao ver e ao exportar como antes (RNF-607) | Os quatro são contagens dos mesmos pacientes na mesma data: escolher juntos evita gerar e baixar quatro vezes. As tabelas e os números são os mesmos de cada relatório |
| DD-110 | **Fundo de vidro fosco com a marca da clínica.** Em todas as telas, inclusive a de entrar, o fundo é um vidro fosco no estilo dos vidros canelados dos anos 80 e 90: atrás dele, duas luzes desfocadas nos cantos (azul-acinzentado e cinza-fumê); nele, frisos verticais finos, uma faixa de luz na diagonal e a marca da clínica a 22%. A marca é um arquivo próprio do sistema (`static/img/fundo-marca.png`, já esmaecido, sem metadados), independente do logotipo cadastrado (RF-1202), por isso aparece antes do login sem expor endereço novo. Só CSS, sem script e dentro da CSP (DD-09); os cartões, o cabeçalho e o menu continuam opacos, e o contraste do texto não muda. No alto contraste, nas cores forçadas e na impressão, o fundo volta a ser liso | Pedido do uso (09/11/2026), validado em maquete: dar identidade às telas sem prejudicar a leitura |
| DD-111 | **Alarme de ocupação de disco por parâmetro técnico.** A pendência 19 (RNF-621) abre quando a ocupação medida pelo job de hora em hora passa do parâmetro "ocupação de disco que abre o alarme" (§10.1): 85% por padrão, de 50% a 95%, alterado pelo TI. O job mede as pastas montadas no worker (o armazenamento e as listadas em `SAR_DISCOS_MONITORADOS`) e grava na própria execução (`job_execucao.itens`) o percentual da mais cheia; a pendência compara a última medição com o parâmetro. É um alarme, não um limite: nada é bloqueado (decidido em 10/11/2026) | Disco cheio para tudo de uma vez: o banco deixa de gravar, a digitalização falha, o backup local não cabe. O alarme dá ao TI tempo de liberar espaço ou trocar o disco, e o valor pode acompanhar o tamanho do disco do servidor definitivo |
| DD-112 | **Execução manual de job pela linha de comando do servidor.** Revisa o §4.8 e a §13.3 (decidido em 10/11/2026): `agendamento.job.executar_agora` sai da tela. O TI executa um job marcado como manual na §13.1 no próprio servidor (`sar job executar <nome>`), com o contexto de sistema, a mesma trava (DD-61) e o mesmo registro em `job_execucao`; a execução é auditada. Pela tela, o TI só consulta as execuções (`agendamento.execucoes.ver`), sem botão | O worker é quem tem as pastas, o antimalware e o usuário de banco das rotinas (DD-58); a web não precisa de escrita em `job_execucao` nem de um canal de pedidos até o worker. Quem executa uma rotina manualmente já está no servidor para investigar |
| DD-113 | **TI identificado no terminal do servidor, sem sessão.** Os comandos que a matriz dá a uma pessoa, e não ao contexto de sistema, como `carga.simular` e `carga.efetivar` (§4.9), pedem login e senha no terminal (senha sem eco). O `AuthService.autenticar_terminal` faz a mesma conferência do `entrar` (senha, usuário ativo, bloqueio progressivo da §5.2, termo de ciência) e devolve o Contexto do usuário, mas **não abre sessão**, para não encerrar a sessão da tela (P-02). Troca de senha pendente se resolve pela tela. A trilha registra a entrada com o motivo "terminal", e as operações seguintes ficam em nome do usuário | A matriz §4.9 dá a carga ao TI e não ao sistema; com o contexto de sistema, a trilha perderia quem rodou a carga. Abrir sessão derrubaria o TI logado na tela |
| DD-114 | **Papel de cada planilha na carga, exceção de linha e aviso de campo.** Detalha a §14.1 com o perfilamento da fase 1 (`docs/fase1-*.md`), decidido em 11/11/2026. **P1** (endereços e telefones) é a base e prevalece (RN-04); traz o próprio início do tratamento. **P4** (entradas) só completa o que falta na ficha (início, CPF, CNS, CEP) e confere o que já existe, pelo prontuário em forma numérica (ND-48; a ficha sem prontuário, pelo CPF ou pelo nome, na DD-117): CPF ou CNS divergente vira aviso; linha da P4 sem ficha correspondente é contada como "fora da base" e a sem prontuário como "sem prontuário", sem virar exceção; ficha sem linha na P4 é importada com aviso. PLANO e CNES da P4 não são usados (DEC-73). **P3** (eventos) é só conferida, pelo nome normalizado, porque não tem prontuário; nenhum evento é gravado (RN-05). **Exceção de linha** é a ficha que não vira paciente (ilegível, rótulo desconhecido ou repetido, sem o mínimo da P-03, prontuário, CPF ou CNS já usado, evento de saída na P3) e precisa de tratamento antes do aceite. **Aviso de campo** é o valor que não entrou ou foi presumido (CPF, CNS, CEP, IBGE, telefone, contato, convênio, DDD presumido, endereço incompleto, divergência com a P4): o paciente entra, o caso vai ao relatório (RF-1106) e a pendência 1 cuida do resto. Ajustes do uso com a P1 real (18/11/2026): bloco sem nenhum rótulo de ficha (um título, uma nota) não é paciente nem exceção, e é contado à parte ("sem ficha", P1 = importadas + exceções + sem ficha); no telefone, o parentesco vale antes ou depois do nome ("ESPOSA NOME" e "NOME (esposa)"), e um contato sem parentesco cujo nome é parte do nome do paciente é o telefone do próprio paciente; o trecho de uma célula que a leitura não encaixa (endereço, documentos, texto antes do primeiro telefone) fica como sobra, cifrado com a ficha, e vira o aviso `p1.sobra_<campo>`; o relatório mostra os que constam na P3 num cartão próprio, a linha de rótulo desconhecido marcada na ficha e os avisos por paciente. Pelo perfil mascarado da P1 real (18/11/2026): rótulo fora do dicionário vale pelo trecho (MAE, NASC, DOC, CEP, FONE…), e rótulo longo é texto fora do lugar; um rótulo que só contém PACIENTE ("CONTATO DO PACIENTE") vale pelo trecho, sem cortar a ficha; linha sem rótulo e com texto continua a de cima; o prontuário vale com ou sem o "Nº"; o CNS vale sem o rótulo (15 dígitos); o zero do DDD antigo (064) sai, e o celular de 8 dígitos começado por 6 a 9 ganha o 9, com aviso; sem SETOR, JARDIM ou VILA, o fim do endereço é o bairro, com aviso; a cidade sem código é achada pelo nome exato entre os municípios de Goiás, com aviso; na P3, a célula sozinha terminada num ano ("ANO 2015", "ALTAS 2015") é cabeçalho de bloco. Segunda rodada do perfil: "DATA DE …" com data é nascimento quando não é início; data numa linha de texto fica de fora com aviso, sem derrubar a ficha; telefone escrito na linha do convênio vai para os telefones, e o convênio fica só o nome; CNS escrito na linha do início vale se a ficha não tiver outro; linha da mãe com número de prontuário gera aviso. Terceira rodada (relato do uso, 18/11/2026): uma ficha começa na linha de rótulo iniciado por PACIENTE que vem depois da faixa preta entre as fichas (a faixa vale mesmo com texto escondido, e as linhas vazias entre elas não contam); o prontuário não entra na regra, porque há fichas sem número; linha vazia não separa nada, e a faixa seguida de outra coisa também não; o título no alto da aba fecha num bloco próprio, sem rótulo de ficha, contado à parte; linha que não é da ficha não a derruba: fica de fora como sobra "linha", com o aviso `p1.linha_nao_reconhecida`, e marcada na conferência; data gravada como número serial do Excel (10000 a 73050) é lida como data; a planilha é copiada à mão, e o rótulo repetido lê o campo que falta na ficha: o da sua posição no padrão de 9 linhas (paciente, mãe, nascimento, endereço, cidade, telefone, documentos, convênio, início), se nenhum rótulo da ficha o tem, ou o único campo ausente; campo de data só com data; sem candidato, continua exceção de rótulo repetido (aviso `p1.rotulo_trocado`). Nome não tem dígito: o número da linha do paciente é o prontuário, com ou sem "Nº", "N°" ou "PT"; com mais de um número sem o PT, nenhum vale (aviso `p1.prontuario_ambiguo`). A tela marca como não reconhecido só o rótulo que a leitura não reconhece. Cada presunção vira aviso para a conferência. Na P1, a carga lê a única aba visível com fichas (ao menos 3 rótulos da ficha na coluna A): uma tabela com os mesmos nomes no cabeçalho e as abas ocultas ficam de fora, e mais de uma aba visível com fichas é recusada; na P4, a primeira aba visível. Conta por planilha: P1 = importadas + exceções; P4 = ligadas + fora da base + sem prontuário; P3 = casadas + sem correspondência. O CID é descartado na leitura e só contado (ND-45). A recepção confirma no dia o número de pacientes em tratamento, conferido contra a escala (R-16 da fase 1), e a administração o informa no aceite: ele fica no lote e na trilha. Migração 0009: `carga_linha.avisos`, `carga_linha.amostra_rodada` e `carga_lote.ativos_confirmados` | A §14.1 foi escrita antes do perfilamento detalhado: a P4 tem cerca de 700 linhas, quase todas históricas, e a ficha da P1 já tem o início; tratar cada linha histórica como exceção enterraria o relatório, e a P4 "trazer o início" contrariaria a RN-04. A distinção entre exceção e aviso deixa a conta da §14.2 fechar sem esconder nada |
| DD-115 | **Metadados da imagem fora da busca de outros formatos no logotipo.** Complementa a DD-50 (decidido em 17/11/2026). A conferência percorre a estrutura do arquivo antes de procurar marcas de outro formato (o critério da SEG-04): no PNG, os blocos de texto, XMP, EXIF e credencial de conteúdo (`tEXt`, `iTXt`, `zTXt`, `eXIf`, `caBX`) não são varridos, e qualquer coisa depois do IEND é recusada; no JPEG, os segmentos APP0 a APP15 e de comentário não são varridos, e o resto, inclusive o que vem depois do fim da imagem, continua. Bloco que passa do fim do arquivo é imagem inválida. A recusa por marca tem código e mensagem próprios (`logotipo.outro_formato`: "a imagem traz conteúdo de outro formato; salve de novo como PNG ou JPEG"), separados da assinatura errada (`logotipo.tipo`) | Visto no uso: o PNG da clínica trazia uma credencial de conteúdo (C2PA) com uma miniatura em SVG, e era recusado como "não é PNG". Esses metadados nunca chegam ao arquivo gravado, porque o reencode gera um PNG novo, sem metadados. A busca continua onde o conteúdo escondido teria efeito, e a cauda depois do IEND, o truque real do poliglota, passa a ser recusada de forma explícita. No JPEG não se recusa a cauda: as câmeras gravam ali uma segunda imagem (MPF) |
| DD-116 | **CEP único do município confirmado pela recepção.** Complementa a DD-68 e a QAS-03 (decidido em 18/11/2026). CEP de oito dígitos terminado em 000 é o CEP único do município (`cep_generico`, no MOD-02), calculado, não armazenado. Não verificado, ele continua na pendência de cadastro incompleto, descrito como "CEP do município a confirmar com o paciente". Na ficha, além de consultar o serviço de novo, a recepção pode confirmar o CEP com o paciente (`PacienteService.confirmar_cep_generico`, sob `cadastro.paciente.atualizar`): o CEP passa a verificado, sem consulta externa, e a trilha registra `cep_verificado` e `cep_confirmado_com_paciente`. CEP de rua não se confirma assim (`cep.nao_generico`): só pelo serviço. Mudar o CEP desfaz a confirmação, como desfaz a verificação | Visto no uso: na carga, as cidades pequenas da região (por exemplo, Caiapônia) vêm com o CEP único do município, porque não há CEP por rua. O serviço só diz que o número existe, não que o paciente mora lá; quem sabe é o paciente. Sem esta saída, a pendência desses cadastros não se resolvia |
| DD-117 | **Cruzamento da P1 com a P4 pelo CPF, pelo CNS e pelo nome.** Revisa a DD-114 no papel da P4 (decidido em 18/11/2026). A ligação pelo prontuário continua a primeira. A ficha da P1 sem prontuário procura, nas linhas da P4 cujo prontuário nenhuma ficha da P1 usa, as que têm o mesmo CPF, o mesmo CNS ou o mesmo nome normalizado; um CPF ou CNS diferente do da ficha desfaz o candidato. Se sobra um prontuário só, a ficha recebe esse número e é completada como as outras, com os avisos `p4.completou_prontuario` e `p4.ligada_por_cpf`, `p4.ligada_por_cns` ou `p4.ligada_pelo_nome`; com mais de um, nada é ligado (`p4.ligacao_ambigua`) e a ficha segue para a mínima da P-03. Com várias entradas do mesmo paciente, cada campo vem da entrada mais recente que o tem, e não só da mais recente. Todo campo vazio na ficha que a P4 tem vem dela: prontuário, nome, cidade, início, CPF, CNS e CEP, cada um com o aviso `p4.completou_<campo>`; nome e cidade só completam, sem conferir, porque a grafia varia entre as planilhas. CPF gravado como número no Excel recupera os zeros à esquerda. A P1 continua prevalecendo no que tem | Visto no uso: um paciente sem CPF na P1 tinha o CPF na P4, numa entrada antiga, e a carga não o trazia; em 23/11/2026, uma ficha com "PACIENTE:" vazio, ligada à P4 pelo CPF, caía como sem nome. A P4 é a fonte que tem mais documentos; a ligação por CPF é segura, e a pelo nome só vale quando o nome aponta um prontuário só e nenhum documento contradiz. Cada ligação fora do prontuário vira aviso para a conferência |
| DD-118 | **Cadastro pela tela a partir da exceção da carga.** Complementa a P-28 e a DD-114 (decidido em 23/11/2026, maquete aprovada). No relatório da carga, a exceção de falta do mínimo, de rótulo repetido, de rótulo desconhecido ou de campo ilegível ganha o botão "Cadastrar com estes dados". Ficam de fora quem consta na planilha de eventos, o prontuário, CPF ou CNS já usado e a ficha ilegível. O botão relê a ficha do conteúdo cifrado da linha (a mesma leitura da carga, completada pela P4, mas tolerante ao rótulo repetido, que vira trecho que não entrou), audita a consulta como `carga.excecoes.ver` e grava o resultado como o rascunho do Novo cadastro do usuário, com a linha da carga junto. O cadastro abre preenchido, com a ficha da planilha num quadro e a etiqueta "da planilha de entradas" nos campos que vieram da P4. Ao salvar o paciente, a linha fica como importada à mão, ligada a ele, e a tela volta ao relatório. "Voltar ao relatório sem cadastrar" descarta o rascunho e deixa a exceção como estava. Se o usuário já tem um rascunho de outro cadastro, ele só é substituído com a confirmação. Sem nome na ficha, o card mostra o nome da planilha de entradas, dito de onde veio. Nenhum dado vai à URL: as rotas levam só o id da linha. Sem mudança de esquema nem de permissão: a guarda é `carga.conferencia.registrar`, mais `cadastro.paciente.criar` no salvamento | Pedido no uso: cadastrar a exceção pela tela obrigava a redigitar a ficha que a carga já tinha lido e, depois, voltar ao relatório e digitar o prontuário para dar baixa. Abrir o cadastro dentro do card duplicaria o formulário, com validação, rascunho, CEP e aviso de duplicidade; levar à tela de cadastro mantém um caminho só para criar paciente (DD-67) |
| DD-119 | **Solução da exceção da carga: seletor e tríade conferida.** Complementa a P-28 e a DD-118 (decidido em 24/11/2026, maquete aprovada). "Cadastrei pela tela" e "Descartar" viram um seletor de duas posições: antes da escolha não aparece campo nenhum; com uma marcada, só o campo dela (prontuário do cadastro ou motivo do descarte), pelo CSS, sem script. O serviço ignora o campo da outra opção. No "Cadastrei pela tela", a tríade do cadastro indicado pelo prontuário (nome, data de nascimento e nome da mãe) tem de bater com a da ficha, lida do conteúdo cifrado e completada pela P4, ou a solução é recusada (`carga.triade_nao_confere`, com os itens que diferem, nunca os valores). Nomes sem acento, caixa nem espaço a mais. Item vazio na ficha não é comparado; presente na ficha e vazio no cadastro diverge; ficha sem nenhum dos três recusa (`carga.triade_sem_dados`). O cadastro aberto pelo botão da DD-118 não é conferido | Visto no uso: com os dois campos à vista, a recepção podia preencher os dois e registrar sem saber qual valia. Sem a conferência, um prontuário digitado errado liga a exceção ao paciente errado, e a ligação sai da carga como verdade; a tríade é o critério de identidade que o cadastro já usa (INV-08). No caminho da DD-118, o cadastro nasce da própria ficha, e o que a recepção mudou foi correção da planilha |
| DD-120 | **Eliminação do cadastro ao fim da guarda (DEC-77, RF-112).** O prazo é derivado como o dos documentos (DD-01): sem período aberto, vinte anos a contar do último registro, que é o evento de saída mais recente ou o último documento incorporado; com período aberto, não há prazo. Vencido, o cadastro vira a pendência 21, da administração, calculada como as outras (DD-56). A administração aprova na tela dos cadastros ao fim da guarda (`cadastro.paciente.aprovar_eliminacao`), e a aprovação fica em `eliminacao_cadastro`. O job diário `eliminacao_cadastros` (§13.1) elimina os aprovados na execução seguinte, cada um na sua transação e sob a trava do agregado: confere de novo o prazo, descarta os documentos que restarem como na DD-04 (a aprovação é a autorização da DEC-42, registrada como autorizador), apaga os dados pessoais, os contatos e os telefones e marca `paciente.eliminado_em` (`cadastro.paciente.eliminar_fim_guarda`, auditado sem os valores). Se o paciente voltou ao tratamento ou recebeu documento novo depois da aprovação, ela é desfeita e registrada na trilha. Nenhum processo fica esperando a aprovação: cada execução lê o que já foi aprovado. Ao contrário da anulação (DD-89), o cadastro eliminado continua existindo para os outros módulos: períodos, eventos, presenças e alocações ficam ligados a ele, a leitura do cadastro (§6.7) devolve a identificação neutra "Cadastro eliminado ao fim da guarda", e as contagens antigas de entradas, sessões e frequência não mudam. Ele sai da busca, da ficha, das alterações e das pendências. O `sar_worker` ganha UPDATE só nas colunas pessoais, na marca e na versão do paciente, DELETE em contatos, telefones e aprovações desfeitas, e o descarte do documento (migração 0010, §12.3) | A guarda do cadastro acompanha o prontuário (ERS §3.4.4), mas nada a encerrava: o dado ficaria para sempre. A aprovação humana segue a do descarte de documentos (DD-04); a execução pela rotina, e não na aprovação, deixa a eliminação num lugar só, conferida de novo no momento em que acontece. Manter os fatos sem identificação preserva as estatísticas da clínica sem dado pessoal |
| DD-121 | **Relatórios de cadastro por período (DEC-78).** Revisa a DD-109 nos filtros: cidade, convênio, faixa etária e sexo saem num período só, escolhido no seletor de período (DD-108), com o mês corrente até hoje como padrão; a data de referência e o modo do convênio saem. Conta cada paciente uma vez, se esteve em tratamento em algum dia do período (um período de tratamento que toca o intervalo, contando o dia do evento, P-09); o cadastro eliminado ao fim da guarda conta como não informado (DD-120). A faixa etária usa a idade no último dia em tratamento dentro do período: o fim do intervalo, ou o dia do evento de quem saiu antes. A média de idade, com uma casa decimal e quantos têm nascimento, sai como nota da tabela (`Tabela.notas`), na tela, no PDF e no XLSX. O convênio é sempre a cobertura vigente no período, como já era o segundo modo. O início da série (RF-907) vai uma vez, nos filtros do alto do relatório composto. O seletor de período ganha os atalhos "Últimos 7 dias" e, quando a página informa a data de implantação (`data-implantacao`, pelo `RelatorioService.implantacao`), "Desde a implantação". A ocupação por escala (RF-908) continua numa data de referência | Pedido da homologação: com um período, "Desde a implantação" mostra todos os que já passaram pelo sistema, sem tabela nova nem cópia de dados, e o mês ou a semana mostram o movimento recente. A data de referência é o caso de um dia só, que o seletor também faz |
| DD-122 | **Digitalização pelo servidor, pela rede (R-43; revisa a AD-17).** Revisa a DD-39, a DD-77, a DD-79, a DD-98 e a DD-100; a DD-78 (documento em tons de cinza) e a DD-80 (página em HTTPS, pela câmera) continuam. O servidor aciona o scanner da recepção por protocolo padrão, o WSD (WS-Scan) ou o eSCL, preferido quando o aparelho fala os dois, e entrega cada página à ingestão aberta, pelo token dela, como o agente fazia: o resto do §8.3 não muda e nada é gravado fora da quarentena (SEG-28). Não há software na estação. **Busca:** pedida pela tela; o servidor sonda por WS-Discovery (para o grupo multicast e para cada endereço) e varre a faixa da rede da recepção atrás de `/eSCL` e dos metadados WSD. A faixa (`SAR_SCANNER_REDE`, IPv4 privada de /24 a /32) é a única configuração, feita uma vez na instalação; nenhum nome, endereço ou modelo de scanner é configurado. **Apelido:** na primeira escolha, quem digitaliza dá um apelido ao aparelho; ele fica ligado à identidade do aparelho (o `urn:uuid` do WSD ou do eSCL; sem ele, o número de série; sem os dois, o endereço), não ao IP nem ao nome na rede. Tabela `scanner` (migração 0011). **Tela:** o campo "Scanner" da tela de digitalizar lista os apelidados; o último usado na estação vem marcado por um cookie que o servidor grava ao fim da captura (`__Host-sar_scanner`: só o id do scanner, `Secure`, `HttpOnly`, `SameSite=Strict`, 400 dias); o aparelho novo aparece pelo modelo, nunca pelo endereço de rede. A tela "Scanners", no menu, lista apelido, modelo e a última resposta: recepção e administração renomeiam; recepção, administração e TI removem o que saiu da recepção (a lista não tem dado de paciente: RF-1004). O aparelho que mudou de IP é reencontrado pela identidade na captura seguinte, e o endereço é atualizado; outro aparelho no IP guardado não é usado. **Captura:** JPEG, tons de cinza, 300 dpi, A4; uma por scanner de cada vez; a resposta vem ao fim, e a tela acompanha a ingestão enquanto isso; qualquer falha cancela a ingestão, e a tentativa seguinte abre outra. **Cuidados com o que vem da rede:** só IP literal da faixa, por HTTP, sem proxy nem redirecionamento; o endereço anunciado é trocado pelo IP de onde veio a resposta; XML sem entidades nem DTD; respostas com teto de tamanho. **Risco aceito (02/12/2026):** o WSD e o eSCL dos aparelhos da recepção são HTTP sem cifra, e a página atravessa a rede local em claro entre o scanner e o servidor; o scanner fica no cabo, pelo switch da rede do SAR (§8.5) | O agente exigia instalar e reconfigurar em cada estação, sem TI permanente (R-43), e a tentação de digitalizar por arquivo violaria a SEG-28. Teste na Brother DCP-L2540DW da recepção (02/12/2026): WSD sim, eSCL não; vidro e alimentador pela rede; o aparelho não responde à sondagem com o tipo de scanner, daí a varredura da faixa. O nome na rede (`BRW…` no Wi-Fi, `BRN…` no cabo) muda com a interface; o `urn:uuid` do WSD, não. Sem agente, a exceção da CSP (DD-98) e a configuração por estação deixam de existir. O cookie, e não o armazenamento do navegador, porque o servidor já marca a opção ao montar a tela, sem script; o endereço fica fora da tela porque não diz nada a quem digitaliza e muda com o DHCP |
| DD-123 | **Cabeçalhos de permissões e de isolamento entre origens (ZAP e ASVS, etapa 4C).** Complementa a DD-09. Toda resposta leva `Permissions-Policy: camera=(self), microphone=(), geolocation=(), payment=(), usb=()`, `Cross-Origin-Opener-Policy: same-origin`, `Cross-Origin-Resource-Policy: same-origin`, `Cross-Origin-Embedder-Policy: require-corp` e `X-Frame-Options: DENY`; o Waitress sobe sem o cabeçalho `Server` (`ident` vazio). O `Strict-Transport-Security` e a retirada do `Server` do Caddy ficam na configuração do proxy, na homologação | Achados da varredura básica do ZAP em desenvolvimento (02/12/2026) e itens V14.3.3, V14.4.5 e V14.4.7 do ASVS nível 2. A câmera é a única função sensível do navegador que o SAR usa (AD-18); todos os recursos são do próprio servidor (DD-09), então o isolamento não quebra nada |
| DD-124 | **Respostas aos itens do ASVS nível 2 que não atendiam (07/12/2026).** Decididas pelo usuário. (1) **Senha:** o mínimo continua 8 caracteres (DD-83), e passam a ser obrigatórias uma letra maiúscula e um caractere especial (o que não é letra, número nem espaço); revisa a ausência de regra de composição da DD-83, que no resto continua (lista de senhas fracas, sequência, repetição, nome e login). Conferida por último, para a senha muito fraca ouvir o motivo mais útil; vale para senha nova, e as atuais continuam até a próxima troca. (2) **Sem segundo fator**, nem para a administração e o TI. (3) **Mudança de credencial só na trilha**, sem aviso ao usuário. (4) **Lista de componentes (SBOM)** em CycloneDX, gerada pelo `pip-audit` sobre as dependências de produção instaladas limpas, a cada execução do CI. (5) **Sem segredo extra no hash da senha (pepper).** (6) **Dado sensível não é apagado da memória** depois do uso, limitação do Python. (7) **Olho e medidor de força** nos campos de senha (macro `_senha.html`, `senha.js`): o olho fica dentro do campo, aberto com a senha oculta e fechado com ela à mostra; o medidor pinta a força em quatro níveis e marca cada exigência com a bola verde; a tela "Trocar senha" fica com o cartão no centro da área de conteúdo | (1) Pedido da clínica: maiúscula e especial são a regra que as usuárias já conhecem de outros sistemas; o ASVS (V2.1.9) e o NIST desaconselham composição, e esse desvio fica registrado como risco aceito. (2) O SAR só é alcançável na rede local da clínica (RF-1007, RNF-619), com bloqueio progressivo. (3) As usuárias não têm e-mail no sistema; a trilha guarda quem trocou e quando. (4) ASVS V14.2.5, sem dependência nova. (5) O segredo ficaria no mesmo servidor que o banco, o backup já sai cifrado, e perdê-lo obrigaria a redefinir todas as senhas pelo TI (ASVS V2.4.5). (6) Texto em Python é imutável e não se zera de forma confiável; a memória é liberada normalmente, sem estouro, e só quem já administra o servidor conseguiria copiá-la (ASVS V8.3.6). (7) ASVS V2.1.8 e V2.1.12; o servidor continua decidindo, e sem script a lista das exigências vale como ajuda |
| DD-125 | **Alerta de atividade incomum (DEC-80).** O MOD-01 conta em memória, numa janela deslizante de 5 minutos: requisições de cada usuário, sem as automáticas da tela (DD-57); respostas 403 e 404 de cada endereço, sem os arquivos estáticos; e falhas de entrada de cada endereço, somando todos os logins (o bloqueio da §5.2 é por conta). Limites em parâmetros do TI (padrão 600, 30 e 20). Passou do limite: evento `acesso.atividade_incomum` no log técnico, com o tipo e sem o endereço (DD-81), e um alerta na tabela `alerta_atividade` (migração 0012), uma vez por chave a cada janela, registrado na trilha pelo contexto de sistema. O TI vê os alertas abertos no painel Integridade e como pendência 22, e os encerra com o que apurou. Só alerta, nada bloqueia; a observação nunca derruba a requisição, e a contagem recomeça quando o processo web reinicia | ASVS V8.1.4 e V11.1.8. O SAR roda num processo web só, então a contagem em memória basta e não pesa no banco; só o alerta é gravado. O endereço de rede não entra no log técnico, cuja lista de campos é fechada, mas fica no alerta, que só o TI vê |
| DD-126 | **Responsável legal do paciente menor de idade (RNF-803).** Menor é quem ainda não completou 18 anos na data de hoje, pela idade calculada do nascimento (RF-105); sem nascimento, não há menor. O responsável legal é um dos contatos, **escolhido e gravado** (`contato.responsavel_legal`, migração 0013; o índice único deixa no máximo um por paciente): o primeiro contato cadastrado já sai escolhido, e o incluído depois só se o paciente ainda não tiver um. Trocar é sempre explícito ("Tornar responsável legal"). Com o paciente menor, remover o responsável exige escolher o novo entre os outros contatos, sem nenhum pré-marcado (nunca passa sozinho ao próximo da lista), e, sendo ele o único contato, a remoção é bloqueada; com o paciente adulto, nada disso vale e a remoção é livre. Se a correção do nascimento tornar menor um paciente sem responsável escolhido, a ficha pede a escolha. A ficha anuncia de forma explícita ("Paciente menor de idade (12 anos). Fulana é o responsável legal") e marca o contato; no novo cadastro e na edição, a idade aparece no rótulo do nascimento assim que ele é preenchido, e o novo cadastro adianta o aviso e a marca no primeiro contato com nome (`idade.js`). A ficha de cadastro impressa (DOC-01) traz o responsável como "Responsável legal". Trocas, remoções e escolhas ficam na trilha | A RNF-803 pede a estrutura desde a implantação, ativável quando houver menor: ela existe para todo paciente e só aparece quando ele é menor. Escolhido, e não calculado pela ordem, a pedido do usuário (08/12/2026): a troca do responsável legal de um menor é decisão de quem atende, não efeito colateral de remover um contato |
| DD-127 | **Barra superior única no lugar do menu lateral.** A navegação, a identificação e a saída ficam numa faixa só, presa no alto: a marca (SAR), os itens do dia a dia com ícone (Início, Pendências, Pacientes, Novo cadastro, Escalas, Conferência, Relatórios, Autorizações e, enquanto houver, Carga inicial) e, à direita, a data e a hora da clínica e o botão do usuário (iniciais, nome e perfil), que abre Trocar senha e Sair. Os itens de configuração (Convênios, Dados da clínica, Modelos de documento, Scanners), de acesso (Usuários, Pedidos do titular, Trilha de auditoria) e de sistema (Parâmetros, Jobs, Integridade) vão para o "Mais", nessa ordem de grupos; cada perfil vê só o que a matriz permite (AD-20), e quem não tem item agrupado não vê o "Mais". O item Pendências mostra o número de urgências (RNF-408) a quem vê pendências, relido a cada minuto do mesmo resumo do quadro da tela inicial, com a marca de requisição automática (DD-57). Três faixas de largura: a partir de 1800 px, rótulo ao lado do ícone, data por extenso (desde a DD-134, a partir de 1900 px) e nome do usuário; de 1024 a 1799 px, rótulo sob o ícone, data curta e só as iniciais; abaixo de 1024 px, a navegação vai para o menu de três traços. Os três menus são `<details>`: funcionam sem script; o `menu.js` só fecha com Esc e com o clique fora e mantém em dia a data e o número. O nome vem de `UsuarioService.nome_proprio`, que só devolve o nome de quem está na sessão (operação `acesso.sessao.entrar`), lido uma vez por página inteira e nunca nos fragmentos htmx. O título da tela desce para o alto do conteúdo, sobre o fundo de vidro (DD-110), e o subtítulo deixa de repetir o perfil. O menu recolhível e a preferência guardada na estação (`sar.menu.recolhido`) saem | Pedido do usuário (08 e 10/12/2026), escolhido entre quatro maquetes: o menu lateral ocupava 208 px para oito itens, e o perfil aparecia duas vezes, com Trocar senha num canto e Sair no outro. Na barra, o painel do turno ganha a largura toda, e a identidade fica num lugar só. Os ícones e o número de urgências vieram da variante de abas |
| DD-128 | **O TI começa na trilha de auditoria, com todos os itens na barra.** Complementa a DD-127. Para o TI, a rota da tela inicial desvia para a trilha de auditoria (que, como toda consulta à trilha, fica registrada, RNF-625), e a marca SAR leva para lá. A barra do TI tem todos os itens dele, sem o "Mais" e sem o Início, nesta ordem: Trilha de auditoria, Pendências (com o número de urgências), Integridade, Usuários, Jobs, Parâmetros e Scanners, cada um com ícone; abaixo de 1024 px vale o menu de três traços, como para todos. A lista fica em `BARRA_POR_PERFIL` e `INICIO_POR_PERFIL` (`sar/web/__init__.py`); item que a matriz der ao TI e a lista não previr vai para o "Mais", em "Outros", em vez de sumir. Os demais perfis seguem a DD-127. O log técnico (DD-81) não ganha tela: ele continua só na saída do contêiner, porque guardá-lo para a aplicação ler duplicaria o armazenamento, e a trilha já mostra quem fez o quê | Pedido do usuário (10/12/2026), com maquete sobre a tela real da trilha: a tela inicial do TI era só o cartão de boas-vindas com a contagem de pendências, que continua no item Pendências; o trabalho dele começa pela trilha. Os sete itens cabem na barra em toda largura a partir de 1024 px |
| DD-129 | **Tela de parâmetros: cada perfil vê só os que altera.** A administração vê os operacionais; o TI, os técnicos (DDS §4.6), todos com campo e "Salvar". Sai a coluna "Quem altera", e o subtítulo diz qual grupo se vê. Quem abre a tela sem alterar nenhum parâmetro (pelo endereço, já que o menu não a mostra) recebe um aviso, sem a lista. O filtro é da tela, pela matriz; a alteração continua conferida no serviço, que recusa o parâmetro do outro perfil. A unidade vai no singular para o valor 1 ("1 dia") | Pedido do usuário (10/12/2026), com maquete: a administração via 22 parâmetros, 17 deles técnicos e só para leitura. A matriz não tem operação de ver parâmetros, só a de alterar |
| DD-130 | **Alocação em lote, rolagem no arraste e rascunho na aba (escalas da enfermagem).** **Substituída pela DD-140** (o arraste, o seletor de cada cartão, o "Salvar alocações" e o rascunho saíram). Complementa a RF-405. Na lista "Sem alocação", cada linha tem uma caixa de marcar; a faixa acima traz "Selecionar todos", a contagem e "Mover para" (turno e botão), desativados sem nada marcado. Arrastar uma linha marcada leva todas as marcadas, com o indicador "N pacientes"; a não marcada vai sozinha. As caixas não têm nome e não vão ao servidor: o que se move continua sendo o seletor "Turno" de cada paciente, e nada grava até "Salvar alocações". Durante o arraste, com o cursor perto da borda de cima (abaixo da barra superior) ou da de baixo, a página rola sozinha, mais rápido quanto mais perto, a cada quadro de animação. O que não foi salvo fica num rascunho **só desta aba** (`sessionStorage`), por usuário e data de referência, só com o id interno de cada paciente e o turno escolhido, nunca nome, prontuário ou mãe; ao voltar à tela, ele é reaplicado, marcado como "Não salvo", com o aviso "N mudanças não salvas recuperadas" e o botão "Descartar"; sai ao salvar, ao descartar, ao clicar em Sair e ao fechar a aba. O aviso de sair da página sem salvar deixa de existir. Abaixo de 1024 px, a linha da lista empilha os dados ao lado da caixa | Pedido do usuário (10/12/2026), com maquete: a enfermagem distribui muitos pacientes de uma vez, e o arraste não alcançava os quadros fora da tela, porque o navegador não rola a página durante o arraste. Rascunho na aba, e não na estação (`localStorage`), por escolha do usuário: a estação é compartilhada, e nada fica nela depois do expediente; a RNF-616 (nada de tela com dado no cache da estação) continua valendo, porque o rascunho não tem dado pessoal |
| DD-131 | **Lista de pacientes: busca na linha do título e ordem pelas colunas.** O campo de busca e o botão "Buscar" sobem para a linha do título, à direita, com o rótulo só para o leitor de tela e o mesmo texto de exemplo dentro do campo; o subtítulo sai. Os títulos de Nome, Prontuário e Nascimento viram botões que ordenam a lista, sempre em ordem crescente, sem setas; a coluna da ordem atual tem `aria-sort` e fica em azul, e a tela abre em ordem de nome. A ordem é feita no banco (`OrdemPacientes` no contrato do MOD-02; o repositório recebe o critério), para valer na lista inteira, com o filtro e a rolagem, que levam a ordem num campo escondido. Desempate pelo id; no nascimento, pelo nome, e quem não tem nascimento fica no fim. O prontuário ordena como texto. A troca de ordem só troca a tabela (htmx) e, como a rolagem, não entra na trilha (DD-90); sem script, o título envia o formulário da busca | Pedido do usuário (10/12/2026), com maquete; as setas saíram a pedido dele. A lista vem em páginas de 30, então ordenar só no navegador mostraria a ordem errada além da primeira página |
| DD-132 | **Tela inicial: busca em cada sessão, título com o dia e etiqueta "Escanear documento".** Cada cartão de sessão tem, na linha do título, um campo "Nome ou prontuário" que esconde os cartões de paciente que não batem, nos dois quadros: nome contido, sem distinção de caixa e de acento, ou prontuário pelo começo, como na lista de pacientes. O filtro é só na tela (`turnos.js`), sobre os cartões já mostrados, e não vai ao servidor; o texto de cada sessão é reaplicado depois de cada troca do painel (a atualização de cada minuto, que espera enquanto se digita, DD-93, e o mover). Quadro com cartões e nenhum visível diz "Ninguém com esse nome ou prontuário aqui". Com turnos, o título da página é o dia, "Turnos de hoje (19/10, SEG)", sem subtítulo; sem turnos, continua "Início". As datas de outros dias levam o dia da semana abreviado: no título da sessão ("Primeiro turno de 16/10 (SEX)") e na lista das sessões sem confirmação ("16/10/2026 (SEX)"). O quadro de pendências perde a legenda da atualização automática. A pendência de documento do checklist passa a se chamar "Escanear documento" na etiqueta dos cartões e na tela de pendências | Pedido do usuário (14/12/2026), com maquete; a busca subiu para a linha do título do cartão a pedido dele. O nome "Escanear documento" diz o que fazer, em vez do que falta |
| DD-133 | **Painel de indicadores (RF-923, DEC-82).** No alto da lista de relatórios, com período próprio (padrão: o mês corrente até hoje). `RelatorioService.indicadores` devolve dois grupos: o de cadastro (`relatorio.indicadores.cadastro.ver`, da administração, do visualizador e da enfermagem, que vê só estas contagens e não os relatórios gerenciais, sem nome de paciente: em tratamento hoje, entradas, saídas e saídas por tipo, média de idade, sexo, convênio, pirâmide etária e cidade) e o de frequência (`relatorio.operacional.ver`: presença, sessões sem confirmação, ocupação por escala e ausências por mês, por turno e por compensação); cada um só para quem tem a operação, e o TI recebe `AcessoNegado`. Os números saem das mesmas consultas dos relatórios (`consultas.py`), sem nada guardado; a consulta entra na trilha como cada relatório, com o período, por grupo visto. Presença = realizadas sobre realizadas e ausências no período; as ausências vêm do pareamento de cada mês (as com par são compensadas, RF-918); o futuro não conta (frequência e ocupação vão até hoje). Convênio com no máximo quatro partes e cidade com seis (as maiores e "Outros"). **Gráficos** em SVG gerado pelo próprio servidor (`graficos.py` do MOD-05, funções puras), o mesmo na tela e no PDF, sem biblioteca nem script: rosca para sexo, convênio, saídas por tipo e compensação; barra segmentada para a ocupação; pirâmide (barras espelhadas, homens à esquerda) para a idade; barras horizontais para cidade e turno; colunas para as ausências por mês, com o mês em curso listrado. Cores em seis tokens `--color-serie-N`, na ordem fixa validada para daltonismo (skill de gráficos); o vermelho e o âmbar ficam para estado. No PDF, a cor vai em atributo do SVG (`para_pdf`), porque o WeasyPrint não aplica a folha de estilo da página ao SVG. Cada gráfico tem a legenda com número e percentual e a tabela, que abre num clique em qualquer ponto do cartão (sem a seta do navegador); as ausências abrem o detalhe num `<dialog>` modal. PDF pela `exportar_indicadores`, só da administração (`relatorio.exportar`), auditado | Pedido do usuário (14/12/2026), com duas rodadas de maquete: ocupação em barra segmentada, ausências em pop-up, cada indicador pelo perfil e PDF disponível; depois, o painel completo também para a enfermagem, só ele (os relatórios gerenciais, com nomes, continuam fora do perfil dela). SVG próprio em vez de biblioteca (matplotlib ou Chart.js): microssegundos por gráfico, nenhuma dependência nova, as cores e a fonte do sistema, e acessível |
| DD-134 | **Navegação: trilha, "Voltar", abas da ficha, busca rápida e volta à lista.** Toda tela filha declara a sua **trilha** (`{% set trilha = [(rótulo, endereço), …] %}`, fora dos blocos), do item da barra até o pai; o layout a mostra acima do título ("Pacientes › nome › Digitalizar documento"), cada nível como link e a tela atual no fim, sem link, e põe à esquerda o **"← Voltar"**, que leva ao pai e não ao histórico do navegador. O primeiro nível marca o item da barra como atual (em Digitalizar, Pacientes). Saem os links avulsos "Voltar à ficha", "Voltar às escalas", "Voltar à fila", "Voltar à amostra", "Voltar ao início", "Voltar às autorizações", "Voltar à lista", "Todos os relatórios" e "Todos os pedidos"; ficam os botões de cancelar ao lado do envio de um formulário. A **ficha** ganha abas (Dados, Tratamento, Frequência, Documentos, Para imprimir, Telefones e Contatos, só as partes que o perfil vê): âncoras presas sob a barra ao rolar, com a parte à vista marcada por `aria-current="location"` (`ficha.js`); sem script, são links comuns. **Busca rápida** na barra, para quem busca pacientes: só a lupa (a barra não comporta rótulo), que abre um campo "Buscar paciente"; também pela tecla "/" fora de um campo (`menu.js`). Por POST (`/pacientes/ir`, DD-81): o prontuário exato abre a ficha; qualquer outro termo, a lista já filtrada. Para caber a lupa, a data por extenso da barra passa a aparecer só a partir de 1900 px. **"Pular para o conteúdo"** é o primeiro link da página, visível só com o foco. **Aviso padronizado**: o que deu certo aparece em faixa verde com o sinal de feito (`_avisos.html`, `aviso-feito`), em toda tela. **Volta à lista de pacientes onde parou**: ao sair da lista, o texto da busca, a ordem, quantas linhas estavam carregadas e a rolagem ficam no `sessionStorage` desta aba (`pacientes.js`); ao abrir a lista de novo, ela volta assim (`/pacientes/tabela?ate=N` traz as linhas de uma vez, até 300). O Sair apaga, como o rascunho das escalas (DD-130). O **título da aba** do navegador é o nome da tela, nunca o do paciente ("Ficha do paciente — SAR"): o histórico do navegador fica no disco da estação; o nome continua no título da página e na trilha | Pedido do usuário (14/12/2026), com maquete aprovada; a volta à lista "volta, mas ao sair apaga". O "Voltar" vai ao pai porque a ficha é aberta de muitos lugares (pendências, início, escalas) e o histórico pode trazer de volta um formulário já enviado |
| DD-135 | **Calendário: mês e ano do título abrem listas.** No calendário de dias (data avulsa e período, DD-108), o título deixa de ser texto e vira dois botões, o mês e o ano, só com o texto (sem seta). O mês troca a grade de dias pela dos doze meses, em que as setas passam o ano; o ano troca pela lista de anos, rolável, que abre no ano à vista e vai do limite do campo (`min`, `max`) ou, sem limite, de 1900 até o ano seguinte ao de hoje; as setas ficam desativadas nela. Escolhido o mês ou o ano, o calendário volta aos dias, no mesmo dia do mês (ou no último, se o mês for mais curto); Esc também volta aos dias, sem fechar. Teclado nas listas: setas (quatro por linha), Home, End e Enter. O botão da lista aberta tem `aria-expanded="true"`; o título leva o nome inteiro em `aria-label` ("março de 1950"). Vale para todo campo de data; o quadro de mês (competência) não muda. O campo de nascimento leva os limites da regra do cadastro (`NASCIMENTO_MINIMO`, 1900, até hoje na clínica): a lista de anos para no ano de hoje, e a data fora deles é recusada já ao digitar, como no servidor | Pedido do usuário (14/12/2026), com maquete: chegar a uma data de nascimento antiga mês a mês pedia dezenas de cliques. As setas indicativas nos botões saíram a pedido dele |
| DD-136 | **Trilha de auditoria legível e para baixar (RF-1012, DEC-83).** A tela traduz, na camada web (`sar/web/trilha_textos.py`), o código da operação numa frase no passado ("Abriu a ficha do paciente"), agrupada por área; a entidade num nome ("Paciente", "Sessão do turno") com o número; e as alterações `{campo: [antes, depois]}` em frases: rótulos dos campos, "antes → depois" na mudança, só os nomes dos campos na criação (sem os valores), "N resultados" e "Nenhum filtro" ou os filtros por extenso na consulta. Código sem tradução aparece como está, e um teste obriga toda operação da matriz (§4) a ter frase. A hora vem no horário de Brasília. Colunas: Nº, Quando, Quem (com o perfil), O que fez, Sobre (para a administração, o paciente é link para a ficha; o TI não recebe o link) e Detalhes; o código técnico fica no `title`. Filtros: período; "O que foi feito", lista por área com "Qualquer ação de …" (o prefixo do código, como antes); "Quem", os usuários ativos, de `AuditService.usuarios_ativos` (mesma permissão da consulta, sem registro na trilha: são nomes da equipe); "Sobre", os tipos de registro; "Nº do registro". A página mostra quantos registros entram nos filtros (`PaginaTrilha.total`). **Download** pela operação nova `acesso.auditoria.exportar`: `AuditService.exportar` devolve todos os registros dos filtros, até 20.000 (acima disso, `RegraViolada` pede um período menor), registra o formato, os filtros e a quantidade, e recusa o JSON a quem não é TI; a web monta o arquivo: CSV com ponto e vírgula e BOM UTF-8 (o Excel em português), texto com uma linha por registro (as mesmas frases da tela) e JSON com os códigos e as alterações cruas. Para o TI, o que é de paciente sai oculto em qualquer formato, como na tela (RNF-625). Os botões dizem o uso: "Baixar CSV (Excel)", "Baixar TXT (texto)" e, para o TI, "Baixar JSON (técnico)" | Pedido do usuário (14/12/2026), com maquete: a administração não deve precisar de "tradutor" para saber quem fez o quê. O nome do paciente no "Sobre" fica para depois: pede uma porta nova do MOD-01 para o cadastro |
| DD-137 | **Nenhum código de documentação na tela.** Os textos que a pessoa lê (subtítulos, ajudas, avisos, mensagens de resultado, nomes dos tipos de documento e a frequência dos jobs) não citam requisito, decisão nem formulário ("(DEC-42)", "(RF-918)", "(DOC-02)"): o código fica em comentário, no modelo ou no código, onde explica a regra. Os nomes dos tipos de documento perdem o código do formulário pela migração 0014 ("Termo de cateter assinado"). Ficam as mensagens da linha de comando e da subida do servidor, lidas pelo TI no terminal | Pedido do usuário (14/12/2026): a tela é para quem atende, e o código só faz sentido para quem tem os documentos do projeto |
| DD-138 | **Marca do SAR.** O símbolo da clínica (a moldura e o rim, sem o nome) com "SAR" embaixo, numa letra reta: a moldura em grafite (#2f343c) e o rim em vinho (#7a2440, token `--color-marca`), cor só da marca, nunca de estado nem de série. Vetorizada uma vez a partir do PNG da clínica (potrace, fora do projeto), em `sar/web/static/img/`: `sar-marca.svg` (colorida), `sar-marca-escura.svg` (moldura branca e rim em vinho claro, #d88aa3, para a barra) e `sar-icone.svg` (só o rim, legível em 16 px, ícone da aba). Usos: o ícone da aba em toda página; a barra superior, com o símbolo ao lado de "SAR" (de 1024 a 1279 px, só o símbolo, e "SAR" fica para o leitor de tela: a barra não cabe); a tela de entrada, com o símbolo, "SAR" em vinho, um traço e "Sistema de Apoio à Recepção"; e o cabeçalho dos PDFs de relatório e de indicadores ("**SAR** - Sistema de Apoio à Recepção · clínica"), no lugar do logotipo da clínica, embutido pelo `pdf.marca_sar()` a partir da cópia em `modulo_05_emissao/leiautes/` (um teste a compara com a da web). Os documentos emitidos para o paciente (ficha, termos, crachá, declaração ao titular) continuam com o logotipo da clínica | Pedido do usuário (14/12/2026), com esboço de duas paletas (vinho; grafite com cobre); o azul e o verde-petróleo já são do SCE. O vinho foi o escolhido. O símbolo é da clínica, e o SAR o usa como sistema dela |
| DD-139 | **"Mais" da barra só com os três pontos.** O botão que abre os itens de configuração, acesso e sistema (DD-127) mostra só o ícone de três pontos; "Mais" fica como nome para o leitor de tela e na dica do mouse. Abre espaço na barra para a lupa da busca rápida (DD-134) | Pedido do usuário (14/12/2026), depois de ver o "Mais" sobre a lupa com a Carga inicial na barra. A barra que se ajusta ao conteúdo pelo script foi proposta e recusada. Com a Carga inicial na barra, em 1800 a 1920 px, os itens ainda passam do espaço: aceito por ser temporário (o item some com o aceite da carga) |
| DD-140 | **Tela de Escalas: turnos em cartões de altura fixa, janela do paciente e busca.** Reformula a tela da RF-404 e da RF-405 e substitui a DD-130. **Nomes:** a escala aparece como "Primeiro turno (seg, qua, sex)", com o horário ao lado; o código (1-seg…) não aparece em tela nenhuma (ajusta a DD-75). **Turnos:** seis cartões em duas colunas (segunda, quarta e sexta; terça, quinta e sábado), cada um com o título numa faixa marfim (`marfim`, `marfim-borda`) e o total de pacientes e a lista de nomes em duas colunas, letra de 17 px, linha de 44 px, nome e prontuário (o prontuário sai entre 1024 e 1279 px e abaixo de 640 px, pela largura). O cartão tem altura fixa e a lista rola por dentro, em ordem alfabética pelas linhas; a primeira página traz 40 nomes, e o fim da lista pede a próxima ao aparecer na rolagem (`/escalas/turno/<id>`, com o botão "Mostrar mais pacientes" para o teclado): a altura da tela não muda com o número de pacientes. **Busca geral** na linha do título, por POST (`/escalas/buscar`, DD-81): os achados, até 30, aparecem numa lista abaixo do campo, cada um com o seu turno; Esc ou um clique fora a fecham. **Janela do paciente** (`<dialog>` sobre a tela escurecida): o nome, no cartão, na faixa "sem escala" ou nos achados, abre a escala atual (com o horário e desde quando) e, para quem registra, "Mudar de escala" (nova escala e a partir de), "Troca de sessão" (perde a sessão de, vem em, no turno) e "Sessão extra" (data e turno, com as extras planejadas no mês e o limite de 4), cada formulário numa linha; embaixo, "Abrir a ficha" (para quem vê a ficha) e "Histórico de escalas, trocas e extras", que é a antiga página do paciente, com as vigências, os cancelamentos e o pedido de autorização. O conteúdo vem do servidor (`/escalas/pacientes/<id>/janela`) sem recarregar a página; o formulário volta à visão geral com o aviso, e o erro ou o pedido de autorização (DEC-42) reabrem a janela com a mensagem. Sem script, o nome é um link para a tela com a janela aberta. **Um caminho só para mudar a escala**, pela janela, gravando na hora: saem o seletor de cada cartão, o "Salvar alocações", o "Acrescentar a…", o arraste e o rascunho na aba. **Ciência** (RF-921): faixa no alto, só quando há presença à espera, com a escala do dia e a do paciente. **Sem escala** (RF-403): faixa no alto, só quando há alguém, com a busca da faixa na linha do título dela (POST, `/escalas/sem`), a lista com altura máxima e rolagem própria, a escolha de escala de cada linha ("Alocar") e o lote: as caixas marcadas, mesmo as que a busca escondeu, vão juntas pelo "Mover para" com "a partir de", numa transação | Pedido do usuário (15/12/2026), com maquete aprovada em quatro rodadas: a tela antiga tinha 7 telas de altura em 1900 px (20 em 700 px), nenhum turno na primeira tela e a ciência no fim. Critérios combinados: ver quem está em cada turno, mover entre turnos, validar a presença em turno alternado e registrar troca e extra. Cartões de altura fixa a pedido do usuário, para a tela não crescer com o número de pacientes; por isso a busca mostra os achados abaixo do campo, e não destacando na grade, onde os nomes ainda não carregados não estão. A lotação de cada turno não é limite: depende das máquinas, e a tela só conta a alocação atual |
| DD-141 | **Ficha do paciente: cabeçalho no cartão das abas, partes renomeadas e sem setas.** Complementa a DD-134. O nome, o prontuário, a situação e a idade, que ficavam soltos sobre o fundo, entram no mesmo cartão branco das abas, separados por uma linha (bloco `cabecalho_pagina` do layout, que a ficha substitui). O título tem altura fixa e fica numa linha só (nome longo termina em "…", com o nome inteiro na dica); o cartão fica preso sob a barra com o topo negativo da altura do título, e ao rolar o nome passa por baixo da barra e só a linha de abas fica à vista, só com CSS. As abas "Dados" e "Tratamento", que levavam ao mesmo cartão, viram "Dados e tratamento". "Documentos" passa a "Documentos digitalizados" e "Documentos para imprimir" a "Imprimir", na aba e no título da parte. Em Telefones e Contatos, os resumos dos `<details>` ("Editar", "Incluir telefone…", "Editar o contato", "Incluir contato") ficam sem a seta | Pedido do usuário (15/12/2026), com maquete aprovada: os dados do cabeçalho pareciam flutuar sobre o fundo, duas abas levavam ao mesmo lugar e as setas poluíam a parte de contatos |
| DD-142 | **Modelos de documento: grade com a prévia e variáveis pelo nome de uso.** Complementa o §9.2. Os modelos aparecem em grade de duas colunas a partir de 1024 px. Cada cartão tem o título no topo; no meio, a primeira página da versão em uso, preenchida com o paciente fictício, como folha de papel numa faixa de fundo (até 26rem de largura); e, no rodapé, as versões (sem quebra de linha), o envio de nova versão e as variáveis. A imagem sai da própria prévia (`ModeloService.miniatura`, primeira página em PNG de 900 px pelo `pypdfium2`, já dependência do MOD-04) e fica guardada em memória pelo conteúdo da prévia, que é o arquivo da versão, os dados da clínica, a data do dia e as imagens, até 32 miniaturas; assim, abrir a tela não chama o conversor de novo, e a mudança da clínica ou da data refaz a imagem. Com o conversor fora do ar, a rota devolve a imagem "Prévia indisponível" e o resto da tela funciona. As variáveis aparecem só pelo nome de uso ("Nome do paciente"), nunca o nome em código; os nomes entre chaves continuam no arquivo .docx que se baixa, e a validação do envio continua citando a variável errada pelo nome em código. O botão "Variáveis deste documento" não tem seta. A tela continua só da administração (`emissao.modelo.enviar`): o TI não ganha acesso | Pedido do usuário (15/12/2026), com maquete aprovada em duas rodadas: ver o documento sem abrir o PDF e esconder os nomes técnicos de quem usa a tela. Acesso do TI à tela proposto e recusado pelo usuário |

### 2.2 Alterações incorporadas ao DAS

Todas as linhas abaixo foram incorporadas na DAS_recepcao v1.1, de 06/10/2026.

| **Item do DAS** | **Alteração** | **Origem** |
|---|---|---|
| §4.1, §4.4 | Novo MOD-11 Atendimento ao titular; TitularService sai do MOD-01; pacote `sar/nucleo/` e `sar/composicao.py` | DD-02, DD-15, DD-20 |
| §4.1 | UsuarioService explícito no MOD-01 (UC-15) | §5 |
| §4.2 | Regra: módulo só importa o `contrato` de outro; dependências invertidas por portas | DD-02, DD-16 |
| §6.2 `documento` | Remove `reter_ate`; acrescenta metadados do Decreto 10.278 | DD-01, DD-11 |
| §6.2 `sessao_usuario` | Token só como hash; sem `expira_em` | DD-05, DD-19 |
| §6.2 `auditoria` | `antes`/`depois` substituídos por `alteracoes` em texto canônico; `origem`, `versao_formato`; novas tabelas `auditoria_cabeca` e `auditoria_corte` | DD-03, DD-10 |
| §6.2 `telefone` | Duas chaves estrangeiras com verificação | DD-06 |
| §6.2 `evento`, `periodo_tratamento` | Evento embutido no período; cobertura em tabela própria | DD-13, DD-14 |
| §6.2 `requisicao_titular` | Remove `prazo`; passa ao MOD-11 | DD-18, DD-20 |
| §6.2 `rascunho_cadastro` | Remove `expira_em` (derivado) | DD-01 aplicado |
| §6.2 `paciente` | Acrescenta `anulado_em`, `versao`; nova tabela `duplicidade_descartada` | §6 |
| — (ERS) | Incorporado antes da assinatura: RF-102, RF-103, RF-109, RF-1008, RF-1106, §3.2.13, RN-02, INV-01, INV-15 e RNF-601 (DEC-57 a DEC-63) | DD-21, DD-22, P-01 a P-06 |
| §4.1, §5.1, AD-12 | Sessão de turno derivada; sem job de abertura e sem job de lembrete. O worker continua necessário para os demais jobs | DD-23 |
| §6.2 `sessao_turno` | Sem `aberta_em`; linha criada na primeira marcação ou na confirmação; acrescenta `versao` | DD-23 |
| §6.2 `presenca` | Sem `incluida_pela_recepcao` (derivado da lista esperada); `situacao` presente/ausente | DD-24 |
| §6.2 `compensacao` | Substituída por `ligacao_manual`; sem `automatica` e sem `revertida_em` | DD-25 |
| §6.2 `mes_frequencia` | Substituída por `mes_alterado`, que registra cada alteração após o fechamento | DD-26 |
| §6.2 `alocacao` | Sem `vigencia_fim`; `escala_id` anulável; ligada ao período | DD-27 |
| §6.2 `troca_turno` | Substituída por `troca_pontual` e `extra_planejada`; nova `termo_extra` e `ciencia_enfermagem` | DD-28, RF-921 |
| R-38 | Reduzido: a falha de job deixa de afetar a sessão de turno; continua valendo para a verificação da cadeia e os demais jobs | DD-23 |
| §7 (implantação, operação) | Janela de disponibilidade 05:00–20:00; jobs e manutenção entre 20:00 e 05:00 | DD-32 |
| §6.2 `documento` | Acrescenta `nonce`, `local_digitalizacao`, `descartado_em`, `bloqueado_em`, `bloqueio_motivo`; id aleatório mantido | DD-11, DD-04, DD-38 |
| §6.2 `ingestao` | Acrescenta `vinculo`, `token_hash`, `hash_reconstruido`, `paginas`, `substitui_id`, `origem`, `campos_candidatos_cifrados`; estados da §8.4 | DD-05, DD-33, DD-36 |
| §4.5, AD-17 | Agente com servidor fixo na configuração, verificação de origem e acesso à rede local do navegador | DD-39 |
| §4.1, §4.2 | MOD-05 passa a depender também do MOD-04, para a foto do crachá | §9 |
| §4.1, §4.2 | MOD-07 deixa de depender de MOD-01 a MOD-04; recebe as fontes pela raiz de composição | DD-54 |
| §4.1 MOD-09, §7.4, §7.5 | Catálogo de jobs da §13.1; backup por agendamento do sistema operacional, registrado em `job_execucao`; trava exclusiva por job | DD-61, DD-62, DD-63 |
| §6.2 `job_execucao` | Acrescenta `itens`; `sucesso` vira `resultado` | DD-61 |
| SEG-14 (leitura), §6.3 | Usuários de banco por processo, com privilégio por tabela e coluna | DD-58 |
| §4.1 MOD-10 | Depende de MOD-02, MOD-06 e MOD-08; deixa de depender do MOD-03, porque a carga não aloca | §14 |
| §6.2 | Novas tabelas `carga_lote`, `carga_linha`, `carga_conferencia` | DD-66, DD-69 |
| §6 inteira | Substituída pela referência ao esquema implementado (§12.4 do DDS) | DD-70 a DD-72 |
| §4.1 coluna "Depende de", §4.2 | Substituídas pelo grafo da §3.12 do DDS e pelos contratos do `.importlinter` | DD-16, DD-73 |
| §4.1 MOD-01 | Pedidos de titular saem para o MOD-11 | DD-20 |
| AD-21, AD-24 | Documentos por modelo .docx preenchido (docxtpl) e convertido em PDF por serviço com LibreOffice em contêiner próprio, sem rede; WeasyPrint permanece para os relatórios | DD-42 |
| §6.2 | Nova tabela `modelo_documento` | DD-42 |
| §6.2 `emissao_documento` | Acrescenta `referencia` (troca ou competência); sem texto livre | DD-43 |
| §6.2 `estabelecimento`, `periodo_tratamento` | Tabela `estabelecimento` e coluna `estabelecimento_id` removidas; RF-303 retirado da ERS | DEC-73 |
| AD-17, R-34 | Agente validado no equipamento real (Brother DCP-1610NW, WIA, vidro e alimentador); conversão para PNG no agente; envio por página; R-34 mitigado | DD-77 a DD-80 |
| §6.3 | Exclusão física proibida antes do prazo; descarte após o prazo por destruição da chave | DD-04 |
| §7.4 | Horizonte de retenção do restic | DD-04 |
| AD-17, R-43, §4.5 | Captura pelo servidor, pela rede (WSD ou eSCL), sem agente na estação; R-43 encerrado; risco do HTTP na rede local aceito | DD-122 |

---

## 3. Convenções transversais

### 3.1 Estrutura interna de cada módulo

| **Arquivo** | **Conteúdo** | **Quem pode importar** |
|---|---|---|
| `contrato.py` | Serviços públicos, objetos de transferência (dataclasses imutáveis), erros, portas | Qualquer módulo autorizado pelo DAS §4.2 |
| `servicos.py` | Implementação dos serviços | Só o próprio módulo e a raiz de composição |
| `regras.py` | Funções puras de domínio | Só o próprio módulo |
| `executores.py` | Implementações de portas de outros módulos | Só a raiz de composição |

Rotas web (`sar/web/`) chamam apenas `contrato`. Modelos ORM ficam em
`sar/modulo_08_dados/modelos/<modulo>.py`.

### 3.2 Contexto da requisição

Todo serviço público recebe como primeiro argumento um `Contexto` imutável: `usuario_id`, `perfil`,
`sessao_id`, `origem` (endereço da estação) e `instante`. O worker usa o contexto `SISTEMA`, com
permissões próprias na matriz. Nenhum serviço lê estado global do Flask.

### 3.3 Unidade de trabalho e transação

- A unidade de trabalho (MOD-08) é aberta pelo serviço público e fechada por ele: uma operação de
  negócio, uma transação.
- O AuditService acumula os registros durante a operação e os grava no fechamento, na mesma transação
  (DD-03). Falha na auditoria desfaz a operação.
- Eventos de domínio são despachados antes do commit, dentro da mesma transação (DD-15).
- Leituras auditadas também abrem transação, para gravar o registro de leitura.

### 3.4 Portas e registros

Assinaturas completas em `sar/nucleo/portas.py`, `sar/nucleo/parametros.py` e `sar/nucleo/uow.py`.

| **Porta** | **Definida em** | **Implementada por** | **Uso** |
|---|---|---|---|
| `UnidadeDeTrabalho` | Núcleo | MOD-08 | Transação por operação, eventos, auditoria, ações depois do commit (§3.3) |
| `Relogio` | Núcleo | MOD-08 (real) e testes (controlado) | Instante UTC e data local (§3.7) |
| `Cifra` | Núcleo | MOD-08 | AES-256-GCM por finalidade (DD-07) |
| `LeitorParametros` | Núcleo | MOD-06 | Valor vigente de cada parâmetro declarado (DD-48, DD-73) |
| `ExecutorAutorizavel` | Núcleo, usada pelo MOD-01 | MOD-02, MOD-03, MOD-04 | Executa a operação aprovada (DEC-42) |
| `VerificadorImpedimento` | Núcleo, usada pelo MOD-02 | MOD-03, MOD-04 | Impedimentos e efeitos automáticos do encerramento de período (§7.8, DD-31) |
| `ParticipanteAnulacao` | Núcleo, usada pelo MOD-02 | MOD-03, MOD-04 | Impacto e descarte na anulação (§6.9); o descarte recebe a autorização, para a marca de mês alterado (RF-915) |
| `FonteAlocacao` | Núcleo, usada pelo MOD-02 | MOD-03 | Escala vigente, para a situação da ficha: ativo ou sem alocação (§6.3, DD-27) |
| `FonteMarcoRetencao` | Núcleo, usada pelo MOD-04 | MOD-02 | Marco da retenção (DD-01) |
| `ProvedorCep` | Núcleo, usada pelo MOD-02 | Adaptadores ViaCEP e alternativo | Strategy (AD-23) |
| `FontePendencia` | Núcleo, usada pelo MOD-07 | MOD-01 a MOD-04, MOD-09, MOD-11 | Pendências por perfil (DD-54) |

As portas ficam no núcleo, e não no módulo consumidor, para que o provedor não precise importar o
consumidor: o MOD-04 implementa `ParticipanteAnulacao` sem depender do MOD-02.

### 3.5 Erros

Hierarquia única no núcleo, documentada em cada contrato:

| **Erro** | **Significado** | **Resposta na tela** |
|---|---|---|
| `AcessoNegado` | Perfil ou recurso sem permissão | Mensagem genérica; registrado |
| `NaoEncontrado` | Identificador inexistente ou anulado | Mensagem genérica |
| `RegraViolada(codigo, detalhe)` | Invariante de bloqueio (INV-xx) | Mensagem de negócio específica |
| `ConfirmacaoNecessaria(codigo, dados)` | Alerta que exige decisão explícita (tríade) | Tela de confirmação |
| `ConflitoDeVersao(quem, quando)` | Concorrência otimista (DD-17) | Pede recarga |
| `RequerAutorizacao(tipo)` | Operação sujeita à DEC-42 | Oferece abrir solicitação |
| `IntegridadeViolada` | Hash do documento não confere na leitura (DD-38) | Mensagem de documento indisponível; aviso de integridade aberto |
| `IndisponivelExterno` | CEP ou outro serviço externo | Segue sem o recurso (RNF-507) |

### 3.6 Identificadores

Chave primária inteira sequencial nas tabelas internas. Identificador aleatório onde o id aparece em
URL de recurso sensível: documento (já no DAS) e solicitação de autorização. Identificador aleatório
nunca substitui a verificação de permissão (RNF-623).

### 3.7 Tempo

- Relógio injetável (`Relogio`) no núcleo; os testes controlam o tempo.
- Instantes em UTC, `DATETIME(6)`; datas de calendário em data local da clínica.
- Conversões só na borda: rotas e emissão de documentos.

### 3.8 Validação

Validação de formato na borda (formulário); validação de regra no serviço; invariantes estruturais
no banco. As três camadas são deliberadas: a tela ajuda, o serviço decide, o banco garante.

### 3.9 Cifragem

Ver DD-07. A chave mestra é lida de segredo montado no contêiner, nunca de variável de ambiente
registrada em log nem do banco.

### 3.10 Formato canônico da cadeia de auditoria

1. Campos, na ordem lógica: `id`, `instante`, `usuario_id`, `autorizador_id`, `operacao`,
   `entidade`, `entidade_id`, `alteracoes`, `motivo`, `origem`, `sessao_id`, `requisicao_id`,
   `versao_formato` (os dois antes da versão foram acrescentados pela DD-81, antes de qualquer registro em
   produção; o formato continua sendo a versão 1).
2. Serialização JSON com chaves ordenadas, separadores `,` e `:` sem espaço, UTF-8 sem escape de
   caracteres não ASCII.
3. Instante em ISO 8601 UTC com microssegundos e sufixo `Z`; truncado a microssegundos antes do hash
   e gravado em `DATETIME(6)`.
4. Datas como `AAAA-MM-DD`; decimais como texto; nulo como `null`; bytes proibidos.
5. `hash_registro = SHA-256(hash_anterior + "\n" + json)`, em hexadecimal. O primeiro elo usa 64
   zeros; o primeiro elo após um expurgo usa o hash registrado no ponto de corte (RNF-628).
6. `alteracoes` é gravado como **texto**, exatamente como serializado. Coluna JSON do MySQL
   normaliza o conteúdo e impediria recalcular o mesmo hash.
7. `versao_formato = 1`. Mudança de formato cria nova versão; a verificação conhece todas.

### 3.11 Eventos de domínio

Definidos em `sar/nucleo/eventos.py`. Só existe evento com consumidor, e evento carrega só
identificadores, datas e códigos, nunca dado pessoal (DD-74).

| **Evento** | **Publicado por** | **Consumido por** |
|---|---|---|
| `UsuarioInativado` | MOD-01 | MOD-01: encerra as sessões do usuário |
| `CadeiaDivergente` | MOD-01 | MOD-01: abre o aviso de integridade (DEC-43) |
| `DocumentoIncorporado` | MOD-04 | MOD-02: liga o comprovante ao evento (§6.5); MOD-03: liga o termo à troca ou à competência (RF-809) |
| `DocumentoRevinculado` | MOD-04 | MOD-02 e MOD-03: desfazem vínculos que não pertencem mais ao paciente |

### 3.12 Grafo de dependências

| **Módulo** | **Depende de** | **Mudança em relação ao DAS §4.1** |
|---|---|---|
| Núcleo | — | Novo (DD-02, DD-15, DD-73) |
| MOD-01 | MOD-08 | Parâmetros pelo núcleo |
| MOD-02 | MOD-01, MOD-06, MOD-08 | — |
| MOD-03 | MOD-01, MOD-02, MOD-08 | — (parâmetros de preparação e confirmação pelo núcleo, DD-73) |
| MOD-04 | MOD-01, MOD-06, MOD-08 | — |
| MOD-05 | MOD-01, MOD-02, MOD-03, MOD-04, MOD-06, MOD-08 | Acrescenta MOD-04 (foto) e MOD-08 |
| MOD-06 | MOD-01, MOD-08 | — |
| MOD-07 | MOD-01, MOD-08 | Fontes pela raiz de composição (DD-54) |
| MOD-08 | Núcleo e MySQL | — |
| MOD-09 | MOD-01, MOD-02, MOD-04, MOD-08 | — |
| MOD-10 | MOD-01, MOD-02, MOD-06, MOD-08 | Sem MOD-03 (a carga não aloca) |
| MOD-11 | MOD-01, MOD-02, MOD-04, MOD-05, MOD-08 | Novo (DD-20) |
| Web | `contrato` de qualquer módulo | Nunca MOD-08 |
| Raiz de composição | Todos | Nova (DD-02) |

Todo módulo depende do núcleo. As regras são verificadas pelo `import-linter` no pipeline, com 25
contratos no arquivo `.importlinter` (DD-16): o grafo acima; fora de cada módulo, só o seu `contrato`
pode ser importado; só o MOD-08 importa o driver do banco; só o cliente de CEP importa a biblioteca de
HTTP. Testado num esqueleto do pacote: com o grafo respeitado, os 25 contratos se mantêm; com quatro
violações inseridas de propósito, cinco contratos quebram.

---

## 4. Catálogo de operações e matriz de permissões

Cada operação é um identificador único usado pelo PermissionGuard (AD-20). Perfis: **R**ecepção,
**A**dministração, **V**isualizador, **T**I, **E**nfermagem; **S** = contexto de sistema (worker).
"Aut." indica operação executada só por autorização da administração (DEC-42): o perfil marcado
solicita; a administração aprova. Quando quem solicita é a própria administração, a aprovação é
automática (§5.3).

### 4.1 MOD-01 Acesso e auditoria

| **Operação** | **R** | **A** | **V** | **T** | **E** | **S** | **Auditada** |
|---|---|---|---|---|---|---|---|
| `acesso.sessao.entrar` / `sair` | ✓ | ✓ | ✓ | ✓ | ✓ | — | Sim, inclusive falhas |
| `acesso.senha.trocar_propria` | ✓ | ✓ | ✓ | ✓ | ✓ | — | Sim, sem valores |
| `acesso.usuario.consultar` | — | — | — | ✓ | — | — | Não |
| `acesso.usuario.criar` / `alterar_perfil` / `inativar` / `reativar` | — | — | — | ✓ | — | — | Sim |
| `acesso.usuario.redefinir_senha` | — | — | — | ✓ | — | — | Sim; senha provisória, troca obrigatória |
| `acesso.usuario.registrar_termo_ciencia` | — | — | — | ✓ | — | — | Sim (DEC-47) |
| `acesso.auditoria.consultar` | — | ✓ | — | ✓ pseudonimizado | — | — | Sim (RNF-625) |
| `acesso.auditoria.exportar` (RF-1012: CSV e texto; JSON só o TI; DD-136) | — | ✓ | — | ✓ pseudonimizado | — | — | Sim |
| `acesso.cadeia.verificar` | — | — | — | ✓ | — | ✓ | Sim |
| `acesso.trilha.expurgar` (job de 5 anos, §13.1) | — | — | — | — | — | ✓ | Não: o usuário `sar_expurgo` não escreve na trilha; fica o ponto de corte |
| `acesso.aviso_integridade.ver` | — | ✓ simples | — | ✓ diagnóstico | — | — | Sim |
| `acesso.aviso_integridade.encerrar` | — | ✓ | — | — | — | — | Sim (DEC-43) |
| `acesso.ancora.conferir` (código do rodapé, DD-86) | — | ✓ | — | ✓ | — | — | Sim |
| `acesso.atividade.registrar` (alerta de atividade incomum, DD-125) | — | — | — | — | — | ✓ | Sim |
| `acesso.atividade.ver` | — | — | — | ✓ | — | — | Sim |
| `acesso.atividade.encerrar` (com a explicação) | — | — | — | ✓ | — | — | Sim |
| `acesso.autorizacao.solicitar` | ✓ | ✓ | — | — | ✓ | — | Sim |
| `acesso.autorizacao.decidir` | — | ✓ | — | — | — | — | Sim, com as duas identidades |
| `acesso.autorizacao.cancelar_propria` | ✓ | ✓ | — | — | ✓ | — | Sim |

### 4.2 MOD-02 Cadastro

| **Operação** | **R** | **A** | **V** | **T** | **E** | **S** | **Auditada** |
|---|---|---|---|---|---|---|---|
| `cadastro.paciente.buscar` | ✓ | ✓ | ✓ | — | ✓ | — | Sim, só a quantidade (DD-10); na lista, ao abrir e na busca confirmada (DD-90) |
| `cadastro.paciente.ver_identificacao` | ✓ | ✓ | ✓ | — | ✓ | — | Sim |
| `cadastro.paciente.ver_ficha` | ✓ | ✓ | ✓ | — | — | — | Sim (DEC-55) |
| `cadastro.paciente.criar` | ✓ | ✓ | — | — | — | — | Sim |
| `cadastro.paciente.atualizar` | ✓ | ✓ | — | — | — | — | Sim |
| `cadastro.paciente.descartar_duplicidade` | ✓ | ✓ | — | — | — | — | Sim (INV-08) |
| `cadastro.paciente.anular` | Aut. | Aut. | — | — | — | — | Sim (RF-1008) |
| `cadastro.paciente.aprovar_eliminacao` | — | ✓ | — | — | — | — | Sim (DD-120) |
| `cadastro.paciente.eliminar_fim_guarda` | — | — | — | — | — | ✓ | Sim (DD-120) |
| `cadastro.contato.gerir` / `cadastro.telefone.gerir` | ✓ | ✓ | — | — | — | — | Sim |
| `cadastro.periodo.abrir` (retorno) | ✓ | ✓ | — | — | — | — | Sim (RF-605) |
| `cadastro.cobertura.registrar` | ✓ | ✓ | — | — | — | — | Sim |
| `cadastro.evento.registrar` | ✓ | ✓ | — | — | — | — | Sim |
| `cadastro.evento.corrigir` / `remover` | Aut. | Aut. | — | — | — | — | Sim (RF-606) |
| `cadastro.rascunho.salvar` / `retomar` / `descartar` | ✓ próprio | ✓ próprio | — | — | — | — | Sim, sem conteúdo |
| `cadastro.rascunho.descartar_expirados` | — | — | — | — | — | ✓ | Sim |
| `cadastro.cep.consultar` | ✓ | ✓ | — | — | — | — | Não (só o CEP sai) |

Regras de recurso, além do perfil: o perfil TI nunca recebe dado de paciente (RF-1004); rascunho só
pelo próprio autor; paciente anulado não aparece em nenhuma operação de consulta.

### 4.3 MOD-03 Operação

Alocação, trocas e extras são da enfermagem (RF-406, DEC-48); lançamento e confirmação de frequência
são da recepção. A administração tem "tudo da recepção" (§1.5 da ERS), não as operações da
enfermagem.

| **Operação** | **R** | **A** | **V** | **T** | **E** | **S** | **Auditada** |
|---|---|---|---|---|---|---|---|
| `operacao.escala.consultar` (ocupação, RF-404) | ✓ | ✓ | ✓ | — | ✓ | — | Não |
| `operacao.alocacao.registrar` / `registrar_em_lote` (RF-402, RF-405) | — | — | — | — | ✓ | — | Sim |
| `operacao.alocacao.registrar_retroativa` (alcança sessão confirmada) | — | — | — | — | Aut. | — | Sim (§7.13 do modelo) |
| `operacao.troca.registrar` / `cancelar` | — | — | — | — | ✓ | — | Sim |
| `operacao.troca.cancelar_realizada` (alcança sessão confirmada) | — | — | — | — | Aut. | — | Sim |
| `operacao.extra.registrar` / `cancelar` | — | — | — | — | ✓ | — | Sim |
| `operacao.sessao.ver` | ✓ | ✓ | ✓ | — | ✓ | — | Não |
| `operacao.sessao.preparar` — próximo turno com pendências (RF-922) | ✓ | ✓ | — | — | ✓ | — | Não; as pendências seguem o perfil |
| `operacao.frequencia.marcar_ausencia` / `acrescentar_paciente` | ✓ | ✓ | — | — | — | — | Sim |
| `operacao.sessao.confirmar` | ✓ | ✓ | — | — | — | — | Sim |
| `operacao.sessao.registrar_nao_realizada` (P-12) | — | ✓ | — | — | — | — | Sim, com motivo |
| `operacao.sessao.reabrir` | Aut. | Aut. | — | — | — | — | Sim (RF-1008) |
| `operacao.presenca.alterar_confirmada` | Aut. | Aut. | — | — | — | — | Sim (RF-1008) |
| `operacao.pareamento.refazer` — mês aberto | ✓ | ✓ | — | — | — | — | Sim |
| `operacao.pareamento.refazer` — mês fechado | Aut. | Aut. | — | — | — | — | Sim, com marca (RF-915) |
| `operacao.presenca.dar_ciencia` (RF-921) | — | — | — | — | ✓ | — | Sim |
| `operacao.balanco.consultar` (RF-916) | ✓ | ✓ | ✓ | — | ✓ | — | Sim |

### 4.4 MOD-04 Documentos

Enfermagem não acessa documentos (DEC-55); TI nunca vê conteúdo nem metadado de documento de paciente
(RF-1004, RNF-625).

| **Operação** | **R** | **A** | **V** | **T** | **E** | **S** | **Auditada** |
|---|---|---|---|---|---|---|---|
| `documento.ingestao.abrir` / `conferir` / `incorporar` / `rejeitar` (scanner e webcam) | ✓ | ✓ | — | — | — | — | Sim |
| `documento.nova_versao` (RF-708) | ✓ | ✓ | — | — | — | — | Sim, com motivo |
| `documento.listar` (metadados, RNF-626) | ✓ | ✓ | ✓ | — | — | — | Sim |
| `documento.ver` (na aplicação, SEG-19) | ✓ | ✓ | ✓ | — | — | — | Sim (RNF-606) |
| `documento.baixar` (P-17, resolvido) | — | ✓ | — | — | — | — | Sim |
| `documento.revincular` (RF-713) | ✓ | ✓ | — | — | — | — | Sim, com motivo |
| `documento.descartar_fim_retencao` (DD-04) | — | Aut. | — | — | — | — | Sim |
| `documento.desbloquear` (após rescan, P-19) | — | Aut. | — | — | — | — | Sim |
| `documento.scanner.procurar` (busca na rede, DD-122) | ✓ | ✓ | — | — | — | — | Não (nada de paciente) |
| `documento.scanner.apelidar` (primeira escolha ou troca do apelido, DD-122) | ✓ | ✓ | — | — | — | — | Sim |
| `documento.scanner.remover` (aparelho que saiu da recepção, DD-122) | ✓ | ✓ | — | ✓ | — | — | Sim |
| `documento.integridade.verificar` / `rescan` | — | — | — | ✓ | — | ✓ | Sim, só identificadores |
| `documento.ingestao.processar` / `expirar` / `varrer_orfaos` | — | — | — | — | — | ✓ | Sim |

### 4.5 MOD-05 Emissão e relatórios

Relatórios por perfil conforme P-20 (resolvido). Exportação é da administração (§1.5 da ERS).

| **Operação** | **R** | **A** | **V** | **T** | **E** | **S** | **Auditada** |
|---|---|---|---|---|---|---|---|
| `emissao.documento.emitir` (DOC-01 a DOC-07) | ✓ | ✓ | — | — | — | — | Sim |
| `emissao.cracha.emitir` | ✓ | ✓ | — | — | — | — | Sim |
| `emissao.modelo.enviar` / `ativar` / `reverter` (P-22) | — | ✓ | — | — | — | — | Sim, com hash do modelo |
| `relatorio.operacional.ver` (RF-906, 908, 916; prévia) | ✓ | ✓ | ✓ | — | ✓ | — | Sim |
| `relatorio.gerencial.ver` (RF-902 a 905, 910, 911) | — | ✓ | ✓ | — | — | — | Sim |
| `relatorio.indicadores.cadastro.ver` (RF-923: o grupo de cadastro do painel, só contagens; DD-133) | — | ✓ | ✓ | — | ✓ | — | Sim |
| `relatorio.aniversariantes.ver` (RF-909) | ✓ | ✓ | — | — | — | — | Não |
| `relatorio.exportar` (PDF e XLSX) | — | ✓ | — | — | — | — | Sim, com filtros (RNF-607) |

### 4.6 MOD-06 Configuração

| **Operação** | **R** | **A** | **V** | **T** | **E** | **S** | **Auditada** |
|---|---|---|---|---|---|---|---|
| `config.parametro.alterar` — operacionais (§10.1) | — | ✓ | — | — | — | — | Sim, antes e depois |
| `config.parametro.alterar` — técnicos (§10.1) | — | — | — | ✓ | — | — | Sim, antes e depois |
| `config.institucional.alterar` / `logotipo.enviar` (RF-1201, RF-1202) | — | ✓ | — | — | — | — | Sim |
| `config.convenio.gerir` (RF-1204) | — | ✓ | — | — | — | — | Sim |
| `config.consultar` (listas de referência) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | Não |
| `config.municipio.incluir` (RF-1205) | — | — | — | ✓ | — | — | Sim |
| Faixas etárias, tipos de documento, escalas | — | — | — | — | — | — | Só por migração, em nova versão |

### 4.7 MOD-07 Pendências

| **Operação** | **R** | **A** | **V** | **T** | **E** | **S** | **Auditada** |
|---|---|---|---|---|---|---|---|
| `pendencia.ver` — cada perfil vê só as linhas dele (§11.1) | ✓ | ✓ | ✓ | ✓ | ✓ | — | Não; o detalhe de cada item segue a auditoria do módulo dono |

### 4.8 MOD-08 Dados e MOD-09 Agendamento

| **Operação** | **R** | **A** | **V** | **T** | **E** | **S** | **Auditada** |
|---|---|---|---|---|---|---|---|
| `agendamento.execucoes.ver` | — | — | — | ✓ | — | — | Não |
| `agendamento.job.executar_agora` — só jobs marcados como seguros na §13.1 | — | — | — | — | — | ✓ | Sim |
| `agendamento.backup.registrar` (linha de comando do servidor) | — | — | — | — | — | ✓ | Sim |

Executar agora é feito pelo TI no próprio servidor, pela linha de comando (`sar job executar`), com o contexto de sistema (DD-112); pela tela, o TI só consulta as execuções.

O MOD-08 não tem operação de usuário: é infraestrutura usada pelos demais módulos.

### 4.9 MOD-10 Carga inicial

| **Operação** | **R** | **A** | **V** | **T** | **E** | **S** | **Auditada** |
|---|---|---|---|---|---|---|---|
| `carga.simular` / `carga.efetivar` (linha de comando, só contagens) | — | — | — | ✓ | — | — | Sim |
| `carga.excecoes.ver` (RF-1106) | ✓ | ✓ | — | — | — | — | Sim |
| `carga.conferencia.registrar` (conferência amostral) | ✓ | ✓ | — | — | — | — | Sim |
| `carga.aceitar` | — | ✓ | — | — | — | — | Sim |

### 4.10 MOD-11 Atendimento ao titular

| **Operação** | **R** | **A** | **V** | **T** | **E** | **S** | **Auditada** |
|---|---|---|---|---|---|---|---|
| `titular.requisicao.registrar` | ✓ | ✓ | — | — | — | — | Sim |
| `titular.requisicao.consultar` | ✓ | ✓ | ✓ | — | — | — | Sim |
| `titular.requisicao.atender` / `negar` | — | ✓ | — | — | — | — | Sim |
| `titular.copia.gerar` | — | ✓ | — | — | — | — | Sim, com registro da entrega |

---

## 5. MOD-01 — Acesso e auditoria

### 5.1 Agregados

| **Agregado** | **Raiz e partes** | **Invariantes e regras** |
|---|---|---|
| Usuário | Usuário | Login único. Nunca excluído (RF-1005). Inativo não autentica. Sem termo de ciência, não acessa (DEC-47). Senha provisória obriga troca no primeiro acesso |
| Sessão de usuário | Sessão | Token só como hash (DD-05). Uma sessão ativa por usuário (P-02): novo login encerra a anterior, e a estação que perdeu a sessão exibe o aviso de que houve entrada em outro lugar. Encerrada também por saída, inatividade, limite absoluto ou inativação do usuário |
| Trilha de auditoria | Registro, cabeça da cadeia, âncora, ponto de corte | Só inserção pela aplicação. Um elo por registro, em ordem (DD-03) |
| Aviso de integridade | Aviso | Encerrado só pela administração, com explicação (DEC-43) |
| Solicitação de autorização | Solicitação | Máquina de estados abaixo. Autor e autorizador em campos distintos (QAS-10) |

### 5.2 Autenticação e bloqueio progressivo

1. Login inexistente executa a verificação contra um hash fictício, para que o tempo de resposta não
   revele quais logins existem.
2. A mensagem de falha é sempre a mesma; o motivo real vai só para a auditoria.
3. Após N falhas consecutivas, bloqueio por um prazo que dobra a cada nova falha, até um teto.
   Parâmetros no MOD-06, com padrão de 5 tentativas, 5 minutos e teto de 60 minutos.
4. Senha: de 8 a 64 caracteres, com ao menos uma letra maiúscula e um caractere especial (DD-124); recusadas
   também as muito fracas (DD-83, que revisa o mínimo de 10 previsto aqui).
5. Login bem-sucedido zera o contador, cria sessão com identificador novo e registra a auditoria.

### 5.3 Máquina de estados da solicitação de autorização

| **Estado** | **Transição** | **Próximo** |
|---|---|---|
| Pendente | Administração aprova e a versão do alvo não mudou → executa | Executada |
| Pendente | Administração aprova, mas o alvo mudou desde o pedido | Invalidada |
| Pendente | Administração recusa, com motivo | Recusada |
| Pendente | Solicitante cancela | Cancelada |

Executada, Invalidada, Recusada e Cancelada são finais. A aprovação executa pela porta
`ExecutorAutorizavel` (DD-02), na mesma transação da mudança de estado e da auditoria. O executor recebe
como autor o solicitante (usuário e perfil atuais, sem sessão, porque ele não está logado na hora) com a
origem, o instante e a requisição da aprovação, quando a ação acontece; o autorizador vai em campo próprio
(QAS-10), junto com o id e o motivo da solicitação, que o executor grava na marca de mês alterado quando a
operação alcança mês fechado (RF-915, DD-26). A linha da solicitação é travada na decisão, para duas decisões simultâneas se serializarem.

**Confirmação automática (P-01).** Quando o solicitante tem perfil de administração, a solicitação
nasce e é aprovada na mesma operação: não entra na fila nem gera pendência. O motivo continua
obrigatório, a verificação de versão do alvo é dispensada, porque não há intervalo entre pedido e
execução, e a auditoria registra o mesmo usuário como autor e autorizador. A solicitação é gravada no
estado Executada, para que toda operação sujeita à DEC-42 tenha registro na mesma tabela,
independentemente de quem a pediu.

### 5.4 Contratos públicos

| **Serviço.método** | **Entrada** | **Saída** | **Erros** |
|---|---|---|---|
| `AuthService.entrar` | login, senha, origem | token da sessão e Contexto | `CredencialInvalida` (genérico), `TermoPendente`, `TrocaDeSenhaExigida` |
| `AuthService.autenticar_terminal` | login, senha, origem | Contexto, sem sessão (DD-113) | `CredencialInvalida` (genérico), `TermoPendente`, `TrocaDeSenhaExigida` |
| `AuthService.sair` | Contexto | — | — |
| `SessionManager.validar` | token, automática: bool | Contexto | `SessaoEncerrada` |
| `PermissionGuard.pode` | Contexto, operação, recurso opcional | bool | — |
| `PermissionGuard.exigir` | Contexto, operação, recurso opcional | — | `AcessoNegado` |
| `AuditService.registrar` | unidade de trabalho, Contexto, operação, entidade, id, alterações, motivo, autorizador opcional | — | Propaga falha: a operação é desfeita |
| `AuditService.verificar_cadeia` | Contexto (T ou S) | resultado com primeiro divergente, se houver | — |
| `AuditService.codigo_vigente` | unidade de trabalho | código de integridade da âncora mais recente, para o rodapé (DD-86) | — |
| `IntegridadeService.conferir_codigo` | Contexto (A ou T), número do registro, código | confere, não confere ou sem registro | `AcessoNegado` |
| `AutorizacaoService.solicitar` | Contexto, tipo, entidade_id, parâmetros, motivo | id da solicitação | `AcessoNegado`, `RegraViolada` |
| `AutorizacaoService.aprovar` / `recusar` | Contexto (A), id, motivo | estado final | `AcessoNegado`, `RegraViolada` |
| `AutorizacaoService.registrar_executor` | executor | — | Uso só na raiz de composição |
| `UsuarioService.criar` / `alterar_perfil` / `inativar` / `reativar` / `redefinir_senha` / `registrar_termo` | Contexto (T), dados | — | `AcessoNegado`, `RegraViolada`, `ConflitoDeVersao` |

### 5.5 Eventos de domínio publicados

`UsuarioInativado` (encerra as sessões dele), `CadeiaDivergente` (cria o aviso de integridade).

### 5.6 Permissões no banco

| **Usuário do banco** | **Tabelas de auditoria** |
|---|---|
| Aplicação | `INSERT` e `SELECT` em `auditoria`; `SELECT` e `UPDATE` em `auditoria_cabeca`; `INSERT` e `SELECT` em `auditoria_ancora` |
| Expurgo | `DELETE` em `auditoria`; `INSERT` em `auditoria_corte`; `SELECT` nas três |
| Migração | Estrutura, usado só na implantação |

---

## 6. MOD-02 — Cadastro

### 6.1 Agregados

| **Agregado** | **Raiz e partes** | **Por que juntos** |
|---|---|---|
| Paciente | Paciente; contatos e seus telefones; telefones do paciente; períodos de tratamento, cada um com coberturas e evento | INV-02, INV-09 e INV-12 envolvem as partes; com o volume da clínica, carregar o agregado inteiro é trivial |
| Rascunho de cadastro | Rascunho | Ciclo de vida próprio; o paciente ainda não existe |
| Duplicidade descartada | Par de pacientes, quem decidiu e quando | Decisão que encerra a pendência de tríade |

### 6.2 Regras

| **Regra** | **Tipo** | **Onde** |
|---|---|---|
| Mínimo para criar o paciente: nome, data de início do tratamento e número de prontuário (P-03). Sem os três, o preenchimento só pode ser salvo como rascunho | Bloqueio | Serviço e tela |
| Com o mínimo, o paciente é criado com período aberto; todo outro campo faltante gera pendência nomeada (RF-102, UC-01 A1) | Sinalização | Regra pura |
| Sem nome, data de nascimento ou nome da mãe, a verificação da tríade não roda; ela roda quando os três estiverem preenchidos, inclusive numa atualização | Alerta adiado | Serviço |
| Prontuário único, quando informado (INV-07) | Bloqueio | Banco |
| CPF ou CNS com dígito verificador inválido não salva (DD-22). Campo ausente é permitido e vira pendência | Bloqueio | Regra pura, chamada pelo serviço; conferência imediata na tela |
| CPF e CNS únicos, quando informados (P-04). A recusa informa o paciente que já usa o número, como no prontuário | Bloqueio | Banco |
| Tríade coincidente, comparada sem acento, sem caixa e sem espaços repetidos (INV-08) | Alerta com confirmação | Serviço |
| Residência só em município de Goiás; naturalidade nacional | Bloqueio | Serviço, pelo contrato do MOD-06 |
| Um período aberto por vez (INV-02) | Bloqueio | Banco (§6.4) |
| Evento: período aberto, data não anterior ao início, não futura, paciente não falecido | Bloqueio | Serviço |
| Nenhum fato datado após o óbito (INV-01, alcance da DD-21) | Bloqueio | Serviço, e MOD-03 pelo contrato `data_obito` |
| Encerrar período com fatos posteriores à data do evento em outros módulos | Bloqueio, com a lista de impedimentos | Porta `VerificadorImpedimento` |
| Uma cobertura por período, só no período aberto (INV-09, DD-101) | Bloqueio | Banco (unicidade do período) e serviço, com trava do agregado |
| Anulação aprovada trata automaticamente tudo o que está vinculado ao cadastro (P-06, §6.9) | Cascata | Porta `ParticipanteAnulacao` |

Derivados, nunca gravados: idade, situação do paciente, pendências de cadastro,
pendência de evento sem comprovante e prazo de descarte do rascunho.

### 6.3 Situação do paciente (derivada)

| **Situação** | **Condição** |
|---|---|
| Em cadastro | Nenhum período. Não ocorre na criação pela tela, que exige a data de início (P-03); pode ocorrer na carga inicial |
| Sem alocação | Período aberto e nenhuma alocação vigente (consulta ao MOD-03) |
| Ativo | Período aberto e alocação vigente |
| Inativo | Último período encerrado por alta, transferência, transplante ou desistência |
| Falecido | Período encerrado por óbito |

### 6.4 Pontos do esquema físico decididos aqui

```sql
-- INV-02: no máximo um período aberto por paciente
aberto TINYINT GENERATED ALWAYS AS (IF(evento_tipo IS NULL, 1, NULL)) STORED,
UNIQUE KEY uq_periodo_aberto (paciente_id, aberto)

-- INV-12: exatamente um dono por telefone (DD-06, sem cláusulas ON DELETE/ON UPDATE)
CHECK ((paciente_id IS NULL) <> (contato_id IS NULL))
```

Índices únicos em `prontuario`, `cpf` e `cns`; todos admitem vários nulos. Busca por nome sem distinção
de acento e de caixa pela collation `utf8mb4_0900_ai_ci`. CPF, CNS e CEP
gravados só com dígitos.

### 6.5 Comprovante do evento

1. A recepcionista inicia a digitalização a partir do evento pendente. A ingestão é aberta com um
   vínculo opaco que o MOD-04 guarda sem interpretar.
2. Ao incorporar o documento, o MOD-04 publica `DocumentoIncorporado` com o paciente, o tipo e o
   vínculo.
3. O manipulador do MOD-02 confere se o tipo é o exigido para aquele evento (tabela fixa da DEC-53,
   no núcleo, junto aos tipos fixos da DEC-41) e grava o documento no evento. A pendência se encerra
   por derivação.

### 6.6 Rascunho

O rascunho é o único destino de um preenchimento sem o mínimo da P-03: a tela não oferece "salvar
paciente" enquanto faltar nome, data de início ou prontuário. Com o mínimo, a tela oferece as duas
ações, salvar paciente e salvar rascunho, e a escolha é do usuário. No rascunho não há verificação de
prontuário, CPF ou CNS repetidos, de dígito do CPF e do CNS nem de tríade; todas rodam quando o rascunho vira
paciente.

Um por usuário. Salvo automaticamente pelo htmx ao alterar campos, cifrado com a finalidade
`rascunhos` e o id do rascunho como dado associado (DD-07). Ao salvar o cadastro, o rascunho é
eliminado na mesma transação. O job diário avisa e depois elimina os que passaram do prazo (RF-920).

### 6.7 Contratos públicos

**Para a interface**

| **Serviço.método** | **Entrada** | **Saída** | **Erros** |
|---|---|---|---|
| `PacienteService.criar` | Contexto, dados, confirmar_duplicidade: bool | id | `RegraViolada` (mínimo da P-03, INV-07, CPF ou CNS inválido ou repetido), `ConfirmacaoNecessaria(triade, candidatos)` |
| `PacienteService.atualizar` | Contexto, id, versão, dados | nova versão | `ConflitoDeVersao`, `RegraViolada` (INV-07, CPF ou CNS inválido ou repetido) |
| `PacienteService.buscar` | Contexto, termo | lista de identificações | `AcessoNegado` |
| `PacienteService.ver_ficha` | Contexto, id | ficha completa | `AcessoNegado`, `NaoEncontrado` |
| `PacienteService.abrir_periodo` | Contexto, id, início, cobertura | id do período | `RegraViolada` (INV-01, INV-02) |
| `PacienteService.registrar_cobertura` | Contexto, período, dados | — | `RegraViolada` (INV-09, `cobertura.periodo_encerrado`) |
| `EventoService.registrar` | Contexto, paciente, tipo, data, local | — | `RegraViolada` com impedimentos |
| `RascunhoService.salvar` / `retomar` / `descartar` | Contexto, conteúdo | — / conteúdo / — | `AcessoNegado` |

**Para a carga inicial (MOD-10, DD-67)**

| **Serviço.método** | **Entrada** | **Saída** | **Erros** |
|---|---|---|---|
| `CadastroDaCarga.criar_na_carga` | unidade de trabalho da carga, Contexto (T), operação da carga, dados, início, cobertura, telefones, contatos | id e avisos (códigos dos valores que não entraram, DD-22) | `AcessoNegado`; `RegraViolada` só quando o paciente não entra (mínimo da P-03, prontuário, CPF ou CNS já usado), sem o id de quem usa |

**Para outros módulos (somente leitura)**

| **Método** | **Saída** | **Usado por** |
|---|---|---|
| `identificacao(paciente_id)` | nome, prontuário, nascimento, nome da mãe | MOD-03, MOD-05, conferência da ingestão (via rota) |
| `periodo_aberto_em(paciente_id, data)` | referência do período ou nulo | MOD-03 (INV-03, INV-04) |
| `data_obito(paciente_id)` | data ou nulo | MOD-03 (INV-01, DD-21) |
| `pacientes_com_periodo_aberto_em(data)` | ids | MOD-03 (abertura de sessões) |
| `pendencias_cadastro()` | lista | MOD-07 |

**Executores registrados no MOD-01:** `cadastro.evento.corrigir`, `cadastro.evento.remover`,
`cadastro.paciente.anular`. Implementa `FonteMarcoRetencao` para o MOD-04.

### 6.8 Eventos de domínio

Consome `DocumentoIncorporado` e `DocumentoRevinculado` (§3.11). Os efeitos do encerramento de período e da
anulação em outros módulos passam pelas portas `VerificadorImpedimento` e `ParticipanteAnulacao` (DD-74).

### 6.9 Anulação de cadastro criado por engano (RF-1008)

A recepção ou a administração solicita a anulação, com motivo. Na aprovação — automática se o
solicitante for da administração (P-01) —, tudo o que está vinculado ao cadastro é descartado na
mesma transação, sem preparo manual:

| **Módulo** | **Tratamento** |
|---|---|
| MOD-04 Documentos | Descartados por destruição da chave (DD-04), com registro |
| MOD-03 Operação | Presenças, alocações e trocas removidas, com registro |
| MOD-02 Cadastro | Paciente anulado, com os dados pessoais apagados e os números liberados (DD-89); deixa de aparecer em busca, escala, relatório e pendência |

Não há transferência para outro paciente. A duplicata é barrada na origem pelo prontuário obrigatório
e único (P-03, INV-07), pelo CPF único (P-04) e pelo alerta da tríade (INV-08).

A tela de decisão mostra à administração, antes da aprovação, quantos documentos, presenças e
alocações serão descartados, e se há sessão confirmada entre elas. Presença removida de sessão já
confirmada marca o mês como alterado após o fechamento, quando for o caso (RF-915). O descarte de
documento na anulação não fere a INV-13: a retenção de vinte anos protege o prontuário de um paciente,
e o papel continua sendo o registro de origem (DEC-04).

---

### 6.10 Eliminação ao fim da guarda (DD-120)

| **Passo** | **Quem** | **O que acontece** |
|---|---|---|
| Prazo | Derivado | Sem período aberto: vinte anos depois do evento de saída mais recente ou do último documento incorporado, o que vier depois (DD-01). Novo período anula o prazo |
| Pendência 21 | MOD-02, para a administração | "Guarda legal de 20 anos vencida em …: aprove a eliminação dos dados pessoais". Some quando aprovada |
| Aprovação | Administração | Na tela dos cadastros ao fim da guarda, um ou vários de uma vez; confere de novo que o prazo venceu. Grava `eliminacao_cadastro` e a trilha |
| Eliminação | Job `eliminacao_cadastros`, na execução seguinte | Por cadastro, numa transação, sob a trava do agregado: confere o prazo de novo; descarta os documentos que restarem (MOD-04, DD-04); apaga os dados pessoais, contatos e telefones; marca `eliminado_em`. Se o prazo não vale mais, desfaz a aprovação |

| **O que fica** | **O que sai** |
|---|---|
| O id, as datas de criação e de eliminação e a versão do cadastro; períodos, coberturas e eventos; presenças, alocações e trocas; emissões e pedidos do titular, que só guardam o id; o registro do descarte de cada documento | Prontuário, nome, nascimento, sexo, nome da mãe, CPF, CNS, RG, naturalidade, endereço e CEP; contatos e telefones; a chave e o arquivo dos documentos |

Para os outros módulos, a leitura do cadastro devolve a identificação "Cadastro eliminado ao fim da guarda", sem
prontuário, nascimento nem nome da mãe; os relatórios contam o cadastro como sem sexo, idade e município. A busca,
a ficha e as alterações tratam o eliminado como o anulado: ele não existe.

## 7. MOD-03 — Operação

### 7.1 Agregados

| **Agregado** | **Raiz e partes** | **Invariantes e regras** |
|---|---|---|
| Escala | Tabela fixa: código, turno, dias da semana, horário de início e de fim (DEC-52). Na interface da recepção, o turno aparece como primeiro, segundo ou terceiro (DD-75). Turno 1: 06:00–10:00; turno 2: 11:00–15:00; turno 3: 16:00–20:00 (P-14) | Carregada por migração; nunca alterada pela aplicação. O intervalo de uma hora entre turnos coincide com a preparação do turno seguinte (DD-30) |
| Alocação | Linha por vigência, ligada ao período de tratamento | INV-03; uma alocação por período e data de início; escala nula = sem alocação (DD-27) |
| Troca pontual | Paciente, data de origem, data e escala de destino, termo | Origem é dia da escala vigente do paciente; destino no mesmo mês da origem (P-11); ambos em período aberto |
| Extra planejada | Paciente, data, escala, situação | Data em período aberto; escala diferente da vigente |
| Sessão de turno | Sessão, presenças, ciências da enfermagem | Unicidade por data e escala; confirmada só a partir da última hora do turno (DD-32); após confirmada, alteração só por autorização |
| Ligação manual | Par ausência–presença escolhido pela recepção | Mesmo paciente e mesmo mês; cada lado em no máximo uma ligação |
| Mês alterado | Competência, instante, responsável, autorizador, motivo | Só inserção (RF-915) |

### 7.2 A lista esperada de uma sessão

Função pura `lista_esperada(data, escala)`, usada na tela do turno e na confirmação:

1. Pacientes cuja alocação vigente na data é essa escala, com período aberto na data e sem óbito
   anterior à data (INV-01, INV-04).
2. Mais os pacientes com troca pontual cujo destino é essa sessão.
3. Mais os pacientes com extra planejada para essa sessão.
4. Os pacientes cuja troca pontual tem origem nessa sessão aparecem pré-marcados como ausentes e
   identificados como troca (P-10). Se o paciente comparecer mesmo assim, a recepção desmarca; a troca
   deixa de compensar e a presença no destino, se houver, passa a ser extra (§7.4).
5. Os acrescentados pela recepção vêm das linhas de presença já gravadas (DD-24).

O paciente sem alocação não aparece em nenhuma lista; aparece na pendência "sem alocação" (RF-403).

### 7.3 Ciclo da sessão de turno

| **Momento** | **Estado** | **O que acontece** |
|---|---|---|
| Até uma hora antes do início (parâmetro) | Futura | Visível só para consulta; nada se marca, salvo trocas e extras da enfermagem |
| Da hora de preparação ao início do turno | Em preparação | Tela do próximo turno: lista esperada, com as pendências de cada paciente (DD-30). Permite marcar ausência já avisada pelo paciente (P-13), gravada como exceção; confirmar ainda não |
| Do início do turno em diante | Devida | A tela do turno mostra a lista esperada, todos presentes por padrão. Marcações gravam exceções |
| Última hora do turno (parâmetro) | Devida, com confirmação liberada | Pedido de confirmação em destaque (DD-32) |
| Após o fim do horário do turno, sem confirmação | Devida, em urgência | Pendência de urgência, a mais antiga primeiro, com a contagem (modelo §7.11) |
| Confirmação | Confirmada | Resolve a lista esperada, grava todas as presenças e o autor; tudo numa transação, com a sessão travada |
| Sessão que não aconteceu (P-12) | Não realizada | Só a administração registra, com motivo, em vez de confirmar. Nenhuma presença é gravada; a sessão sai das previstas e não gera ausências. Registrada só para sessão ainda não confirmada; sessão confirmada precisa ser reaberta antes, por autorização |
| Depois de confirmada | Confirmada | Alteração, reabertura ou mudança de alocação que a alcance só por autorização (RF-1008); se o mês já estiver fechado, gera a marca (DD-26) |

Não existe estado "aberta" gravado: "em preparação" e "devida" são derivados do calendário e do
relógio (DD-23). Na interface, o ciclo inteiro acontece na tela inicial (DD-76). No intervalo entre dois turnos, a tela inicial mostra os dois ao mesmo tempo: o turno
que acabou, pedindo confirmação, e o próximo, em preparação.

### 7.4 Classificação e pareamento — `CompensacaoEngine`

Função pura, por paciente e por mês. Entradas: vagas previstas (datas e escalas pela alocação
vigente, dentro do período, sem as sessões não realizadas), presenças (confirmadas, ou resolvidas pela lista esperada se a sessão
ainda não foi confirmada), trocas pontuais e ligações manuais. Saída: classificação de cada presença,
pares formados com sua origem, ausências não compensadas, balanço e a indicação de provisório.

1. **Regular:** presença em vaga prevista.
2. **Ausências:** vagas previstas marcadas como ausentes.
3. **Presenças fora da escala:** presenças que não ocupam vaga prevista.
4. **Pares, em ordem de prioridade:**
   - troca pontual, quando a origem é ausência e o destino foi presença;
   - ligação manual, quando os dois lados ainda são válidos;
   - automático: ausências livres e presenças livres, cada lista em ordem cronológica (data e turno),
     pareadas uma a uma — a mais antiga com a mais antiga (RF-918).
5. **Classificação da presença fora da escala:** troca pontual, reposição (par manual ou automático) ou
   extra (sem par).
6. Ligação manual que deixou de ser válida, por alteração posterior, é ignorada e informada na tela.

Não há "desligar" um par sem formar outro: dentro do mês, ausência e extra livres sempre se
compensam (modelo §7.14). Refazer o pareamento é escolher outras ligações.

### 7.5 Balanço mensal (RF-916)

| **Número** | **Cálculo** |
|---|---|
| Previstas | Vagas da escala vigente em cada data do mês, dentro do período de tratamento, a partir da implantação, incluindo o dia do evento de encerramento (P-09) e excluindo sessões não realizadas (P-12) |
| Realizadas | Presenças, de qualquer classificação |
| Ausências não compensadas | Ausências sem par |
| Reposições | Pares manuais e automáticos, mais trocas pontuais realizadas |
| Extras | Presenças fora da escala sem par — provisórias com o mês aberto, definitivas com o mês fechado |

O aviso de RF-506 aparece ao acrescentar um paciente que já tem quatro extras provisórias no mês; a
pendência "extra além do limite" existe a partir da quinta (RN-01). Nenhum dos dois bloqueia.

### 7.6 Propriedades verificadas por teste (DD-29)

- Cada ausência e cada presença participa de no máximo um par.
- Todo par liga ausência e presença do mesmo paciente e do mesmo mês.
- O número de pares automáticos é o menor entre ausências livres e presenças livres.
- A saída não depende da ordem em que as entradas são fornecidas.
- Previstas = regulares + ausências, para todo paciente e mês.

### 7.7 Regras

| **Regra** | **Tipo** | **Onde** |
|---|---|---|
| Alocação exige período aberto na data de início (INV-03) | Bloqueio | Serviço |
| Alocação, troca ou extra com data em que há sessão confirmada afetada | Requer autorização | Serviço (`RequerAutorizacao`) |
| Presença só em sessão cuja data esteja em período aberto do paciente (INV-04) | Bloqueio | Serviço e lista esperada |
| Nenhum fato datado após o óbito (INV-01, DD-21) | Bloqueio | Serviço, pelo contrato `data_obito` |
| Marcação de ausência só a partir da preparação (P-13); confirmação só a partir da última hora do turno (DD-32) | Bloqueio | Serviço |
| Troca pontual com origem e destino em meses diferentes (P-11). A tela orienta a registrar ausência num mês e extra planejada no outro | Bloqueio | Serviço |
| Sessão não confirmada não conta como frequência lançada (INV-14) | Estrutural | Presenças só materializadas na confirmação (DD-24) |
| Ocupação de escala não tem limite (RF-404) | Sinalização | Consulta |
| Quinta extra no mês | Sinalização | Engine e pendência |
| Presença acrescentada pela recepção sem troca nem extra planejada gera pendência de ciência para a enfermagem (RF-921) | Sinalização | Consulta |

### 7.8 Participação em operações de outros módulos

| **Porta** | **Comportamento do MOD-03** |
|---|---|
| `VerificadorImpedimento` — encerramento de período | Presença (confirmada ou marcada) em data posterior à do evento **impede**, com a lista. Só ocorre com evento de data retroativa; a tela oferece a solicitação de autorização para corrigir as presenças. Trocas e extras planejadas depois da data são **canceladas automaticamente** na mesma transação, com registro (P-08). Alocações não precisam de tratamento: terminam com o período (DD-27) |
| `ParticipanteAnulacao` | Descarta presenças, alocações, trocas, extras, ligações e ciências do cadastro anulado; informa antes quantas e se há sessão confirmada; gera a marca se alcançar mês fechado |
| `ExecutorAutorizavel` | `operacao.sessao.reabrir`, `operacao.presenca.alterar_confirmada`, `operacao.alocacao.registrar_retroativa`, `operacao.troca.cancelar_realizada`, `operacao.pareamento.refazer` em mês fechado. Cada executor verifica se alcança mês fechado e grava a marca (DD-26) |
| Consome `DocumentoIncorporado` | DOC-03 assinado liga-se à troca pontual; DOC-07 assinado liga-se ao paciente e à competência em `termo_extra` (RF-805: um termo por paciente por mês) |

### 7.9 Esquema físico decidido aqui

| **Tabela** | **Colunas principais** | **Restrições** |
|---|---|---|
| `escala` | código, turno, dias, hora_inicio, hora_fim | Carga por migração |
| `alocacao` | periodo_id, escala_id (anulável), vigencia_inicio | Único (periodo_id, vigencia_inicio) |
| `troca_pontual` | paciente_id, data_origem, data_destino, escala_destino_id, documento_id, cancelada_em, cancelada_motivo | Único (paciente_id, data_origem) entre as não canceladas |
| `extra_planejada` | paciente_id, data, escala_id, cancelada_em, cancelada_motivo | Único (paciente_id, data, escala_id) entre as não canceladas |
| `termo_extra` | paciente_id, competencia, documento_id | Único (paciente_id, competencia) |
| `sessao_turno` | data, escala_id, confirmada_em, confirmada_por, nao_realizada_motivo (P-12), versao | Único (data, escala_id) |
| `presenca` | sessao_id, paciente_id, situacao | Único (sessao_id, paciente_id) |
| `ligacao_manual` | ausencia_id, presenca_id | Únicos em cada coluna; mesmo paciente e mês verificados no serviço |
| `ciencia_enfermagem` | presenca_id, registrada_em, registrada_por | Chave primária em presenca_id |
| `mes_alterado` | competencia, instante, responsavel_id, autorizador_id, motivo, solicitacao_id | Só inserção |

A unicidade "entre as não canceladas" usa a mesma técnica da §6.4: coluna gerada nula quando
cancelada, com índice único.

### 7.10 Contratos públicos

**Para a interface**

| **Serviço.método** | **Entrada** | **Saída** | **Erros** |
|---|---|---|---|
| `EscalaService.alocar` / `alocar_em_lote` | Contexto, período ou lista, escala, início | — | `RegraViolada` (INV-01, INV-03), `RequerAutorizacao` |
| `EscalaService.registrar_troca` / `cancelar_troca` | Contexto, paciente, origem, destino | id | `RegraViolada`, `RequerAutorizacao` |
| `EscalaService.registrar_extra` / `cancelar_extra` | Contexto, paciente, data, escala | id | `RegraViolada`, `RequerAutorizacao` |
| `SessaoTurnoService.proximo_turno` | Contexto, instante | data, escala e lista esperada da sessão em preparação, ou nada | `AcessoNegado` |
| `SessaoTurnoService.tela_do_turno` | Contexto, data, escala | lista esperada com marcações, situação e contagem de extras de cada paciente | `AcessoNegado` |
| `SessaoTurnoService.marcar_ausencia` / `desmarcar` | Contexto, data, escala, paciente | — | `RegraViolada`, `RequerAutorizacao` |
| `SessaoTurnoService.acrescentar_paciente` | Contexto, data, escala, paciente, ausência a ligar (opcional) | ausências do mês e contagem de extras (RF-917, RF-506) | `RegraViolada` (INV-01, INV-04) |
| `SessaoTurnoService.confirmar` | Contexto, data, escala, versão | — | `ConflitoDeVersao`, `RegraViolada` |
| `SessaoTurnoService.registrar_nao_realizada` | Contexto (A), data, escala, motivo | — | `AcessoNegado`, `RegraViolada` (sessão futura ou já confirmada) |
| `SessaoTurnoService.devidas_nao_confirmadas` | Contexto | lista, da mais antiga, com a contagem | — |
| `FrequenciaService.pareamento_do_mes` / `refazer` | Contexto, paciente, competência, ligações | pares com a origem de cada um | `RequerAutorizacao` em mês fechado |
| `FrequenciaService.balanco` | Contexto, paciente, competência | balanço e provisório/definitivo | — |
| `FrequenciaService.dar_ciencia` | Contexto, presença | — | `AcessoNegado` |

**Para outros módulos (somente leitura)**

| **Método** | **Saída** | **Usado por** |
|---|---|---|
| `mes_fechado(competencia)` | bool e sessões pendentes | MOD-05 (RF-913) |
| `sessoes_nao_confirmadas(inicio, fim)` | lista | MOD-05 (RF-914), MOD-07 |
| `marcas_alteracao(competencia)` | lista | MOD-05 (RF-915) |
| `frequencia_do_mes(competencia)` | balanço e classificações de todos os pacientes | MOD-05 (relatório mensal) |
| `pendencias_operacao()` | sem alocação, ciência, extra além do limite, termo a emitir, sessões devidas | MOD-07 |

A tela de preparação usa, do MOD-07, `pendencias_dos_pacientes(contexto, ids)`, que devolve as
pendências de cada paciente já filtradas pela matriz §3.2.13 da ERS. O contrato é detalhado no design
do MOD-07.

### 7.11 Eventos de domínio

Consome `DocumentoIncorporado` e `DocumentoRevinculado` (§3.11). Não publica eventos: o encerramento de
período e a anulação chegam pelas portas da §7.8 (DD-74).

---

## 8. MOD-04 — Documentos

### 8.1 Agregados

| **Agregado** | **Raiz e partes** | **Invariantes e regras** |
|---|---|---|
| Tipo de documento | Tabela fixa no núcleo (DEC-41): código, família, anos de retenção, participação no checklist (com condição, como o cartão do convênio), evento que o exige, origem permitida (scanner ou webcam), campos candidatos da extração | Nunca configurável pela tela; sem tipo genérico (DC-02). Catálogo na §8.2 |
| Ingestão | Ingestão | Máquina de estados da §8.4. Uma ingestão gera no máximo um documento. Token de uso único, com prazo |
| Documento | Documento | Imutável: arquivo, hash e chave nunca mudam (INV-06). Paciente muda só por revinculação. Descartado só após o prazo (INV-13, DD-04) |

### 8.2 Catálogo de tipos de documento (P-16)

| **Tipo** | **Família** | **Checklist** | **Exigido por evento** | **Origem** |
|---|---|---|---|---|
| Comprovante de endereço | Cadastro | Sim | — | Scanner |
| Cartão do SUS | Cadastro | Sim | — | Scanner |
| Cartão do convênio | Cadastro | Sim, se o período tiver cobertura por convênio | — | Scanner |
| Documento de identidade | Cadastro | Não | — | Scanner |
| Foto do paciente | Cadastro | Não | — | Webcam |
| Certidão de óbito | Prontuário | Não | Óbito | Scanner |
| Documento de alta | Prontuário | Não | Alta | Scanner |
| Encaminhamento de transferência | Prontuário | Não | Transferência | Scanner |
| Documento do centro transplantador | Prontuário | Não | Transplante | Scanner |
| Termo de interrupção do tratamento assinado (DOC-06) | Prontuário | Não | Desistência | Scanner |
| Declaração de troca de turno assinada (DOC-03) | Prontuário | Não | — (termo da troca, RF-809) | Scanner |
| Termo de diálise extra assinado (DOC-07) | Prontuário | Não | — (termo do mês, RF-809) | Scanner |
| Termo de cateter assinado (DOC-02) | Prontuário | Não | — | Scanner |
| Termo de alimentos assinado (DOC-04) | Prontuário | Não | — | Scanner |
| Carta de recusa assinada (DOC-05) | Prontuário | Não | — | Scanner |

Retenção de 20 anos para as duas famílias, contada como na DD-01. Novo tipo exige nova versão do
sistema (DEC-41).

### 8.3 Pipeline de ingestão

| **Etapa** | **Onde** | **Controles** | **Rejeição** |
|---|---|---|---|
| 1. Abertura | Web | Paciente não anulado, tipo compatível com a origem; token de uso único (DD-05), válido por 10 minutos (SEG-01) | — |
| 2. Recebimento | Web | Token válido e não usado; limite de tamanho no servidor durante a leitura do fluxo (SEG-06); nome aleatório (SEG-07); gravação cifrada na quarentena (SEG-08, DD-34); hash de entrada | Token inválido ou excesso de tamanho |
| 3. Validação | Worker, subprocesso | Tipo real por assinatura binária, lista de permissão PDF, JPEG, PNG e TIFF (SEG-02 a 05); limites de pixels e páginas (SEG-30) | Tipo não permitido, limites excedidos |
| 4. Varredura | Worker | ClamAV pelo socket do serviço; idade das assinaturas conferida (SEG-09, SEG-21) | Detecção, ou assinaturas vencidas |
| 5. Reconstrução | Worker, subprocesso | Cada página rasterizada e reconstruída como imagem limpa; documento em PDF/A sem camada de texto, 300 dpi em tons de cinza; foto em JPEG colorido, reencodado e sem metadados (SEG-10, DC-07) | Falha ou tempo excedido |
| 6. Extração | Worker, subprocesso, se ligada | Tesseract sobre a imagem reconstruída; só os campos candidatos do tipo (DD-40, SEG-31) | Nunca rejeita: sem extração, a conferência segue manual (RNF-702) |
| 7. Conferência | Web | Imagem reconstruída, identificação do paciente de destino em destaque (RF-712), campos candidatos com baixa confiança destacados (RF-704) | Recepcionista rejeita com motivo: ilegível, paciente errado, tipo errado |
| 8. Incorporação | Web, CofreDocumentos | Chave aleatória por documento, cifrada pela chave mestra; AES-256-GCM com o id do documento como dado associado; gravação em duas fases (DD-37); hash no banco e na trilha (SEG-15); quarentena apagada | — |

Cada etapa confere o hash produzido pela anterior (SEG-27). Toda rejeição encerra a ingestão com o
motivo, informa o operador e nunca armazena o arquivo (SEG-12).

### 8.4 Estados da ingestão

| **Estado** | **Próximo** | **Gatilho** |
|---|---|---|
| Aberta | Recebida, Expirada, Cancelada | Arquivo recebido; prazo do token; operador cancela |
| Recebida | Em processamento | Worker toma da fila (DD-33) |
| Em processamento | Aguardando conferência, Rejeitada | Etapas 3 a 6 |
| Aguardando conferência | Incorporada, Rejeitada, Expirada | Recepcionista confirma ou rejeita; 24 h sem ação (DD-34) |

Incorporada, Rejeitada, Expirada e Cancelada são finais. Worker reiniciado no meio do processamento
retoma a ingestão do início da etapa 3, porque nenhuma etapa grava fora da quarentena.

### 8.5 Digitalização pela rede — protocolo

O servidor aciona o scanner pela rede (DD-122), sem software na estação. Validado na Brother DCP-L2540DW da
recepção em 02/12/2026: o aparelho fala WSD (WS-Scan) em `http://<ip>:80/WebServices/Device` e não fala eSCL;
vidro e alimentador automático funcionaram pela rede, no Wi-Fi e, depois, no cabo pelo switch.

**Busca e escolha**

1. A tela de digitalização mostra os scanners já apelidados, com o último usado na estação já marcado (pelo cookie
   `__Host-sar_scanner`, DD-122), e, a pedido ("Procurar scanners" ou "Procurar de novo"), busca na rede.
2. O servidor sonda por WS-Discovery (UDP 3702), para o grupo multicast e para cada endereço da faixa
   `SAR_SCANNER_REDE`, e varre a mesma faixa em HTTP (porta 80) atrás de `/eSCL/ScannerCapabilities` e dos
   metadados WSD (`/WebServices/Device` ou o endereço anunciado na sondagem). A busca leva poucos segundos.
3. Cada endereço que respondeu é descrito: modelo, identidade (o `urn:uuid` do aparelho; sem ele, o número de série;
   sem os dois, o endereço) e protocolo, com o eSCL preferido quando o aparelho fala os dois.
4. O aparelho novo aparece pelo modelo, com a etiqueta "Novo"; o apelidado que não respondeu, com "Não respondeu".
   Nenhum endereço de rede vai à tela.
5. Na primeira escolha de um aparelho novo, quem digitaliza dá um apelido ("Recepção", "Balcão 2"). Daí em diante,
   o aparelho aparece pelo apelido, mesmo depois de mudar de IP ou passar do Wi-Fi ao cabo.
6. A tela "Scanners" (menu) lista os apelidados, com o modelo e a última resposta. Recepção e administração renomeiam;
   recepção, administração e TI removem o aparelho que saiu da recepção.

**Captura**

1. A tela abre a ingestão no servidor e recebe o id e o token (§8.3, etapa 1).
2. A tela pede ao servidor a digitalização (`POST /documentos/ingestoes/<id>/digitalizar`), com o scanner, o papel
   (vidro ou alimentador) e o token, e passa a acompanhar a ingestão enquanto espera a resposta.
3. O servidor confere que o aparelho no endereço guardado ainda é o mesmo (pela identidade); se não for, ou se não
   responder, procura de novo pela identidade e atualiza o endereço. Outro aparelho no IP guardado não é usado.
4. O servidor pede o trabalho: JPEG, tons de cinza (DC-07, DD-78), 300 dpi, A4. No WSD, `CreateScanJob` e
   `RetrieveImage` por página, em MTOM; no eSCL, `POST /eSCL/ScanJobs` e `NextDocument` por página.
5. **A cada página recebida**, o servidor a entrega à ingestão pelo token, como no envio de página (§8.3, etapa 2):
   limite de tamanho, gravação cifrada na quarentena. Nada é gravado em outro lugar (SEG-28).
6. Terminado o papel, o servidor conclui a ingestão com o número de páginas; ela vai à fila (DD-33) e o token deixa
   de valer. A resposta leva o número de páginas e grava o scanner usado no cookie da estação; a tela segue
   acompanhando a ingestão até a conferência.

Uma captura por scanner de cada vez no servidor; o próprio aparelho recusa um segundo trabalho vindo de outro lugar.

**Erros**

| **Situação** | **Código** | **Ingestão** |
|---|---|---|
| Alimentador vazio, ou vidro sem resposta de página | `scanner.sem_papel` | Cancelada: põe-se o papel e clica-se em "Digitalizar" de novo |
| Aparelho trabalhando para outro | `scanner.ocupado` | Cancelada |
| Aparelho desligado, fora da rede ou outro no endereço, sem achar pela identidade | `scanner.indisponivel` | Cancelada |
| Vidro ou alimentador que o aparelho não tem; formato JPEG não oferecido | `scanner.papel`, `scanner.formato` | Cancelada |
| Falha depois da primeira página (rede, aparelho, limite de páginas ou de tamanho) | `scanner.falha` ou o código da ingestão | Cancelada: as páginas recebidas saem da quarentena |
| Faixa da rede não configurada | `scanner.rede` | Não abre a busca |

Toda falha cancela a ingestão, e a tela mostra a mensagem no lugar do erro e limpa o acompanhamento: a tentativa
seguinte abre outra, e nenhuma fica pendurada até expirar.

**Cuidados com o que vem da rede.** Endereços anunciados pelos aparelhos não são seguidos às cegas: o servidor só
conversa com IP literal dentro da faixa configurada, por HTTP, sem proxy e sem seguir redirecionamento, e troca o nome
anunciado pelo IP de onde veio a resposta. O XML é lido sem entidades nem DTD, e toda resposta tem teto de tamanho
(controle e página). O log técnico (DD-81) registra só os eventos `documento.scanner.busca` (quantos responderam),
`documento.scanner.digitalizou` (protocolo e duração) e `documento.scanner.falhou` (código), nunca endereço nem
imagem.

**Risco aceito.** WSD e eSCL desses aparelhos são HTTP sem cifra: a página atravessa a rede local em claro entre o
scanner e o servidor. Aceito em 02/12/2026; o scanner fica no cabo, pelo switch da rede do SAR, e não numa rede de
visitantes.

**Medidas do teste** (DCP-L2540DW pela rede, WSD, 300 dpi, JPEG colorido, 02/12/2026)

| **Medida** | **Observado** | **Uso** |
|---|---|---|
| Vidro, uma página | 15,8 s, 201 KB | RNF-208 |
| Alimentador, duas folhas | 26,8 s no total, 469 KB | RNF-208 |
| Mesma captura pelo WIA, por USB, na estação (22/10/2026, cinza) | 8,4 s pelo vidro; 3 folhas em 14,7 s | Comparação |

**Orçamento do RNF-208 (30 s da captura à conferência, A4 a 300 dpi):** pela rede, a captura pelo vidro mediu cerca de
16 s em cor, contra 9 s pelo USB, e a página já chega comprimida (sem conversão). Sobram cerca de 14 s para validação,
varredura, reconstrução e leitura no servidor, abaixo do alvo de **15 s por página** do §6.3 do PT_recepcao. A captura
em tons de cinza, que é a usada, ainda não foi medida pela rede: a medição de homologação (§6.3 do PT_recepcao) decide
se o orçamento fecha ou se o alvo de processamento precisa baixar.

**Histórico.** Até a DD-122, um agente em Python na estação acionava o scanner pelo WIA e enviava cada página ao
servidor (teste do R-34, 05 e 06/10/2026, Brother DCP-1610NW; 22/10/2026, DCP-L2540DW por USB). O agente saiu pelo
R-43: exigia instalar e reconfigurar em cada estação, sem TI permanente.

A foto do paciente segue pelo módulo JavaScript de câmera (AD-18), direto ao servidor.

### 8.6 Consulta, versões, revinculação e descarte

| **Operação** | **Comportamento** |
|---|---|
| Ver | Permissão por perfil, família e paciente; auditoria antes da entrega; decifra em memória; confere o hash (DD-38); página servida como imagem, `Cache-Control: no-store`, `X-Content-Type-Options: nosniff` (SEG-19) |
| Baixar | Ação explícita, só pela administração (P-17), auditada |
| Nova versão | Nova ingestão com a versão anterior indicada e motivo; a anterior permanece consultável (RF-708) |
| Revincular | Motivo obrigatório; paciente de destino não anulado; publica `DocumentoRevinculado`, e MOD-02 e MOD-03 desfazem vínculos de comprovante e de termo que não pertençam mais ao paciente |
| Descartar ao fim do prazo | Pendência para a administração quando o prazo derivado vence (DD-01); operação autorizada; destrói a chave e o arquivo; a linha permanece como registro do descarte (DD-04) |
| Anulação de cadastro | Mesmo mecanismo do descarte, pela porta `ParticipanteAnulacao` (DEC-61) |
| Bloqueio (P-19) | Detecção no rescan ou hash divergente bloqueia a exibição e abre aviso para o TI, só com identificadores, e para a administração. **Detecção no rescan:** após revisão, a administração desbloqueia por autorização, se for falso positivo; se não for, o documento é substituído por nova versão digitalizada do papel. **Hash divergente:** o arquivo foi alterado ou corrompido, e desbloquear não o corrige. O TI restaura o arquivo do backup; se o hash voltar a conferir, o bloqueio cai sozinho. Sem cópia íntegra, nova versão digitalizada do papel, que é o registro de origem (DEC-04) |

### 8.7 Esquema físico decidido aqui

| **Tabela** | **Colunas principais** | **Restrições** |
|---|---|---|
| `tipo_documento` | código, família, anos_retencao, checklist, condicao_checklist, evento_exigente, origem, campos_extracao | Carga por migração (DEC-41) |
| `ingestao` | id aleatório, paciente_id, tipo, origem, vinculo, substitui_id, estado, motivo_rejeicao, token_hash, hash_entrada, hash_reconstruido, paginas, campos_candidatos_cifrados, criada_em, criada_por, atualizada_em | Índice por estado para a fila; `campos_candidatos_cifrados` anulado ao sair de "aguardando conferência" (P-18); nunca texto integral |
| `documento` | id aleatório, paciente_id, tipo, versao, substitui_id, arquivo, chave_cifrada, nonce, hash_sha256, prova_encadeamento, paginas, origem, capturado_em, capturado_por, local_digitalizacao, descartado_em, bloqueado_em, bloqueio_motivo | `hash_sha256` e `arquivo` únicos; `substitui_id` único (uma versão sucede outra só uma vez) |
| `scanner` | id, identidade, apelido, protocolo (wsd ou escl), endereco, modelo, criado_em, criado_por, visto_em | `identidade` e `apelido` únicos (o apelido sem diferença de caixa e acento); `identidade` não muda (privilégio só nas outras colunas); nada de paciente (DD-122) |

Usuário de banco dedicado ao módulo, com acesso só às tabelas acima e de leitura aos identificadores de
paciente (SEG-14). Repositório com permissão só para a conta de serviço, sem execução (SEG-13,
RNF-620).

### 8.8 Contratos públicos

**Para a interface**

| **Serviço.método** | **Entrada** | **Saída** | **Erros** |
|---|---|---|---|
| `IngestaoService.abrir` | Contexto, paciente, tipo, origem, vínculo opcional, versão substituída opcional | id e token | `AcessoNegado`, `RegraViolada` |
| `IngestaoService.receber` | token, fluxo do arquivo | — | `AcessoNegado`, `RegraViolada` (tamanho) |
| `IngestaoService.situacao` | Contexto, id | estado, motivo, campos candidatos quando houver | `AcessoNegado` |
| `IngestaoService.incorporar` / `rejeitar` | Contexto, id, motivo | id do documento | `RegraViolada` (estado) |
| `ScannerService.conhecidos` / `procurar` | Contexto | scanners apelidados e, na busca, os novos | `AcessoNegado`, `RegraViolada` (rede) |
| `ScannerService.apelidar` / `remover` | Contexto, identidade e apelido / id (remover: recepção, administração e TI) | scanner | `AcessoNegado`, `RegraViolada`, `NaoEncontrado` |
| `ScannerService.digitalizar` | Contexto, scanner, papel, ingestão e token | páginas | `AcessoNegado`, `RegraViolada` (`scanner.*`), `NaoEncontrado` |
| `DocumentoService.listar` | Contexto, paciente | metadados da versão vigente e histórico | `AcessoNegado` |
| `DocumentoService.pagina` | Contexto, documento, número | imagem em memória | `AcessoNegado`, `IntegridadeViolada` |
| `DocumentoService.baixar` | Contexto, documento | PDF em memória | `AcessoNegado` |
| `DocumentoService.revincular` | Contexto, documento, paciente, motivo | — | `AcessoNegado`, `RegraViolada` |

**Para outros módulos**

| **Método** | **Saída** | **Usado por** |
|---|---|---|
| `tipos_presentes(paciente_id)` | tipos com versão vigente | MOD-07 (checklist, RF-706) |
| `foto(contexto, paciente_id)` | imagem em memória | MOD-05 (crachá) |
| `copia_ao_titular(contexto, paciente_id)` | PDF único em memória, com a entrega auditada | MOD-11 (RF-1009) |
| `ultimo_documento_em(paciente_id)` | data | Cálculo do prazo (DD-01) |
| `elegiveis_descarte()` | documentos com prazo vencido | MOD-07 |

### 8.9 Eventos de domínio

Publica `DocumentoIncorporado` e `DocumentoRevinculado` (§3.11). A anulação chega pela porta
`ParticipanteAnulacao` (DD-74).

---

## 9. MOD-05 — Emissão e relatórios

### 9.1 Emissão de documentos

| **Documento** | **Fonte dos dados** | **Regra específica** |
|---|---|---|
| DOC-01 Ficha de cadastro | MOD-02, na ordem da ficha (RNF-401) | Leiaute fixo, só com os campos preenchidos (DD-106) |
| DOC-02 Termo de cateter | MOD-02 e MOD-06 | — |
| DOC-03 Declaração de troca de turno | MOD-03, a partir da troca pontual (RF-804) | Só para troca registrada e não cancelada |
| DOC-04 Termo de alimentos | MOD-02 e MOD-06 (endereço da clínica) | — |
| DOC-07 Termo de diálise extra | MOD-02 e turno vigente do MOD-03 (RF-805) | Aviso, sem bloqueio, se já houve emissão no mês (`ConfirmacaoNecessaria`) |
| Crachá | MOD-02 (nome, nascimento e mãe), foto do MOD-04, logotipo do MOD-06 (RF-808) | Sem foto, recusa com orientação de capturar a foto |

DOC-05 e DOC-06 não são emitidos (DEC-76): a clínica usa os formulários próprios, e a versão assinada volta pela
digitalização, nos tipos da §8.2.

Todos: cabeçalho institucional único (RF-802), disponível como variáveis em todo modelo, e data por
extenso com o município (RF-803), por função própria, sem depender da localidade do sistema
operacional. Geração em memória, entrega do PDF com `Content-Disposition: inline` e
`Cache-Control: no-store`, para impressão pelo navegador (RNF-206, RNF-405).

### 9.2 Modelos .docx (DD-42)

**Ciclo de um modelo**

1. A administração baixa o modelo ativo, edita no Word e envia a nova versão.
2. O sistema valida o arquivo (tabela abaixo) e lista cada problema encontrado, em linguagem simples.
3. Aprovado na validação, o sistema gera uma **prévia em PDF com paciente fictício**. A administração
   confere.
4. A administração ativa. A partir daí, toda emissão usa a nova versão.
5. As versões anteriores ficam guardadas; reverter é ativar uma delas de novo.

**Validação no envio**

| **Verificação** | **Motivo** |
|---|---|
| Arquivo .docx real, conferido por assinatura binária e estrutura; .docm e outros formatos recusados | Sem macros; mesmo princípio do SEG-02 e SEG-03 |
| Tamanho e número de partes internas limitados; leitura do XML sem resolução de entidades externas | Arquivo compactado malicioso e XML hostil |
| Nenhuma referência externa (imagem ou vínculo com endereço de fora) | O conversor nunca busca recurso externo (DD-46) |
| Toda variável pertence à lista fechada daquele documento; nenhuma estrutura além de variável (sem laços, condições ou filtros) | Impede execução de código pelo modelo; erro de digitação numa variável aparece no envio, não na emissão |
| Variável partida pelo Word em trechos com formatação diferente é apontada | Problema comum ao editar `{{ nome }}` no Word; o aviso diz qual variável redigitar |
| Fontes usadas disponíveis no conversor, ou substituta métrica conhecida | Evita que o PDF saia com leiaute diferente do Word |

**Variáveis.** Cada documento tem a sua lista, exibida na tela de envio pelo nome de uso (DD-142). Exemplos: DOC-03, `{{ data_origem }}`,
`{{ turno_origem }}`, `{{ data_destino }}`, `{{ turno_destino }}`; crachá, `{{ foto }}` e `{{ logotipo }}` como
imagens. Campo vazio sai em branco.

**Emissão.** Modelo ativo → preenchimento no ambiente isolado → .docx em memória → conversor → PDF em
memória → navegador. Nada é gravado em disco no servidor nem entregue em .docx à estação.

**Ponto de partida.** A construção entrega os cinco modelos iniciais (DOC-02, DOC-03, DOC-04, DOC-07 e crachá),
a partir dos formulários em branco da clínica, como versão 0 embutida (DD-103, DEC-76, RNF-903, DC-09).

### 9.3 Catálogo de relatórios

| **Relatório** | **Filtros** | **Colunas principais** | **Marcas** |
|---|---|---|---|
| Entradas por período (RF-902) | Período | Paciente, prontuário, início do período, se é retorno | Início da série (RF-907) |
| Pacientes por cidade (RF-903) | Período (DD-121) | Município, quantidade | Início da série, no alto do relatório de cadastro |
| Eventos por período (RF-904) | Período, tipo de evento | Paciente, evento, data, comprovante anexado | Início da série |
| Pacientes por convênio (RF-905) | Período: a cobertura vigente nele (DD-121) | Convênio ou SUS, quantidade; total de pacientes distintos | Idem |
| Frequência mensal (RF-906 e RF-916, DD-107) | Competência, paciente opcional | Paciente, previstas, realizadas, ausências, reposições, ausências não compensadas, extras (definitivas com o mês fechado) | Bloqueio se mês incompleto (RF-913); mês alterado (RF-915) |
| Prévia do mês corrente (DD-47) | Paciente opcional | As da frequência mensal | "PRÉVIA — mês em aberto" |
| Ocupação por escala (RF-908) | Data de referência | Um bloco por escala, com os pacientes (nome e prontuário) e o total no rodapé; os três turnos de segunda, quarta e sexta em sequência, depois os de terça, quinta e sábado; o total geral; e, só se houver, o bloco dos sem alocação. Na tela, a lista de cada bloco rola por dentro; no PDF e no XLSX, os blocos um embaixo do outro | — |
| Pacientes por faixa etária (RF-910) | Período (DD-121) | Faixa (RF-1206), quantidade; a média de idade, como nota | Idem |
| Pacientes por sexo (RF-911) | Período (DD-121) | Sexo, quantidade, não informado | Idem |
| Frequência em recorte livre | Período | Paciente, sessões | Sessões não confirmadas no intervalo (RF-914) |
| Aniversariantes do dia (RF-909) | — | Nome | Só na tela inicial; não exportável |

Cidade, convênio, faixa etária e sexo são escolhidos juntos, numa caixa de seleção, e saem num relatório só, com as tabelas acima em sequência (DD-109), para um período só (DD-121).

Sem tela intermediária (decidido em 09/11/2026, no uso das telas): o card de um relatório com filtros abre os filtros ali mesmo, na lista, já preenchidos com os padrões (o mês corrente até hoje no período, a data de hoje, o mês anterior na competência), e o relatório só é gerado no botão; um card aberto por vez. O relatório sem filtros (a prévia) abre direto. Gerado, o relatório traz os filtros no alto para gerar de novo.

Agregados não suprimem células (DEC-44) e seguem a mesma permissão e auditoria dos relatórios
nominais. Toda contagem de pacientes considera apenas cadastros não anulados.

**Detalhes da construção.** "Em tratamento na data" é ter um período que cobre a data, contando o dia do evento
(P-09); "em tratamento no período" é ter um período que toca o intervalo, e cada paciente conta uma vez (DD-121). Toda contagem lista as categorias com "não informado" e fecha com o total; na faixa etária e no sexo, todas
as categorias aparecem, mesmo com zero. Na cobertura vigente no período (RF-905), o paciente conta uma vez por
cobertura que teve no intervalo, e o total é de pacientes distintos. Na frequência mensal, "ausências" soma as não
compensadas e as reposições; o balanço as separa. O recorte livre lista quem esteve em tratamento em algum dia do
intervalo, com as sessões realizadas (presenças da confirmação, DD-24). O início da série (RF-907) sai na entrada,
nos eventos e no recorte livre, e uma vez no alto do relatório de cadastro; a marca de mês alterado (RF-915) traz a data e o motivo.
A ocupação nomeia a escala pelo turno e pelos dias (DD-75). A trilha guarda os filtros em texto, com o id do
paciente, nunca o nome. No PDF, a marca da prévia se repete no alto de cada página (DD-47).

### 9.4 Regras

| **Regra** | **Tipo** | **Onde** |
|---|---|---|
| Relatório mensal de frequência só com todas as sessões do mês confirmadas ou não realizadas (RF-913, DEC-66) | Bloqueio, informando quantas e quais faltam | Contrato `mes_fechado` do MOD-03 |
| Relatórios de frequência com sessão não confirmada no intervalo exibem a sinalização (RF-914) | Sinalização | Idem |
| Marca de mês alterado (RF-915) nos relatórios de frequência do período (P-21) | Sinalização | Contrato `marcas_alteracao` do MOD-03 |
| Faixa etária pela idade no último dia em tratamento no período, com a média (RF-910, DD-121) | Regra pura | Serviço |
| Série histórica informa o início na implantação (RF-907, RN-05) | Sinalização | Modelo tabular |
| Documento emitido sempre do cadastro selecionado, gerado de novo (RNF-903) | Estrutural | DD-43 |
| Emissão usa só modelo ativo e validado; a emissão registra a versão do modelo | Estrutural | DD-42 |

### 9.5 Esquema físico decidido aqui

| **Tabela** | **Colunas principais** | **Restrições** |
|---|---|---|
| `emissao_documento` | paciente_id, modelo, versao_modelo, referencia, emitido_em, emitido_por | Índice por paciente, modelo e competência, para o aviso do DOC-07 |
| `modelo_documento` | codigo, versao, arquivo, hash_sha256, enviado_em, enviado_por, ativado_em, ativado_por | Único (codigo, versao); uma versão ativa por código; sem dado de paciente |

Exportações não têm tabela própria: ficam na trilha de auditoria, com relatório, filtros e formato.

### 9.6 Contratos públicos

| **Serviço.método** | **Entrada** | **Saída** | **Erros** |
|---|---|---|---|
| `EmissaoService.emitir` | Contexto, modelo, paciente, parâmetros (troca, texto livre, profissional), confirmar_reemissao | PDF em memória | `AcessoNegado`, `RegraViolada`, `ConfirmacaoNecessaria` (DOC-07 no mês) |
| `EmissaoService.emitir_cracha` | Contexto, paciente | PDF em memória | `AcessoNegado`, `RegraViolada` (sem foto) |
| `EmissaoService.emitir_declaracao_titular` | Contexto (A), paciente, data de recebimento, páginas da cópia, referência da requisição | PDF em memória (DD-105) | `AcessoNegado`, `NaoEncontrado` |
| `ModeloService.enviar` | Contexto (A), código, arquivo | relatório de validação e prévia | `AcessoNegado`, `RegraViolada` (com a lista de problemas) |
| `ModeloService.ativar` / `reverter` | Contexto (A), código, versão | — | `AcessoNegado` |
| `RelatorioService.disponiveis` | Contexto | relatórios que o perfil vê (§4.5) | — |
| `RelatorioService.gerar` | Contexto, relatório, filtros | modelo tabular com marcas | `AcessoNegado`, `RegraViolada` (mês incompleto, com a lista) |
| `RelatorioService.exportar` | Contexto, relatório, filtros, formato | arquivo em memória | `AcessoNegado`, `RegraViolada` |
| `RelatorioService.aniversariantes` | Contexto, data | nomes | `AcessoNegado` |

**Para outros módulos:** a porta `EmissoesRegistradas` do núcleo (DD-02), implementada aqui, diz à
pendência de termo do MOD-03 (linha 5 da §11.1, RF-809) se a declaração de troca ou o termo de extra do mês
já foi emitido e espera o documento assinado. O aviso do DOC-07 é do próprio `EmissaoService`. O MOD-11 usa
`EmissaoService` para a declaração de atendimento ao titular e para a ficha (DOC-01).

---

## 10. MOD-06 — Configuração

### 10.1 Catálogo de parâmetros

Valores padrão decididos até aqui. **Operacional** é alterado pela administração; **técnico**, pelo TI.

| **Parâmetro** | **Padrão** | **Limites** | **Tipo** | **Origem** |
|---|---|---|---|---|
| Antecedência da preparação do turno | 60 min | 15–120 min | Operacional | DD-30, DEC-64 |
| Antecedência da liberação da confirmação | 60 min | 15–120 min | Operacional | DD-32, DEC-67 |
| Prazo do rascunho de cadastro / aviso antes do descarte | 3 dias / 1 dia | 1–30 / 1–7 dias | Operacional | RF-920 |
| Prazo de resposta ao titular | 15 dias | 1–15 dias | Operacional | DD-18, LGPD art. 19, II |
| Inatividade até encerrar a sessão | 10 min | 2–30 min | Técnico | DD-19 |
| Duração máxima da sessão de usuário | 12 h | 1–16 h | Técnico | DD-19 |
| Requisições de um usuário em 5 min até o alerta / acessos negados de um endereço / falhas de entrada de um endereço | 600 / 30 / 20 | 100–5000 / 5–500 / 5–200 | Técnico | DD-125, DEC-80 |
| Bloqueio de login: tentativas, bloqueio inicial, teto | 5, 5 min, 60 min | 3–10; 1–30; 15–240 min | Técnico | §5.2 |
| Validade do token de captura | 10 min | 2–30 min | Técnico | §8.3 |
| Prazo da quarentena e da ingestão pendente | 24 h | 1–72 h | Técnico | DD-34 |
| Tamanho máximo por página recebida (PNG) | 12 MB | 4–30 MB | Técnico | SEG-06; 3 vezes a maior página do teste do R-34 (3,9 MB) |
| Páginas por ingestão | 30 | 1–100 | Técnico | SEG-30 |
| Pixels por página | 12 milhões | Teto fixo de 20 milhões | Técnico | SEG-30; A4 a 300 dpi tem 8,9 milhões; ofício, 10,7 |
| Foto do paciente: tamanho e pixels | 2 MB; 4 milhões | Teto fixo | Técnico | Foto do teste: 128 KB, 0,9 milhão |
| Tempo máximo de processamento por página | 20 s | 10–60 s | Técnico | SEG-30; alvo de 15 s (§8.5) |
| Extração automática ligada | Sim | Sim/Não | Técnico | RNF-702, QAS-08 |
| Idade máxima das assinaturas do antimalware | 48 h | 24–168 h | Técnico | SEG-21 |
| Ocupação de disco que abre o alarme | 85% | 50–95% | Técnico | RNF-621, DD-111 |
| Data de implantação | Definida na implantação | Imutável após a primeira confirmação | Técnico | DD-51 |

Limites de captura e processamento calibrados no teste do R-34 (§8.5). Prazos do rascunho definidos pela clínica: 3 dias de guarda, com aviso no dia anterior ao descarte. O prazo do titular
tem teto de 15 dias porque é o limite legal.

### 10.2 Dados de referência

| **Dado** | **Conteúdo** | **Manutenção** |
|---|---|---|
| Dados institucionais (RF-1201) | Nome, endereço, CEP, município, UF, telefone, CNPJ | Administração; uma linha só |
| Logotipo (RF-1202) | Imagem reencodada (DD-50) | Administração |
| Convênios (RF-1204) | Nome, situação | Administração; inativar em vez de excluir (DD-49) |
| Municípios (RF-1205) | Código IBGE de 7 dígitos, nome, UF | Carga inicial por migração, com a tabela do IBGE já em 7 dígitos. Códigos de 6 dígitos das planilhas convertidos por consulta à tabela (DD-53). O TI pode **incluir** município novo pela tela, com alerta se o dígito verificador não conferir; município existente não é alterado nem excluído, porque cadastros e a instituição apontam para ele (DD-52) |
| Faixas etárias (RF-1206) | Onze faixas, DEC-49 | Migração; alteração em nova versão |

### 10.3 Contratos públicos

| **Método** | **Saída** | **Usado por** |
|---|---|---|
| `parametro(nome)` | valor tipado, sempre dentro dos limites | Todos |
| `institucional()`, `logotipo()` | dados e imagem | MOD-05 |
| `convenios_ativos()` | lista | MOD-02 |
| `municipio(codigo)`, `buscar_municipio(termo, uf)` | município | MOD-02 (residência só GO), MOD-05, MOD-06 |
| `ConfiguracaoService.incluir_municipio` | — ou `RegraViolada` (código existente), `ConfirmacaoNecessaria` (dígito não confere) | Interface |
| `codigo_7_digitos(codigo_6)` | código de 7 dígitos ou nada (DD-53) | MOD-10 |
| `faixas_etarias()` | faixas | MOD-05 |
| `ConfiguracaoService.alterar_parametro` | — ou `RegraViolada` (fora dos limites, imutável) | Interface |

### 10.4 Esquema físico decidido aqui

| **Tabela** | **Colunas principais** | **Restrições** |
|---|---|---|
| `parametro` | nome, valor, alterado_em, alterado_por | Chave primária em nome; nome precisa existir no registro do código |
| `instituicao` | nome, endereco, cep, municipio_id, uf, telefone, cnpj, logotipo | Linha única |
| `convenio` | nome, ativo | Nome único |
| `municipio` | codigo_ibge, nome, uf, incluido_em, incluido_por | Código único; carga inicial por migração; inclusões auditadas (DD-52) |
| `faixa_etaria` | inicio, fim | Carga por migração |

---

## 11. MOD-07 — Pendências

### 11.1 Catálogo de pendências

Linhas 1 a 13 reproduzem a matriz da ERS §3.2.13; as linhas 14 a 19 foram incluídas na ERS por DEC-70 (P-24), a linha 20, por DEC-72 (P-27), a linha 21, por DEC-77 (DD-120), e a linha 22, por DEC-80 (DD-125).
Prioridade: **U** urgência, sempre no topo; **A** alta; **N** normal. Dentro da mesma prioridade, a mais
antiga primeiro, com a contagem por tipo (RNF-408, IU-04).

| # | **Pendência** | **Fonte** | **Perfis** | **Pri.** | **Encerra quando** |
|---|---|---|---|---|---|
| 1 | Cadastro incompleto ou CEP não verificado | MOD-02 | R, A | N | Campo preenchido; CEP verificado |
| 2 | Documento do checklist faltante | MOD-04, com a cobertura do MOD-02 | R, A | N | Documento incorporado |
| 3 | Evento sem documento comprobatório | MOD-02 | R, A | A | Comprovante ligado ao evento |
| 4 | Sessão de turno não confirmada | MOD-03 | R, A | U | Sessão confirmada ou não realizada |
| 5 | Termo a emitir e assinar — troca ou extra (RF-809), com a etapa: a emitir, ou emitido e aguardando digitalização | MOD-03, com a emissão do MOD-05 | R, A, E | A | Termo assinado incorporado |
| 6 | Paciente sem alocação (RF-403) | MOD-03 | R, A, E | A | Alocação registrada |
| 7 | Presença fora da escala sem registro prévio (RF-921) | MOD-03 | E | N | Ciência registrada |
| 8 | Sessão extra além do limite mensal | MOD-03 | R, A, E | N | Fim do mês ou extra compensada |
| 9 | Possível duplicidade pela tríade | MOD-02 | R, A | N | Duplicidade descartada ou cadastro anulado |
| 10 | Pedido de titular, com prazo visível | MOD-11 | R, A, V | A; U a 3 dias do prazo | Pedido atendido ou negado |
| 11 | Solicitação de autorização | MOD-01 | A | A | Decidida |
| 12 | Falha na verificação da cadeia de auditoria | MOD-01 | A (aviso simples), T (diagnóstico) | U | Aviso encerrado pela administração |
| 13 | Rascunho próximo do descarte — só para o autor | MOD-02 | R, A | N | Rascunho salvo, retomado ou descartado |
| 14 | Documento capturado aguardando conferência | MOD-04 | R, A | A | Incorporado, rejeitado ou expirado (24 h) |
| 15 | Documento bloqueado (P-19) | MOD-04 | A; T só com identificadores | U | Desbloqueado ou substituído |
| 16 | Documentos elegíveis para descarte ao fim da retenção (DD-04) | MOD-04 | A | N | Descartados por autorização |
| 17 | Job agendado que não rodou no horário (R-38) | MOD-09 | T | U | Execução bem-sucedida |
| 18 | Assinaturas do antimalware desatualizadas (SEG-21) | MOD-04 | T | U | Assinaturas atualizadas |
| 19 | Ocupação de disco acima do limite (RNF-621) | MOD-09 | T | A | Ocupação abaixo do limite |
| 20 | *Retirada pela DEC-74 (DD-86): a âncora sai no rodapé dos documentos. O número não é reaproveitado* | — | — | — | — |
| 21 | Cadastro ao fim da guarda legal (DD-120) | MOD-02, com o último documento do MOD-04 | A | N | Eliminação aprovada (o job a executa) |
| 22 | Atividade incomum (DD-125) | MOD-01 | T | A | Alerta encerrado pelo TI, com o que apurou |

### 11.2 Regras de alcance

| **Regra** | **Pendências** |
|---|---|
| Só pacientes não anulados | Todas as de paciente |
| Só pacientes em tratamento (período aberto) | 1, 2, 6 (P-25, DEC-71) |
| Pacientes em qualquer situação | 3, 9, 10 |
| Só pacientes sem período aberto, não eliminados | 21 |
| Nenhum dado de paciente para o TI | 12, 15, 17, 18, 19 e 22 mostram só identificadores internos (RNF-625); a 22, também o endereço de rede |

### 11.3 Pendências por paciente

`dos_pacientes(contexto, ids)` devolve, para cada paciente, as pendências de paciente que o perfil pode
ver. É usada na preparação do turno (DD-30) e na ficha do paciente. Cada fonte responde ao conjunto de
ids numa consulta só, sem consulta por paciente.

### 11.4 A porta `FontePendencia`

| **Membro** | **Descrição** |
|---|---|
| `codigo` | Identificador da linha da matriz |
| `prioridade(item)` | U, A ou N; pode depender do item, como no prazo do titular |
| `listar(contexto)` | Itens com descrição, desde quando, paciente quando houver e destino para resolver |
| `listar_por_pacientes(contexto, ids)` | Mesmos itens, restritos aos pacientes informados; fontes sem paciente não implementam |
| `contar(contexto)` | Contagem, sem montar os itens, para a tela inicial |

### 11.5 Contratos públicos

| **Método** | **Saída** | **Usado por** |
|---|---|---|
| `PendenciaService.resumo(contexto)` | contagem por tipo, urgências primeiro | Tela inicial |
| `PendenciaService.listar(contexto, codigo)` | itens ordenados | Tela de pendências |
| `PendenciaService.dos_pacientes(contexto, ids)` | itens por paciente | Preparação do turno, ficha do paciente |

O MOD-07 não tem tabela: pendência é consulta (modelo §7.4).

---

## 12. MOD-08 — Dados

### 12.1 Componentes

| **Componente** | **Responsabilidade** |
|---|---|
| `modelos/<modulo>.py` | Modelos SQLAlchemy de cada módulo, com relacionamentos `lazy="raise"` (DD-12) |
| `UnidadeDeTrabalho` | Abre a transação por operação, fornece os repositórios, despacha eventos de domínio antes do commit (DD-15), grava a auditoria na fase de commit (DD-03), repete em impasse (DD-59) |
| Repositórios | Um por agregado, só com os métodos que os serviços usam; carregam explicitamente o necessário |
| `migracoes/` | Alembic (DD-60) |
| Linha de comando `sar` | Migrar, criar usuários, registrar execução externa (DD-62), verificar a cadeia sob demanda |

O contrato do MOD-08 com os demais módulos é a porta `UnidadeDeTrabalho` do núcleo (§3.3, §3.4): os
serviços abrem a unidade, pedem repositórios, publicam eventos e registram auditoria por ela, sem
importar SQLAlchemy.

### 12.2 Convenções do esquema físico

| **Item** | **Convenção** |
|---|---|
| Conjunto de caracteres | `utf8mb4`, collation `utf8mb4_0900_ai_ci` para texto buscável; `ascii_bin` para hashes, tokens e códigos |
| Instantes | `DATETIME(6)` em UTC; a conexão fixa o fuso em `+00:00` |
| Datas de calendário | `DATE`, na data local da clínica |
| Chaves | `BIGINT` sequencial interno; identificador aleatório UUIDv4 em `BINARY(16)` onde o id aparece em endereço (documento, ingestão, solicitação) |
| Hashes | SHA-256 em `CHAR(64)` hexadecimal |
| Nomes de restrições | Padrão fixo por tipo — `pk_`, `fk_`, `uq_`, `ix_`, `ck_` + tabela + colunas —, para que a geração de migração seja estável |
| Exclusão | Sem `ON DELETE CASCADE`; exclusão física só onde a regra permite, pelo usuário de banco que tem o privilégio |
| Concorrência otimista | Coluna `versao` nos agregados editáveis por tela (DD-17) |

### 12.3 Usuários de banco (DD-58)

| **Usuário** | **Processo** | **Privilégios principais** |
|---|---|---|
| `sar_web` | Web | Leitura e escrita nas tabelas de negócio; auditoria só `INSERT` e `SELECT`; `documento` sem `DELETE`, `UPDATE` só em `paciente_id`, `descartado_em`, `chave_cifrada`, `bloqueado_em` e `bloqueio_motivo`; `auditoria_cabeca` só `UPDATE` |
| `sar_worker` | Worker | O necessário para a fila de ingestão e para cada job; auditoria só `INSERT` e `SELECT`; `DELETE` só em `ingestao` e `rascunho_cadastro` |
| `sar_expurgo` | Job de expurgo da trilha | `DELETE` em `auditoria`, `INSERT` em `auditoria_corte` (§5.6) |
| `sar_migracao` | Contêiner de migração | Estrutura; usado só na implantação e nas atualizações |

Nenhum usuário do SAR existe na instância do SCE, nem o contrário (RNF-614). Senhas em segredo do
contêiner, fora do repositório.

### 12.4 Esquema físico implementado

O esquema está em código, pronto para o repositório:

| **Arquivo** | **Conteúdo** |
|---|---|
| `migracoes/versions/0001_esquema_inicial.py` | As 40 tabelas, com chaves, índices, restrições `CHECK` e colunas geradas |
| `migracoes/versions/0003_auditoria_correlacao.py` | Sessão e id da requisição na auditoria (DD-81); testada em ida, volta e ida |
| `migracoes/versions/0004_ancora_sem_anotacao.py` | Remove `anotada_em` e `anotada_por` da âncora (DD-86); testada em ida, volta e ida |
| `migracoes/versions/0005_anulacao_apaga_dados.py` | Prontuário e nome anuláveis só no paciente anulado (DD-89) |
| `migracoes/versions/0006_uma_cobertura_por_periodo.py` | Uma cobertura por período (DD-101) |
| `migracoes/versions/0007_parentesco_da_lista.py` | Parentesco do contato da lista fechada (DD-102) |
| `migracoes/versions/0008_cursor_dos_jobs.py` | Cursor das rotinas da madrugada no registro de execução (DD-64) |
| `migracoes/versions/0009_carga_avisos_amostra.py` | Avisos e amostra da carga, ativos confirmados no lote (DD-114) |
| `migracoes/versions/0010_eliminacao_fim_da_guarda.py` | `paciente.eliminado_em`, a verificação do mínimo também para o eliminado e a tabela `eliminacao_cadastro` (DD-120) |
| `migracoes/versions/0011_scanners_da_rede.py` | Tabela `scanner`: identidade do aparelho, apelido, protocolo e último endereço (DD-122) |
| `migracoes/versions/0012_alerta_atividade.py` | Tabela `alerta_atividade`: tipo, usuário ou endereço, contagem e encerramento pelo TI (DD-125) |
| `migracoes/versions/0013_responsavel_legal.py` | Coluna `contato.responsavel_legal`, um por paciente, com o primeiro contato dos pacientes existentes já escolhido (DD-126) |
| `migracoes/versions/0014_nomes_tipos_documento.py` | Nomes dos tipos de documento sem o código do formulário (DD-137) |
| `migracoes/versions/0002_dados_fixos.py` | Escalas (P-14), tipos de documento (§8.2), faixas etárias (DEC-49), municípios do IBGE (arquivo oficial em CSV) e a cabeça da cadeia |
| `migracoes/env.py` | Ambiente do Alembic; conexão com fuso `+00:00`, usuário `sar_migracao` |
| `usuarios_banco.sql` | Usuários `sar_web`, `sar_worker` e `sar_expurgo`, com privilégios por tabela e coluna (§12.3) |
| `verificar_esquema.sh` | 36 verificações: invariantes estruturais, privilégios e configuração de logs do servidor (DD-82) |

Testado do zero em MySQL 8.0: migração, reversão e nova migração; criação dos usuários; as 24
verificações passaram. A produção usa MySQL 9.7 LTS (AD-09); os recursos usados — `CHECK`, colunas
geradas, `SKIP LOCKED` e privilégio por coluna — existem desde a série 8.0. Repetir a verificação na
imagem de produção faz parte do plano de testes.

Refinamentos em relação às tabelas das seções de cada módulo: `ingestao.documento_id` liga a ingestão
ao documento que ela gerou; `emissao_documento.competencia` apoia o aviso do DOC-07;
`auditoria_ancora` teve `anotada_em` e `anotada_por` (pendência 20), removidas pela 0004 (DD-86); `aviso_integridade` trata só da
cadeia — o bloqueio de documento fica no próprio documento (P-19); `documento.prova_encadeamento`
aceita nulo só dentro da transação de incorporação (DD-37).

---

## 13. MOD-09 — Agendamento

### 13.1 Catálogo de jobs

Agendamento em `America/Sao_Paulo`. Todos são idempotentes. Rotinas leves rodam ao longo do dia ou no
início da noite. **Rotinas pesadas rodam de madrugada, a partir das 02:00, com 10 minutos entre uma e
outra (P-26, DD-64)**; as semanais e mensais, só aos domingos, quando a clínica não opera.

| **Job** | **Módulo** | **Quando** | **Intervalo máximo entre sucessos** | **Se perdeu o horário** | **Execução manual pelo TI (linha de comando, DD-112)** |
|---|---|---|---|---|---|
| Consumidor da fila de ingestão (DD-63) | MOD-04 | Contínuo, a cada 2 s | 5 min com fila não vazia | Retoma ao subir | — |
| Expiração de ingestões e limpeza da quarentena | MOD-04 | A cada 15 min | 1 h | Roda ao subir | Sim |
| Descarte de rascunhos vencidos | MOD-02 | Diário, 20:30 | 2 dias | Roda ao subir | Sim |
| Eliminação dos cadastros aprovados ao fim da guarda | MOD-02 | Diário, 20:45 | 2 dias | Roda ao subir | Sim |
| Varredura de arquivos órfãos no repositório (pesada) | MOD-04 | Diário, 02:10 | 2 dias | Próximo horário | Sim |
| Verificação da cadeia de auditoria e registro da âncora (pesada) | MOD-01 | Diário, 02:00 | 2 dias | Roda ao subir, fora da janela de operação | Sim |
| Idade das assinaturas do antimalware | MOD-04 | A cada hora | 3 h | Roda ao subir | Sim |
| Ocupação de disco | MOD-09 | A cada hora | 3 h | Roda ao subir | Sim |
| Backup: dump e restic (pesada; sistema operacional, DD-62) | Servidor | Diário, 02:20, depois da âncora do dia | 2 dias | Próximo horário | — |
| Cópia para o pen drive (manual, com registro) | Servidor | Semanal | 8 dias | — | — |
| Rescan antimalware do acervo (pesada) | MOD-04 | Domingo, 02:30 | 8 dias | Próximo domingo | Sim |
| Conferência de hash de todo o acervo (pesada) | MOD-04 | Primeiro domingo do mês, 02:40 | 35 dias | Próximo domingo | Sim |
| Expurgo da trilha com mais de 5 anos (pesada) | MOD-01 | Primeiro domingo do mês, 02:50 | 35 dias | Próximo domingo | Não |

A ordem importa: a verificação da cadeia registra a âncora às 02:00, e o backup das 02:20 a leva
consigo, como pede o DAS (A.2).

Removidos em relação ao DAS: abertura de sessões e lembrete de confirmação, que passaram a ser
derivados (DD-23, DD-32).

### 13.2 Âncora nos documentos (DD-86)

A verificação diária registra a âncora, e o backup das 02:20 a leva. O código de integridade da âncora
mais recente sai automaticamente no rodapé dos relatórios e dos documentos emitidos; as cópias
guardadas e entregues são a anotação fora do sistema (DAS, A.2), sem tarefa para ninguém. Numa
investigação, o código de um documento é conferido contra a trilha (`acesso.ancora.conferir`). A
pendência 20 deixou de existir (DEC-74).

### 13.3 Contrato de um job

Cada módulo declara seus jobs; a raiz de composição os registra no agendador. O job chama serviços,
nunca repositórios (DAS §4.2).

| **Campo** | **Descrição** |
|---|---|
| `nome` | Identificador único, usado na trava (DD-61) e em `job_execucao` |
| `modulo` | Módulo dono |
| `agenda` | Expressão de horário no fuso da clínica, ou intervalo |
| `pesado` | Entra na série da madrugada, com a trava compartilhada e o limite das 04:30 (DD-64) |
| `intervalo_maximo` | Acima dele sem sucesso, pendência 17 |
| `roda_ao_subir` | Executa na partida do worker se perdeu o horário (DD-08) |
| `manual_permitida` | O TI pode executar pela linha de comando do servidor (§4.8, DD-112) |
| `executar(contexto_sistema) -> ResultadoJob` | Itens processados, e se parou por limite de horário com cursor salvo |

### 13.4 Registro de execução

`job_execucao`: job, início, fim, resultado (sucesso, falha, sem trabalho), itens processados, resumo
do erro sem dado pessoal (RNF-624) e, desde a migração 0008, o cursor da rotina que parou no limite de horário
(DD-64). A pendência 17 compara, para cada job, o último sucesso com o intervalo máximo da §13.1: conta como sucesso
a execução terminada com "sucesso" ou "sem trabalho" e sem cursor (uma passada parcial do acervo não basta); sem
nenhum sucesso, o prazo conta da data de implantação. No job de ocupação de disco, `itens` guarda o percentual medido
(DD-111). O backup e a cópia para o pen drive são registrados pelos scripts do servidor (`sar job registrar`, DD-62);
o consumidor da fila, que é um laço e não um job, conta como parado quando há ingestão recebida esperando mais que
5 minutos.

---

## 14. MOD-10 — Carga inicial

### 14.1 Etapas

| # | **Etapa** | **Regra** | **Vai para exceções quando** |
|---|---|---|---|
| 1 | Leitura das planilhas pelo extrator já validado (AD-22), dirigida pelo dicionário de rótulos da fase 1 (ND-49) | Planilha de endereços e telefones (P1) é a base (RF-1101, RN-04); o CID é descartado e só contado (ND-45) | Ficha ilegível, com rótulo desconhecido ou repetido |
| 2 | Complemento pela planilha de entradas (P4), pelo prontuário (RF-1102, DD-114) | Preenche só o que falta na ficha (início, CPF, CNS, CEP) e confere o resto; a P1 prevalece | Nunca: divergência, ficha sem entrada e entrada fora da base viram aviso ou contagem |
| 3 | Conferência com a planilha de eventos (P3, RF-1103, DD-114) | Paciente da base com evento de saída registrado, casado pelo nome, é cadastro desatualizado | Sempre: a recepção decide se importa ou não; a carga não registra evento por conta própria |
| 4 | Conversão do IBGE de 6 para 7 dígitos (RF-1104) | Por consulta à tabela (DD-53) | Código sem correspondência; campo fica vazio |
| 5 | Validação dos campos | CPF e CNS pelo dígito (DEC-58); CEP pelo formato (DD-68) | Valor inválido; campo fica vazio e vira pendência |
| 6 | Mínimo do cadastro (P-03) | Nome, data de início e prontuário | Faltando qualquer um: o paciente não é importado; a recepção o cadastra pela tela (P-28) |
| 7 | Unicidade | Prontuário, CPF e CNS únicos (INV-07, INV-15) | Repetição: o segundo registro vai às exceções |
| 8 | Criação pelo contrato do MOD-02 (DD-67) | Paciente, período aberto com início da entrada, cobertura, contatos e telefones | — |

Não fazem parte da carga, por decisão já tomada:
- **Histórico de frequência:** o histórico do sistema começa na implantação (RN-05).
- **Alocação:** todo paciente entra "sem alocação", e a enfermagem distribui pela tela de distribuição
  em lote (RF-405, DEC-48).
- **Documentos:** todos entram com o checklist pendente (RF-1107).
- **Sexo e naturalidade:** ausentes nas planilhas; entram como pendência (RF-1108).

### 14.2 Fechamento da contagem (RNF-103)

O comando termina com a conta: **linhas na origem = pacientes importados + linhas em exceção**, por
planilha. Se a conta não fechar, a simulação falha. Zero exceções não prova carga correta; por isso a
conferência amostral é obrigatória (§3.2.11 da ERS).

### 14.3 Conferência amostral e aceite

1. Depois da efetivação, o sistema sorteia 15 pacientes importados, cerca de 10% da base (P-29). Se a
   conferência encontrar divergência que não seja caso isolado, sorteia mais 15.
2. A recepção abre cada paciente sorteado numa tela lado a lado: à esquerda, a linha original da
   planilha; à direita, o cadastro como ficou. Marca cada campo como conferido ou divergente.
3. Divergência é corrigida no cadastro, pela tela normal, e registrada.
4. Com a amostra conferida e as exceções tratadas — importadas manualmente ou descartadas com motivo
   —, a administração aceita a carga.
5. O aceite apaga a área de trabalho (DD-69) e encerra o MOD-10. Não há segunda carga.

### 14.4 Esquema físico decidido aqui

| **Tabela** | **Colunas principais** | **Restrições** |
|---|---|---|
| `carga_lote` | modo (simulação, efetivação), situação, contagens por planilha, iniciado_em, concluido_em, aceito_em, aceito_por, ativos_confirmados (0009) | Uma efetivação só |
| `carga_linha` | lote_id, planilha, numero_linha, conteudo_cifrado, paciente_id, excecao_codigo, excecao_tratada, avisos e amostra_rodada (0009) | Apagada no aceite (DD-69). Uma linha por ficha da P1, com as linhas da P4 e da P3 ligadas a ela no mesmo cifrado; na simulação, só as fichas com exceção ou aviso, e cada simulação substitui o relatório da anterior |
| `carga_conferencia` | paciente_id, campo, resultado, conferido_por, conferido_em | Apagada no aceite; o resultado resumido fica na auditoria |

### 14.5 Contratos públicos

| **Serviço.método** | **Entrada** | **Saída** | **Erros** |
|---|---|---|---|
| `CargaService.simular` | Contexto (T), pasta das planilhas | contagens por planilha e código de exceção, sem dado pessoal | `AcessoNegado`, `RegraViolada` (contagem não fecha, RNF-103) |
| `CargaService.efetivar` | Contexto (T), pasta das planilhas | idem | `RegraViolada` (já efetivada; contagem não fecha) |
| `CargaService.relatorio` | Contexto (R ou A), `carga.excecoes.ver` | contagens e linhas com exceção ou aviso do último lote, com a ficha original decifrada; auditada | `AcessoNegado` (inclusive o TI, RF-1004) |
| `CargaService.tratar_excecao` | Contexto (R ou A), `carga.conferencia.registrar`, linha, tratamento, motivo (só no descarte), prontuário do cadastro feito pela tela (só na importada à mão, com a tríade conferida, DD-119) | — | `RegraViolada` (sem efetivação, já aceita, linha sem exceção, motivo, paciente não encontrado ou já ligado a outra linha, tríade que não confere ou ficha sem tríade) |
| `CargaService.ficha_para_cadastro` | Contexto (R ou A), `carga.conferencia.registrar`, linha de exceção que se cadastra pelo botão e ainda sem decisão (DD-118) | a ficha lida para o cadastro: dados, início, cobertura, telefones, contatos e os campos vindos da P4; auditada | `RegraViolada` (sem efetivação, já aceita, não cadastrável), `NaoEncontrado` |
| `CargaService.cadastrada_pela_tela` | Contexto (R ou A), `carga.conferencia.registrar`, linha e o paciente recém-cadastrado a partir dela (DD-118) | — | `RegraViolada` (os de `tratar_excecao`, menos a tríade, e não cadastrável) |
| `CargaService.amostra` / `conferencia` / `registrar_conferencia` / `sortear_mais` | Contexto (R ou A), `carga.conferencia.registrar`; linha sorteada, campo, resultado | sorteados com o andamento; a ficha original ao lado do cadastro; —; quantos foram sorteados | `AcessoNegado`, `NaoEncontrado` (linha não sorteada), `RegraViolada` (campo fora da lista; sortear mais sem a amostra conferida ou sem divergência) |
| `CargaService.aceitar` | Contexto (A), número de pacientes em tratamento confirmado pela recepção (DD-114), confirmar a diferença | — | `RegraViolada` (amostra incompleta ou exceção sem tratamento), `ConfirmacaoNecessaria` (o número confirmado não bate com os carregados) |

---

## 15. MOD-11 — Atendimento ao titular

**Agregado:** Requisição de titular — paciente, tipo, canal, data de recebimento, situação (aberta,
atendida, negada), desfecho, data de atendimento e atendente. Prazo derivado (DD-18).

**Tipos (LGPD, art. 18):** confirmação e acesso; correção; informação sobre uso e compartilhamento;
eliminação, anonimização ou bloqueio; outros. Pedido de eliminação de dado sob guarda obrigatória é
respondido com a negativa fundamentada no art. 16, I, e na Lei nº 13.787/2018.

**Atendimento de acesso (RF-1009):** ficha cadastral pelo MOD-02; cópia dos documentos pelo MOD-04;
declaração pelo MOD-05; registro da entrega. Tudo auditado.

**Contratos públicos**

| **Serviço.método** | **Entrada** | **Saída** | **Erros** |
|---|---|---|---|
| `TitularService.registrar` | Contexto (R ou A), paciente, tipo, canal, data de recebimento | id | `AcessoNegado`, `RegraViolada` |
| `TitularService.consultar` | Contexto (R, A ou V), situação | requisições com prazo derivado (DD-18) | `AcessoNegado` |
| `TitularService.atender_acesso` | Contexto (A), requisição | pacote em memória: ficha, cópia dos documentos e declaração | `AcessoNegado`, `RegraViolada` |
| `TitularService.concluir` / `negar` | Contexto (A), requisição, desfecho | — | `AcessoNegado`, `RegraViolada` (negativa sem fundamento) |
| `TitularService.ver` | Contexto (R, A ou V), requisição | requisição com prazo derivado | `AcessoNegado`, `NaoEncontrado` |

Implementa `FontePendencia` para a pendência 10 (`pedido_titular`), alta e urgência a 3 dias do prazo.

**Detalhes da construção.** Canal de recebimento em lista fechada (presencial, telefone, e-mail, carta, outro) e
forma de entrega da cópia também (em mãos ao titular, a representante, por e-mail, pelo correio), sem nome de
quem recebeu: a entrega vai à trilha com a forma e o número de páginas (`titular.copia.gerar`). O atendimento de
acesso só vale para pedido aberto de confirmação e acesso e não encerra o pedido; concluir ou negar é à parte,
com o desfecho (de 10 a 2.000 caracteres) gravado e auditado. A negativa de eliminação de dado sob guarda tem o
fundamento pronto na tela (art. 16, I, e Lei nº 13.787/2018). A data de recebimento é gravada ao meio-dia local
dessa data, para a data local nunca mudar; data no futuro é recusada. A consulta da lista registra na trilha só
a quantidade, como a busca de pacientes (DD-10).

---

## 16. A elaborar

1. ~~Contratos restantes entre módulos~~ — feito (§3.4, §3.11, §3.12, §12.1, §13.3, §14.5, §15).
2. ~~Esquema físico completo~~ — feito (§12.4).
3. ~~Protótipos~~ — feitos (tela inicial com o ciclo das sessões, DD-76). O comportamento em JavaScript e os testes com jsdom do pacote do protótipo servem só à validação; na construção, o CSS é gerado pelo executável standalone do Tailwind, sem Node (AD-05), e o comportamento é testado pelo Playwright: início com preparação do turno, frequência e confirmação, novo cadastro e pendências, com dados fictícios, em validação com a recepcionista. Versão em HTML com Tailwind v4, sem código inline (DD-09), com os tokens de cor e tipografia em `src/sar.css` e 28 testes de comportamento — base do guia de componentes e dos modelos Jinja2.
4. ~~Guia de componentes~~ — feito: `componentes.html` no pacote do protótipo, com cores (contraste medido, todos os pares acima de 4,5:1), tipografia, medidas, componentes com seus estados e as regras de construção.
5. ~~Protocolo do agente de captura e limites de processamento~~ — feitos a partir do teste do R-34 (§8.5, §10.1, DD-77 a DD-80); o agente deu lugar à digitalização pela rede (DD-122).
6. ~~Plano de testes~~ — feito: documento PT_recepcao, com estratégia por nível e técnica, casos por área de risco, corpus hostil, desempenho, recuperação, acessibilidade, homologação e rastreabilidade verificada por máquina (`verificar_rastreabilidade.py`).

---

## 17. Pontos a validar com a clínica

| **ID** | **Ponto** | **Proposta** |
|---|---|---|
| P-01 | A administração pode aprovar a própria solicitação? | **Resolvido: confirmação automática.** Quando o solicitante é da administração, a operação executa direto, sem passar pela fila, registrando o mesmo usuário como autor e autorizador (§5.3) — DEC-60 |
| P-02 | Uma sessão ativa por usuário? | **Resolvido: sim.** Novo login encerra a sessão anterior, com aviso. Dificulta o compartilhamento de senha (§5.1, DD-19) — DEC-63 |
| P-03 | Mínimo para salvar um cadastro | **Resolvido.** Nome, data de início do tratamento e número de prontuário. Com o mínimo, o usuário escolhe salvar o paciente, que entra em tratamento com pendências, ou salvar como rascunho. Sem o mínimo, só é possível salvar como rascunho (§6.2, §6.6) — DEC-57 |
| P-04 | CPF já cadastrado em outro paciente | **Resolvido:** CPF e CNS repetidos bloqueiam, informando o paciente que já usa o número, como no prontuário (§6.2, §6.4) — DEC-59 |
| P-05 | INV-01 e o comprovante do óbito | **Resolvido (DD-21).** A invariante vale para fatos datados — presença, alocação, troca, evento e período. A captura de documento após o óbito é permitida, pois a certidão chega depois por natureza (DEC-50). O critério do UC-07 que cita "documento" passa a ter essa leitura — DEC-62 |
| P-06 | Anulação de cadastro criado por engano | **Resolvido:** na aprovação da administração, tudo o que está vinculado é descartado automaticamente, sem preparo manual e sem transferência; a duplicata é barrada na origem por prontuário e CPF únicos (§6.9) — DEC-61 |
| P-07 | Telefone com duas chaves estrangeiras | **Resolvido:** DD-06 confirmada |
| P-08 | Trocas e extras planejadas depois da data de um evento de encerramento | **Resolvido (DD-31) — DEC-65.** Cancelamento automático na mesma transação do evento, com registro. O impedimento por presença só ocorre quando o evento é registrado com **data retroativa**: por exemplo, o óbito ocorrido na terça é informado na sexta, e na quarta o paciente constou como presente numa sessão confirmada (o padrão "todos presentes" não foi desmarcado). A tela lista essas presenças e já oferece a solicitação de autorização para corrigi-las (RF-1008); corrigidas, o evento é registrado |
| P-09 | O dia do evento de encerramento conta como sessão prevista? | **Resolvido: sim (§7.5).** A INV-01 proíbe registro **depois** da data, e o paciente pode ter dialisado no próprio dia da alta ou da transferência |
| P-10 | Na sessão de origem de uma troca pontual, o paciente aparece? | **Resolvido: sim (§7.2).** já marcado como ausente e identificado como troca. Se comparecer mesmo assim, a recepção desmarca |
| P-11 | Troca pontual pode cruzar a virada do mês? | **Resolvido: não (§7.1, §7.7).** origem e destino no mesmo mês, coerente com a fronteira real do mês (modelo §7.14). Troca entre meses é registrada como ausência num mês e extra planejada no outro |
| P-12 | Sessão que não aconteceu, por fechamento excepcional da clínica | **Resolvido (§7.3) — DEC-66.** Confirmação como "não realizada", só pela administração, com motivo. A sessão sai das previstas e não gera ausências |
| P-13 | Na preparação, a recepção pode marcar ausência já avisada pelo paciente? | **Resolvido: sim (§7.3, §7.7).** quando o paciente avisa antes. A marcação fica como exceção e só vale na confirmação, como qualquer outra (DD-24) |
| P-14 | Horário dos turnos e janela de disponibilidade | **Resolvido (§7.1).** Turno 1: 06:00–10:00; turno 2: 11:00–15:00; turno 3: 16:00–20:00. A janela do RNF-501 passa à P-15 |
| P-15 | Janela de disponibilidade do RNF-501 e momento da confirmação | **Resolvido (DD-32) — DEC-67 e DEC-68.** Confirmação liberada na última hora de cada turno; janela de 05:00 às 20:00, de segunda a sábado. Às 05:00 o sistema já mostra a preparação do turno 1, sem precisar de alguém olhando |
| P-16 | Catálogo fechado de tipos de documento (DEC-41) | **Resolvido:** catálogo da §8.2, famílias cadastro e prontuário, 20 anos de retenção para as duas, contados como na DD-01 |
| P-17 | Quem pode baixar documento | **Resolvido (§4.4, §8.6).** Só a administração. Recepção e visualizador veem dentro da aplicação; o download só é necessário para a cópia ao titular e para demanda legal |
| P-18 | Guarda dos campos candidatos da extração até a conferência | **Resolvido (DD-40, §8.7).** Web e worker são processos distintos, então os campos lidos precisam esperar a conferência em algum lugar. Proposta: gravados cifrados na própria ingestão e apagados ao concluir, rejeitar ou expirar (no máximo 24 h). Só os campos do tipo, nunca o texto integral (SEG-31) |
| P-19 | Documento com detecção no rescan ou hash divergente | **Resolvido (§8.6).** Bloqueado para exibição até revisão; aviso ao TI (só identificadores) e à administração; desbloqueio por autorização da administração |
| P-20 | Quais relatórios a recepção vê | **Resolvido (§4.5).** A ERS dá à administração "relatórios completos" e à enfermagem os operacionais (DEC-55). Proposta: recepção vê os operacionais (frequência, balanço, prévia, ocupação) e os aniversariantes; os gerenciais (entradas, cidade, eventos, convênio, faixa etária, sexo) ficam com administração e visualizador |
| P-21 | Onde aparece a marca de mês alterado (RF-915) | **Resolvido (§9.4) — DEC-69.** O RF-915 diz "em todo relatório daquele período". A alteração só muda números de frequência; a marca em "pacientes por sexo" confundiria. Proposta: nos relatórios de frequência (mensal, balanço, recorte livre) que incluam o mês |
| P-22 | Quem edita os modelos dos documentos (RNF-703) | **Resolvido (§4.5, §9.2).** A administração, enviando o modelo .docx, que é dona do conteúdo, com auditoria de cada alteração. O TI não edita texto de documento |
| P-23 | Quem cadastra estabelecimento referenciador (CNES) | **Superado — DEC-73:** a clínica decidiu retirar do sistema o registro da instituição que encaminhou o paciente |
| P-24 | Novas linhas na matriz de pendências | **Resolvido — DEC-70.** As linhas 14 a 19 da §11.1 decorrem de requisitos e decisões já aprovados (SEG-12, SEG-15, SEG-21, RNF-621, R-38, DD-04), mas a matriz da ERS §3.2.13 é fechada. Proposta: incluí-las na ERS antes da assinatura, como DEC-70 |
| P-25 | Pendências de cadastro e de checklist para paciente que saiu do tratamento | **Resolvido — DEC-71.** Só para paciente em tratamento. Depois de alta, óbito ou transferência, completar cadastro não muda a operação e só gera ruído. A pendência do evento continua |
| P-26 | Rotinas pesadas aos domingos | **Resolvido (DD-64, §13.1):** de madrugada, a partir das 02:00, com 10 minutos entre as chamadas; semanais e mensais aos domingos. A clínica não opera aos domingos (RNF-501, segunda a sábado). Rescan, conferência de hash e expurgo rodam no domingo de madrugada, sem competir com nada |
| P-27 | Âncora mensal como pendência da administração | **Resolvido — DEC-72.** Já prevista no DAS (A.2), mas ausente da matriz da ERS. Proposta: incluí-la na matriz, como DEC-72 |
| P-28 | Linha sem o mínimo do cadastro (nome, início e prontuário) | **Resolvido (§14.1).** Não é importada; vai às exceções, e a recepção cadastra pela tela, onde o rascunho ajuda. Coerente com a P-03 |
| P-29 | Tamanho da amostra da conferência | **Resolvido (§14.3).** 15 pacientes sorteados, cerca de 10% da base, com todos os campos conferidos. Se a amostra tiver divergência que não seja caso isolado, sorteiam-se mais 15 |
