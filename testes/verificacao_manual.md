# Verificação manual (PT_recepcao §7)

Requisitos verificados por inspeção (I), análise (A) ou demonstração (D), com o roteiro e a evidência.
O `scripts/verificar_rastreabilidade.py` lê esta tabela e conta como verificado só o requisito com a coluna Evidência
preenchida. Com "—", o roteiro está pronto e espera a execução, na homologação (etapa 4B do Incremento 8, 07/12/2026).

Quem executa um roteiro da homologação troca o "—" pela evidência: data, quem fez, o que foi observado e onde está o
registro (ata, captura, planilha de tempos). Divergência do esperado é defeito (PT §10), não evidência.

## Verificados em desenvolvimento

| Requisito | Método | Roteiro | Evidência |
|---|---|---|---|
| DC-01 | I | Conferir que os documentos ficam num módulo próprio, com contrato e permissões próprias, e que o papel continua guardado | MOD-04 com contrato próprio; o contrato "Fora do MOD-04, só sar.modulo_04_documentos.contrato" do import-linter passa no CI (etapa 3); operações `documento.*` na matriz do DDS §4, comparada por `test_matriz.py`; o papel fica no estoque da clínica (DEC-04). Conferido em 07/12/2026 |
| DC-02 | I | Conferir que o esquema não tem campo clínico e que os tipos de documento são lista fechada, sem tipo genérico | Esquema das migrações 0001 a 0012 sem diagnóstico, prescrição, exame ou evolução; `tipo_documento` preenchida só por migração, sem "outros" (`test_catalogo_fixo_de_tipos_e_documento_guardado_com_o_tipo`). Conferido em 07/12/2026 |
| DC-03 | A | Conferir que só o cliente de CEP sai para a internet e que só o CEP vai na consulta | Contrato "Só o cliente de CEP acessa a internet" do import-linter (CI, etapa 3), com a exceção dos scanners da rede local (DEC-79); `test_viacep_responde_e_so_o_cep_sai`. Conferido em 07/12/2026 |
| DC-04 | A | Conferir onde a imagem é lida, reconstruída e extraída | No worker do servidor: `processamento.py`, com leitura e reconstrução em subprocesso (`isolamento.py`) e Tesseract local; nenhum cliente de rede recebe imagem (contratos do import-linter; conversor sem saída, DD-104). Conferido em 07/12/2026 |
| DC-09 | I | Conferir a origem dos modelos .docx | `scripts/gerar_modelos_iniciais.py` cria os cinco modelos do zero com python-docx, sem copiar arquivo, metadado ou imagem do formulário original (DD-103); modelo novo passa pela validação do envio (`validacao.py`). Conferido em 07/12/2026 |
| DC-10 | I | Conferir no esquema que idade, situação do paciente, classificação de presença, pendências e ocupação não são colunas | Esquema das migrações 0001 a 0012: só fatos marcados (presença presente/ausente, situação da carga e do pedido do titular); idade, situação, classificação, pendência e ocupação são calculadas (DAS §6.3). Conferido em 07/12/2026 |
| RF-1203 | I | Conferir que nenhuma tela cria ou altera tipo de documento, família, checklist ou documento exigido por evento | Catálogo preenchido só por migração; o `sar_web` só lê `tipo_documento` (`usuarios_banco.sql`, sem INSERT nem UPDATE); nenhuma rota de edição. Conferido em 07/12/2026 |
| RNF-804 | I | Idem RF-1203, para tipo, família, retenção e participação no checklist | Mesma evidência do RF-1203; retenção derivada do tipo no código (`retencao.py`). Conferido em 07/12/2026 |
| RNF-805 | I | Conferir que as seis escalas são tabela fixa | Tabela `escala` preenchida pela migração 0002; o `sar_web` só lê; nenhuma rota de criação (`test_as_seis_escalas_da_clinica_com_a_nomenclatura_em_uso`). Conferido em 07/12/2026 |
| RN-03 | A | Conferir que a ficha assinada consegue corrigir o sistema depois do fechamento do mês | Correção de presença em mês fechado por autorização, com a marca de mês alterado (RF-915, DD-26), em `test_alteracao_autorizada_em_mes_fechado_grava_a_marca`; a ficha segue como comprovante de faturamento (DEC-31). Conferido em 07/12/2026 |
| RN-07 | A | Conferir que paciente sem escala não entra na lista esperada do turno por omissão | A lista esperada vem só da alocação vigente (DD-27, `test_lista_esperada.py`); "sem alocação" é fato explícito e conta à parte (RF-403, `test_alocar_preserva_as_anteriores_conta_por_escala_e_audita_o_autor`). Conferido em 07/12/2026 |
| RNF-402 | A | Contar os cliques de um turno com 3 ausências | Na tela do turno todos começam presentes; cada ausência é um clique ("Mover para faltantes", ou arrastar) e o turno fecha com "Confirmar sessão": 3 + 1 cliques (DD-76; `test_quadros_com_arraste_clique_e_teclado`). Conferido em 07/12/2026 |
| RNF-407 | I | Revisar cada operação destrutiva | Nenhuma exclusão de paciente pela tela: anulação só por autorização (DEC-42) e eliminação só ao fim da guarda, aprovada pela administração (DD-120); remover evento, descartar e desbloquear documento e decidir autorização passam por autorização ou pela decisão em dois passos (guia de componentes, "Decisão com confirmação"). Conferido em 07/12/2026 |
| RNF-603 | I | Inspecionar as permissões do banco e o alcance do TI | `usuarios_banco.sql` sem privilégio administrativo para `sar_web`, `sar_worker` e `sar_expurgo`, conferido pelo `verificar_esquema.sh` no CI (etapa 7); o TI não alcança operação com dado de paciente (`test_ti_so_alcanca_operacoes_sem_dado_de_paciente`, RF-1004). Conferido em 07/12/2026 |
| RNF-701 | A | Revisão de arquitetura: fronteiras entre módulos; Documentos conhece o paciente só pelo id | 25 contratos do import-linter mantidos no CI (etapa 3); o MOD-04 recebe só o `paciente_id` e lê o cadastro pelo contrato do MOD-02. Conferido em 07/12/2026 |
| RNF-704 | A | Revisão de arquitetura: troca da fonte de CEP | Porta `ProvedorCep` (DD-88), com ViaCEP e BrasilAPI atrás da mesma interface, escolhidas na raiz de composição; `test_falha_do_principal_vai_para_a_brasilapi`. Conferido em 07/12/2026 |
| RNF-705 | A | Relatório de cobertura das regras derivadas | CI local de 07/12/2026: cobertura total 94%; `compensacao.py` 99%, `apuracao.py` 97%, pendências do MOD-03 97%; propriedades com Hypothesis em `test_compensacao_propriedades.py`. Conferido em 07/12/2026 |
| RNF-802 | A | Revisão: a enfermagem entrou sem mudança estrutural | O perfil ENFERMAGEM entrou pela DEC-48 como valor do `Perfil` e coluna da matriz (`matriz.py`), sem tabela nova; `test_cinco_perfis_de_pessoa_mais_o_contexto_de_sistema`. Conferido em 07/12/2026 |
| RNF-902 | A | Conferir que a divergência entre escala e ficha aparece no fechamento | O relatório "Frequência mensal" (DD-107) mostra por paciente as sessões previstas pela escala, as realizadas, as ausências e as extras, para comparar com a ficha assinada; previstas sem presença viram ausência visível. Conferido em 07/12/2026 |
| SEG-25 | A | Revisão periódica dos controles | Primeira revisão: ZAP e ASVS nível 2, de 02 a 07/12/2026 (`docs/zap-desenvolvimento.md`, `docs/asvs-nivel2.md`), com o comando para repetir em `docs/comandos.md`, seção 6. Conferido em 07/12/2026 |

## Na homologação

| Requisito | Método | Roteiro | Evidência |
|---|---|---|---|
| QAS-01 | D | Com 1.200 pacientes sintéticos no servidor, buscar pelo nome em horário de pico; cronometrar 10 buscas. Esperado: menos de 2 s, com desempate por nascimento e nome da mãe | — |
| QAS-02 | D | Lançar 3 ausências entre 24 pacientes e confirmar a sessão. Esperado: até 4 interações e menos de 3 s de resposta | — |
| QAS-04 | D | Restaurar o backup diário numa máquina com os discos preservados, cronometrando. Esperado: no ar em até 4 h, com perda de até 24 h | — |
| QAS-07 | D | Com a base de volume de 20 anos (1.200 pacientes, 25 mil documentos), repetir as medições de RNF-201 e RNF-202. Esperado: dentro dos alvos | — |
| QAS-11 | D | Simular uma estação comprometida: tentar alcançar o repositório e a cópia externa como pasta de rede. Esperado: nenhum dos dois alcançável; a cópia externa desconectada | — |
| QAS-12 | D | De um dispositivo na rede sem fio, tentar conectar ao MySQL e ao servidor. Esperado: conexão recusada e registrada no firewall | — |
| QAS-14 | D | Outra pessoa, só com a documentação de operação e a chave em custódia, restaura o sistema numa máquina limpa. Esperado: sistema e acervo legíveis dentro do RTO | — |
| QAS-15 | D | Restaurar a partir da cópia semanal fora da máquina. Esperado: perda de até 7 dias, reconstituível pelas fichas | — |
| RF-1007 | I | Do lado de fora da rede da clínica, tentar alcançar o SAR; inspecionar o firewall e o roteador. Esperado: nenhuma porta exposta | — |
| DC-05 | I | Inspecionar a instância do MySQL do SAR: sem porta publicada na rede, separada da instância do estoque | — |
| DC-06 | I | Inspecionar o servidor: dedicado, em local fechado, sem uso diário por ninguém | — |
| RNF-201 | D | Base de volume no servidor: cronometrar 10 buscas de paciente. Esperado: menos de 2 s | — |
| RNF-202 | D | Base de volume: abrir 10 cadastros completos. Esperado: menos de 2 s | — |
| RNF-203 | D | Base de volume: gravar 10 cadastros. Esperado: menos de 3 s | — |
| RNF-204 | D | Tela do turno com 30 pacientes: marcar presenças. Esperado: menos de 1 s, sem recarregar a lista | — |
| RNF-205 | D | Confirmar a sessão de turno com 30 pacientes. Esperado: menos de 3 s | — |
| RNF-207 | D | Com 12 meses de dados, emitir o relatório mensal da clínica. Esperado: menos de 15 s | — |
| RNF-209 | A | Projetar o armazenamento de 20 anos pelo tamanho real das páginas digitalizadas (tons de cinza, pela rede) e conferir a cada trimestre. Esperado: menos de 8 GB | — |
| RNF-301 | I | Inspecionar a instalação: MySQL 9.7 LTS (DEC-81) em instância própria, banco e usuários dedicados, separada do estoque e sem porta na rede | — |
| RNF-302 | D | Medir o tempo de resposta do sistema de estoque antes e depois da implantação. Esperado: sem degradação mensurável | — |
| RNF-303 | D | Usar o SAR numa estação idêntica à da recepção (Windows e navegador do parque). Esperado: todas as telas funcionam | — |
| RNF-304 | D | Com o equipamento real: digitalizar documento de várias páginas pelo alimentador da DCP-L2540DW, fotografar com a webcam e conferir a comunicação USB do nobreak | — |
| RNF-401 | D | Conferir lado a lado a ordem dos campos do cadastro com a ficha de papel revisada | — |
| RNF-403 | D | Cronometrar com a recepcionista o cadastro completo (`docs/ROTEIRO_cadastro_cronometrado.md`). Esperado: menos de 5 min | — |
| RNF-404 | D | Cronometrar com a recepcionista a localização de paciente. Esperado: menos de 15 s | — |
| RNF-405 | D | Cronometrar com a recepcionista a emissão de documento. Esperado: menos de 1 min | — |
| RNF-501 | D | Registrar a disponibilidade na janela das 05:00 às 20:00, de segunda a sábado, desde o go-live; manutenção só fora dela | — |
| RNF-502 | D | Conferir que o backup diário e a cópia semanal rodam e que o intervalo entre eles respeita 24 h e 7 dias | — |
| RNF-503 | D | Restauração cronometrada, com evidência registrada. Esperado: até 4 h | — |
| RNF-504 | I | Inspecionar a cópia semanal fora da máquina e fora da sala, com o registro de rodízio | — |
| RNF-505 | D | Teste completo de restauração antes do go-live, datado, e o agendamento do semestral | — |
| RNF-506 | I | Conferir o procedimento manual de contingência aprovado e conhecido pela equipe | — |
| RNF-508 | D | Cortar a energia: o nobreak segura o servidor até o gerador; em bateria crítica, desliga em ordem, com os bancos encerrados antes do sistema | — |
| RNF-614 | D | Tentar conectar ao MySQL do SAR de uma estação e da rede. Esperado: recusado; nenhuma estação tem a credencial; o estoque em instância separada | — |
| RNF-616 | I | Inspecionar as estações: disco cifrado, conta sem administrador, navegador atualizado; depois de consultar documentos, nada em downloads, cache ou temporários | — |
| RNF-617 | D | Inspecionar a mídia da cópia externa e o registro; tentar ler a mídia sem a chave. Esperado: ilegível | — |
| RNF-618 | D | Capturar o tráfego entre estação e servidor. Esperado: só TLS (HTTPS pelo Caddy) | — |
| RNF-619 | D | Da rede sem fio de pacientes e acompanhantes, tentar alcançar o servidor. Esperado: isolada | — |
| RNF-620 | I | Inspecionar a conta de serviço do SAR e as permissões do repositório e do backup; conferir que não há compartilhamento de rede | — |
| RNF-622 | D | No teste de restauração em máquina limpa, recuperar a chave das duas cópias de custódia fora do servidor | — |
| RNF-627 | A | Revisão de código feita em DC-04; falta inspecionar o tráfego de saída do servidor. Esperado: nenhuma imagem ou texto de documento sai | — |
| RNF-706 | D | Uma terceira pessoa executa backup, restauração e implantação só pela documentação | — |
| RNF-801 | D | Com a base sintética de 1.500 pacientes e 25 mil documentos, repetir as medições de tempo e conferir a estabilidade | — |
| RNF-806 | D | Instalar o SAR numa máquina limpa seguindo o procedimento documentado | — |
| RNF-901 | D | Simular a indisponibilidade em horário de turno e operar pelo procedimento manual. Esperado: nenhuma sessão perdida | — |
| SEG-13 | I | Conferir no servidor que cofre e quarentena ficam fora da pasta servida, em diretório montado sem execução; no código, já fora de `sar/web/static` e como arquivo cifrado, não BLOB (DD-34) | — |
| SEG-14 | I | Inspecionar as permissões do diretório do repositório (só a conta de serviço). O usuário de banco é por processo, não por módulo (DD-58) | — |
| SEG-23 | I | Conferir antimalware ativo e monitorado na estação da recepção e nas da gestão | — |
