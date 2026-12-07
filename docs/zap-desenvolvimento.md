# Varredura do ZAP em desenvolvimento

Varredura dinâmica do PT §6.1, feita em desenvolvimento na etapa 4C do Incremento 8 (02 a 07/12/2026), antes da que
o plano pede contra a homologação. A lista do ASVS nível 2 está em `docs/asvs-nivel2.md`.

## Como foi feita

- **Ferramenta:** OWASP ZAP 2.17.1 (`ghcr.io/zaproxy/zaproxy:stable`), em modo básico (`zap-baseline.py`): o robô
  navega por 3 minutos e a varredura passiva analisa as respostas, sem atacar.
- **Alvo:** o SAR montado como nos testes de sistema, sobre o banco `sar_teste`, com pacientes fictícios da fábrica,
  escutando só em 127.0.0.1 e alcançado pelo Docker em `host.docker.internal`. Servidor de teste do Werkzeug, não o
  Waitress de produção.
- **Sessões:** uma varredura sem sessão e uma por perfil (recepção, administração, TI, enfermagem e visualizador), com
  o cookie da sessão posto em toda requisição. O robô não envia formulários, para não sair da sessão nem gravar dado.
- **Comando** para repetir na homologação: `docs/comandos.md`, seção 6.

## Resultado

Nenhum alerta de risco alto ou médio, em nenhum perfil. URLs visitadas: 14 sem sessão, 154 pela recepção, 206 pela
administração, 85 pelo TI, 60 pela enfermagem e 60 pelo visualizador.

| **Alerta (id)** | **Risco** | **Situação** |
|---|---|---|
| Permissions Policy Header Not Set (10063) | Baixo | **Corrigido** (DD-123): `Permissions-Policy` em toda resposta, só com a câmera na própria origem |
| Cross-Origin-Embedder/Opener/Resource-Policy Missing (90004) | Baixo | **Corrigido** (DD-123): os três cabeçalhos em toda resposta, mais `X-Frame-Options: DENY` |
| Server Leaks Version Information (10036) | Baixo | **Corrigido na produção** (DD-123): o Waitress sobe sem o cabeçalho `Server`. A varredura mostra `Werkzeug/3.1.9 Python/3.14.7` porque usou o servidor de teste. O Caddy manda `Server: Caddy` e deve tirá-lo na homologação |
| Absence of Anti-CSRF Tokens (10202) | Baixo | **Aceito por desenho** (DD-84): o SAR não usa token de formulário; a proteção é o cookie `SameSite=Strict` e a conferência do `Origin` em todo POST, testadas em `test_acesso_web.py` |
| User Controllable HTML Element Attribute (10031) | Informativo | **Sem risco:** são as datas, o mês e os filtros dos relatórios e da trilha, e o login na tela de entrada, que voltam no `value` do próprio campo com o escape automático do Jinja2. O campo `senha` apareceu só porque o ZAP mandou o mesmo texto nos dois campos; um teste agora garante que a senha digitada nunca volta na página |
| Information Disclosure – Suspicious Comments (10027) | Informativo | **Falso positivo:** a palavra "todo" ("para todo campo de data") num comentário do `calendario.js` |
| Non-Storable Content (10049) | Informativo | **Intencional:** `Cache-Control: no-store` em toda resposta, para nenhuma tela com dado ficar na estação (RNF-616) |
| Modern Web Application (10109) | Informativo | Só avisa que a página usa JavaScript |

## Na homologação

- Repetir a varredura contra o servidor real, pelo Caddy, com HTTPS.
- Conferir no Caddy o `Strict-Transport-Security` e a retirada do cabeçalho `Server` (DD-123), e as suítes e versões
  de TLS (ASVS V9.1).
