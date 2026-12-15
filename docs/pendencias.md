# Pendências do SAR

Lugar único das pendências abertas do projeto (antes, o §7 de `transicao-macroentrega-IV.md`). Cada item sai daqui
quando for resolvido, com a referência de onde ficou registrado (DD, DEC, commit ou ata). Atualizado em 15/12/2026.

## Da clínica

- Assinatura da ERS, com o `.docx` gerado em 06/10/2026.
- Validação das telas com a recepcionista (início com o ciclo da sessão, cadastro, pendências), já no sistema da
  otimização da interface (DD-127 a DD-142), e não nos protótipos de antes dela.
- Compra do servidor dedicado; enquanto isso, montagem do notebook provisório (DAS §7.6).
- Medir o desempenho atual do SCE antes de qualquer implantação (RNF-302).
- Ficha de cadastro em papel revisada, com a frase informativa da DEC-46.
- AP-07: aprovação em bloco dos refinamentos da Fase 2.

## Jurídicas

- Bloqueiam o go-live: PJ-05 (aviso de privacidade completo e roteiro do canal do titular) e PJ-06
  (termo de ciência de uso).
- Abertas, sem bloquear: PJ-01, PJ-02, PJ-03, PJ-07, PJ-08.

## Pedido em análise, fora do escopo até decisão

- Na reunião de aprovação das telas, a gestão pediu um **perfil Médico** (lista de pacientes, ficha só
  para leitura, relatórios) com um **resumo clínico** em texto livre, visível só para médicos e
  administração. A médica responsável sinalizou discordância, e uma nova reunião vai decidir.
- Enquanto não houver decisão, **nada disso entra na construção**. A ERS continua dizendo que o sistema
  não é prontuário eletrônico.
- Se for aprovado, entra como mudança controlada: escopo da ERS (§1.2), sexto perfil, módulo isolado
  (MOD-12) com texto cifrado, versões sem exclusão, auditoria de toda leitura, guarda de 20 anos,
  prontuário oficial continuando em papel, e acesso da administração condicionado a parecer jurídico
  (PJ-09) e termo de sigilo. O desenho atual comporta essa adição sem retrabalho: perfil novo é uma
  migração e uma linha na matriz; o módulo novo não toca os existentes.

## Da carga inicial (para a homologação)

- Confirmar com a recepção, no dia, o número de pacientes em tratamento contado na escala (R-16 da fase 1): ele é
  informado no aceite.
- A P4 da clínica é `.xls`: salvá-la como `.xlsx` antes. O arranjo da P3 (blocos por ano, coluna do nome) foi deduzido
  do perfilamento, sem amostra; confirmar na primeira simulação com a planilha real e ajustar `classificar_linha_p3`
  se preciso.
- Cadastrar os convênios (IPASGO e outros) antes da efetivação, para a cobertura entrar; os não cadastrados viram aviso.

## Rodada planejada em 24/11/2026, no início do Incremento 8

Duas entregas na mesma branch, separadas por commit:

1. **Histórico de saídas.** **Suspenso em 26/11/2026, à espera da gestão.** O histórico de quem passa pelo sistema
   já é guardado: a saída só encerra o período, e cadastro, períodos, eventos, frequência e sessões ficam pela guarda
   do prontuário (ERS §3.4.4), com entradas e eventos por período desde a implantação (RF-902, RF-904, RF-907). Em
   aberto com a gestão está só o histórico **anterior** ao sistema, nas planilhas de eventos (P3) e de entradas (P4):
   trazê-lo, ainda que só como contagem, ou mantê-lo só nas planilhas, já que os prontuários em papel continuam
   guardados no estoque. Também ficaram pensados, sem decisão: o seletor "que saíram / todos" nos relatórios de
   cadastro e uma cópia anônima permanente, só se a estatística tiver de durar além da guarda. A eliminação do cadastro
   ao fim da guarda já existe (DD-120) e os relatórios de cadastro já são por período, com a média de idade (DD-121).
   Sobre o histórico anterior, nada foi decidido nos documentos (sem DD nem emenda). O que ficou pensado, para retomar:
   - **Finalidade:** estatística da clínica, não consulta de pessoa: quantos pacientes já passaram, média de idade e
     faixas etárias. Nos relatórios de cidade, convênio, faixa etária (com uma média de idade nova) e sexo (DD-109),
     um seletor "em tratamento na data (padrão) / que saíram / todos".
   - **Forma pensada:** histórico anônimo e permanente, sem nome, CPF, CNS, prontuário, endereço nem nascimento; só
     idade em anos na entrada e na saída, sexo, município, convênio e tipo de saída. Conta passagens (períodos
     encerrados), não pessoas, com aviso na legenda. A cópia anônima seria gravada na transação do evento de saída,
     corrigida junto com o evento (RF-606) e apagada na anulação do cadastro (DD-89). Exigiria DD-120, emenda à ERS
     (requisitos novos e a guarda em §3.4.4) e uma pendência jurídica nova para confirmar o anonimato.
   - **Em aberto:** guardar entrada e saída só pelo ano ou por mês e ano (numa clínica pequena, a combinação de idade,
     sexo, cidade e data pode identificar alguém); e quando cortar a ligação da linha com o período de tratamento (na
     eliminação do cadastro, por rotina que ainda não existe, ou depois de um prazo fixo).
   - **A P3 não alimenta a estatística** (perfil mascarado de 26/11/2026, sem valores): óbitos com numeração, nome,
     data e local; altas só com nome e data; transferências com nome, data, local e destino; transplantes com nome,
     data e local. Não há nascimento, idade, sexo nem cidade, e a P4 também não tem nascimento nem sexo. Se o
     histórico for adiante, ele começa na implantação, com as saídas registradas no sistema; das saídas antigas, só
     daria a contagem por ano e tipo (cerca de 450 com data aproveitável).

2. **Telas na largura total.** Feita na etapa 2 do Incremento 8 (transição, §5). Ficam com limite, de propósito, as telas de
   entrar e de trocar a senha (cartão estreito no centro, sem o menu). Ainda com limite, à espera de decisão: os
   formulários de acrescentar paciente e de sessão não realizada e o campo de busca no painel do turno, o quadro da
   situação da digitalização e o campo do CEP no endereço.

## Técnicas

- Teste da aplicação do SCE contra o MySQL LTS novo antes da migração (R-35).
- Repetir `verificar_esquema.sh` na imagem do MySQL 9.7 LTS de produção.
- Medir o processamento da ingestão no servidor (alvo de 15 s por página, DDS §8.5).

## Para quando o servidor chegar (homologação, etapa 5 do Incremento 8)

Tudo o que só se faz no servidor real, reunido aqui (08/12/2026):

1. **Instalar** pelo procedimento documentado (RNF-806), com `SAR_SCANNER_REDE` na faixa da rede da recepção, e
   rodar `sar migrar` (até a 0014) e `sar criar-usuarios-banco`.
2. **Executar os 48 roteiros** de `testes/verificacao_manual.md`, seção "Na homologação", trocando o "—" pela
   evidência: desempenho com a base de volume, backup e restauração cronometrados, cópia externa, nobreak, TLS e
   captura de tráfego, rede sem fio isolada, estações, conta de serviço e cronometragem com as usuárias. Só com eles
   a rastreabilidade fica sem lacuna (PT §11).
3. **Caddy:** `Strict-Transport-Security` e sem o cabeçalho `Server` (DD-123); conferir as suítes e versões de TLS.
4. **ZAP de novo** contra o servidor real, sem sessão e com cada perfil (`docs/comandos.md`, seção 6), e os 13 itens
   "Na homologação" de `docs/asvs-nivel2.md` (TLS, HSTS, disco cifrado, relógio sincronizado, servidor endurecido).
5. **Scanner pela rede:** medir a captura em tons de cinza da DCP-L2540DW, no cabo pelo switch, contra os 30 s da
   RNF-208 (DDS §8.5), junto com o processamento da ingestão.
6. **Carga inicial** com as planilhas reais (seção "Da carga inicial").
7. **Ata da homologação**, com os critérios do PT §9.2; o go-live depende ainda da PJ-05 e da PJ-06.

## Resolvidas

**Ajuste da reunião de aprovação já aplicado:** telefones e contatos do cadastro em linhas
alternadas, branco e cinza (componente `lista-zebrada` no guia de componentes).

**Resolvidas no Incremento 5:** logotipo e dados institucionais, cadastrados pela tela "Dados da clínica"; textos
dos documentos, tirados dos formulários em branco da clínica (DEC-76: DOC-05 e DOC-06 fora; DOC-01 em leiaute fixo).
**Resolvida antes:** o CSV de municípios do IBGE (`dados/municipios_ibge.csv`, `scripts/gerar_municipios_ibge.py`).

**Resolvidas na Macroentrega III:** teste do agente de captura (R-34 mitigado; o agente saiu pela DD-122); modelo do
scanner confirmado (Brother DCP-1610NW, depois trocado pela DCP-L2540DW, que digitaliza pela rede); webcam disponível na
estação (USB, 1280×720).
