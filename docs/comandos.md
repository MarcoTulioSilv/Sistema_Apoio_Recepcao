# Comandos do SAR

Todo comando que se precisa saber para instalar, rodar, testar e manter o SAR em desenvolvimento.
**Este é o lugar único dos comandos:** quando um comando novo surgir ou mudar, ele é atualizado aqui.

Os exemplos usam o **PowerShell**, o terminal padrão do Windows e do VS Code. Onde o **Git Bash** é
diferente, a versão dele vem logo abaixo. Na maioria dos comandos (`sar`, `pytest`, `docker`), a sintaxe é a
mesma nos dois.

---

## 1. Antes de qualquer comando: preparar o terminal

Abra o terminal no VS Code (**Ctrl+'**) e rode:

```powershell
cd $HOME\Desktop\CC\SAR_Centro_uronefrologia
.\.venv\Scripts\Activate.ps1                 # o prompt passa a mostrar (.venv)
```

```bash
# Git Bash
cd ~/Desktop/CC/SAR_Centro_uronefrologia
source .venv/Scripts/activate
```

Depois, as variáveis de ambiente. **Elas valem só para aquele terminal:** num terminal novo, defina de novo.

```powershell
$env:SAR_SEGREDOS = "$PWD\segredos"          # onde estão as senhas e a chave (segredos/LEIA-ME.md)
$env:SAR_BANCO_PORTA = "3307"                # o MySQL do docker-compose escuta nessa porta
$env:SAR_AMBIENTE = "desenvolvimento"        # sem isso, o SAR se comporta como produção (DD-85)
$env:SAR_TESSERACT = "C:\Program Files\Tesseract-OCR\tesseract.exe"   # leitura dos campos dos documentos (opcional)
$env:WEASYPRINT_DLL_DIRECTORIES = "C:\msys64\ucrt64\bin"               # Pango do MSYS2, para os PDFs (seção 2)
```

```bash
# Git Bash
export SAR_SEGREDOS="$PWD/segredos" SAR_BANCO_PORTA=3307 SAR_AMBIENTE=desenvolvimento
export WEASYPRINT_DLL_DIRECTORIES="C:\msys64\ucrt64\bin"
```

> Erro `'export' não é reconhecido`: você está no PowerShell usando a sintaxe do Git Bash. Use `$env:`.

### Variáveis de ambiente

| Variável | Para que serve | Valor em desenvolvimento |
|---|---|---|
| `SAR_SEGREDOS` | Pasta dos segredos (senhas do banco, chave mestra) | `<projeto>\segredos` |
| `SAR_BANCO_PORTA` | Porta do MySQL | `3307` |
| `SAR_BANCO_NOME` | Banco usado: `sar` (aplicação) ou `sar_teste` (testes) | `sar` (padrão); os testes usam `sar_teste` sozinhos |
| `SAR_BANCO_HOST` | Servidor do MySQL | `127.0.0.1` (padrão) |
| `SAR_AMBIENTE` | `desenvolvimento` ou `producao` | `desenvolvimento`; sem ela, vale produção |
| `SAR_ORIGEM` | Endereço exato da página do SAR (DD-80, DD-84) | `http://127.0.0.1:8080` (padrão em desenvolvimento) |
| `SAR_SUPERUSUARIOS` | Logins que trocam de perfil pelo cabeçalho (DD-85) | o seu login; só em desenvolvimento |
| `SAR_WEB_PORTA` | Porta da aplicação | `8080` (padrão) |
| `SAR_PROXIES` | Proxies confiáveis na frente (Caddy) | `0` em desenvolvimento; `1` no servidor |
| `SAR_SCANNER_REDE` | Faixa da rede da recepção onde o servidor procura e aciona os scanners (DD-122), IPv4 privada de /24 a /32; vazia, a digitalização pela rede fica desligada | `192.168.0.0/24` na rede da clínica; em casa, a faixa da sua rede |
| `SAR_COFRE` / `SAR_QUARENTENA` | Pastas do cofre de documentos (vai para o backup) e da quarentena (fora do backup, SEG-29); obrigatórias em produção | `armazenamento\cofre` e `armazenamento\quarentena` no projeto (padrão em desenvolvimento) |
| `SAR_CLAMAV_HOST` / `SAR_CLAMAV_PORTA` | Onde o clamd escuta (SEG-09) | `127.0.0.1` e `3310` (padrão, o do compose) |
| `SAR_CONVERSOR` | Endereço do conversor .docx → PDF (Gotenberg, DD-104) | `http://127.0.0.1:3000` (padrão, a ponte do compose) |
| `WEASYPRINT_DLL_DIRECTORIES` | Pasta das bibliotecas do Pango no Windows, para o WeasyPrint gerar os PDFs de relatório e de leiaute fixo | `C:\msys64\ucrt64\bin` |
| `SAR_CAPTURAS` | Pasta onde o teste de sistema das telas do Incremento 5 guarda as capturas (seção 6) | só quando for revisar o leiaute |
| `SAR_EXIGIR_CONVERSOR` | `1` faz os testes do conversor falharem, em vez de pular, sem ele no ar (como no CI) | só no CI |
| `SAR_TESSERACT` | Executável do Tesseract, se não estiver no PATH; sem Tesseract, a extração fica desligada e a conferência é manual (RNF-702) | `C:\Program Files\Tesseract-OCR\tesseract.exe` |
| `SAR_EXIGIR_FERRAMENTAS` | `1` faz os testes do Tesseract e do veraPDF falharem, em vez de pular, se a ferramenta faltar (como no CI) | só no CI |
| `SAR_VERAPDF` | Executável do veraPDF, se não estiver no PATH; sem ele, o teste de PDF/A é pulado (o CI roda) | `$env:LOCALAPPDATA\verapdf\verapdf.bat` (onde a seção 2 instala) |

---

## 2. Primeira vez numa máquina

Pré-requisitos: Python 3.14 (`winget install Python.Python.3.14`), Docker Desktop e Git.

```powershell
cd $HOME\Desktop\CC\SAR_Centro_uronefrologia
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"                      # dependências do projeto e das ferramentas
playwright install chromium                  # navegador dos testes de sistema
python scripts\criar_segredos_dev.py         # gera segredos\ (fora do git); não sobrescreve
docker compose up -d --wait mysql            # sobe o MySQL 9.7.2; na primeira vez cria sar e sar_teste
docker compose up -d --wait clamav           # antimalware; na primeira vez baixa as assinaturas (alguns minutos)
docker compose up -d --wait conversor conversor-ponte   # conversor .docx → PDF da emissão, sem saída para fora
```

Pango para o WeasyPrint (PDF dos relatórios e dos documentos de leiaute fixo), uma vez. No Linux (Debian e Ubuntu),
pelos pacotes `libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0`: sem a HarfBuzz-Subset, o WeasyPrint avisa ao
ser importado, e os testes, que tratam aviso como erro, nem chegam a rodar. No Windows, pelo MSYS2, que já a traz:

```powershell
winget install --id MSYS2.MSYS2 --exact      # instala em C:\msys64
C:\msys64\usr\bin\bash.exe -lc "pacman -S --noconfirm mingw-w64-ucrt-x86_64-pango"
$env:WEASYPRINT_DLL_DIRECTORIES = "C:\msys64\ucrt64\bin"
python -c "import weasyprint; print(weasyprint.__version__)"   # deve mostrar 70.0
```

Defina as variáveis da seção 1 e prepare os dois bancos (o da aplicação e o dos testes):

```powershell
sar migrar                                   # banco sar: todas as migrações
sar criar-usuarios-banco                     # usuários sar_web, sar_worker e sar_expurgo (DD-58)

$env:SAR_BANCO_NOME = "sar_teste"
sar migrar
sar criar-usuarios-banco
Remove-Item Env:SAR_BANCO_NOME               # volta ao banco sar
```

Executável do Tailwind (sem Node, AD-05), uma vez, na pasta `bin\` (fora do git):

```powershell
New-Item -ItemType Directory -Force bin | Out-Null
Invoke-WebRequest -Uri "https://github.com/tailwindlabs/tailwindcss/releases/download/v4.3.3/tailwindcss-windows-x64.exe" -OutFile bin\tailwindcss.exe
```

Por fim, o seu usuário de desenvolvimento (seção 5) e o CSS (seção 7).

### Ferramentas do MOD-04 (opcionais na máquina de desenvolvimento)

Sem elas, a aplicação funciona: a conferência fica manual e o teste de PDF/A é pulado. O CI tem as duas.

```powershell
winget install --id UB-Mannheim.TesseractOCR --exact     # leitura dos campos (DD-40)
# português: baixe tessdata_fast 4.1.0 e copie para a pasta do Tesseract (pede administrador)
Invoke-WebRequest -Uri "https://github.com/tesseract-ocr/tessdata_fast/raw/4.1.0/por.traineddata" -OutFile "$env:TEMP\por.traineddata"
Start-Process powershell -Verb RunAs -Wait -ArgumentList "-Command","Copy-Item '$env:TEMP\por.traineddata' 'C:\Program Files\Tesseract-OCR\tessdata\'"
& "C:\Program Files\Tesseract-OCR\tesseract.exe" --list-langs                  # deve listar por
```

veraPDF 1.30.3 (precisa de Java; valida o PDF/A, CT-DOC-03): baixe
`https://software.verapdf.org/releases/1.30/verapdf-greenfield-1.30.3-installer.zip`, descompacte e instale com o
arquivo automático do CI, trocando o caminho de `/opt/verapdf` para a sua pasta `AppData\Local\verapdf`:

```powershell
java -jar verapdf-greenfield-1.30.3\verapdf-izpack-installer-1.30.3.jar auto-install.xml
$env:SAR_VERAPDF = "$env:LOCALAPPDATA\verapdf\verapdf.bat"
```

---

## 3. Dia a dia: rodar a aplicação

```powershell
docker compose up -d --wait mysql clamav conversor conversor-ponte   # banco, antimalware e conversor (Docker Desktop aberto)
$env:SAR_SUPERUSUARIOS = "seu.login"         # o login exato que o criar-superusuario mostrou; vários: "a,b"
python -m sar.wsgi
```

- Abra **http://127.0.0.1:8080** no navegador. Use exatamente esse endereço: com `localhost:8080`, a
  proteção contra requisição forjada (DD-84) recusa os formulários.
- O terminal fica mostrando os logs em JSON. **Ctrl+C** para o servidor.
- O superusuário escolhe o perfil no seletor "Agir como (desenvolvimento)", no cabeçalho.

Os documentos digitalizados só chegam à conferência com o worker rodando, num **segundo terminal** preparado
como na seção 1 (DD-63). O mesmo processo sobe o agendador dos jobs da §13.1 do DDS (expiração da quarentena, descarte
de rascunhos, verificação da cadeia, ocupação de disco, rotinas da madrugada); o que perdeu o horário roda na partida:

```powershell
sar worker                                   # fila de ingestão a cada 2 s e agendador; Ctrl+C para parar
```

Jobs (DDS §13). A execução manual é do TI, no servidor (DD-112); só os jobs com "Sim" na coluna de execução manual:

```powershell
sar job listar                               # último sucesso e atraso de cada job; sai com 1 se algum atrasou
sar job executar ocupacao_disco              # roda agora, com a trava e o registro do agendador (auditado)
sar job executar hash_acervo --minutos 30    # rotinas do acervo: param no tempo e a próxima continua do cursor
sar job executar eliminacao_cadastros        # elimina agora os cadastros que a administração já aprovou (DD-120)
sar job registrar backup --resultado sucesso --inicio 2026-11-10T02:20:00-03:00 --fim 2026-11-10T02:41:00-03:00
```

O `sar job registrar` é o que os scripts do servidor chamam ao terminar (DD-62); à mão, só para testar a pendência 17.
Em desenvolvimento, a ocupação de disco mede a pasta `armazenamento\`; para medir outras, liste-as em
`$env:SAR_DISCOS_MONITORADOS` separadas por `;` (no Git Bash e no Linux, por `:`).

Em desenvolvimento, o cofre e a quarentena ficam em `armazenamento\` no projeto, fora do Git.

Rotinas do acervo de documentos à mão, com a lista dos documentos bloqueados na saída (para investigar). O agendador
já roda as três de madrugada, com registro; estes comandos não entram no registro dos jobs:

```powershell
sar documentos-revarrer                      # revarredura antimalware (SEG-22); detecção bloqueia o documento
sar documentos-hash                          # confere o hash de cada documento; divergência bloqueia
sar documentos-hash --minutos 30             # para em 30 min e mostra o --depois-de para continuar
sar documentos-orfaos                        # remove do cofre arquivo sem documento, com mais de 1 h
```

Parar e voltar o banco:

```powershell
docker compose stop mysql                    # para; os dados ficam no volume
docker compose up -d --wait mysql            # sobe de novo
```

### Backup no servidor (DD-62, DAS §7.4)

O backup roda pelo agendamento do sistema operacional (systemd), não pelo worker, e registra cada execução no SAR.
Só no servidor Linux (Ubuntu Server, AD-24), como root, com o restic instalado (`apt install restic`):

```bash
install -d -m 700 /etc/sar
install -m 600 scripts/servidor/backup.env.exemplo /etc/sar/backup.env   # depois, ajustar os caminhos
install -m 600 /dev/null /etc/sar/restic.senha                           # colar a senha do restic (custódia dupla)
restic -r /mnt/backup/sar-restic --password-file /etc/sar/restic.senha init   # uma vez
install -m 644 scripts/servidor/sar-backup.service scripts/servidor/sar-backup.timer /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now sar-backup.timer
systemctl start sar-backup.service           # um backup agora, para conferir
journalctl -u sar-backup.service -n 50       # saída do último backup
systemctl list-timers sar-backup.timer       # próximo horário
```

Cópia semanal para o pen drive da vez, à mão, com o pen drive montado; depois, desmontar e levar para fora da sala:

```bash
set -a; . /etc/sar/backup.env; set +a
/opt/sar/scripts/servidor/sar-copia-pendrive.sh /media/pendrive-a
umount /media/pendrive-a
```

---

## 4. Banco

```powershell
sar migrar                                   # aplica as migrações até a última
sar zerar-desenvolvimento --confirmo         # apaga os dados de uso e mantém estrutura, dados fixos e usuários
sar reverter base; sar migrar                # desfaz e refaz a estrutura: só com o banco SEM dados
sar verificar-cadeia                         # confere a trilha de auditoria, como o job diário (§13.1)
```

**Para recomeçar no desenvolvimento** (por exemplo, repetir a carga), use `sar zerar-desenvolvimento --confirmo` com
`$env:SAR_AMBIENTE = "desenvolvimento"`. Ele apaga pacientes, documentos, cargas, sessões e a trilha (que recomeça
vazia), esvazia o cofre e a quarentena de desenvolvimento e mantém a estrutura, os municípios, as escalas, as faixas
etárias, os tipos de documento e os usuários. Com `--sem-usuarios`, apaga também os usuários. Fora do desenvolvimento,
é recusado.

**`sar reverter` recusa banco com dados.** Com pacientes, a reversão da 0002 parava no meio (eles apontam para os
municípios), mas o MySQL não desfaz o que as reversões anteriores já tinham feito na estrutura: colunas sumiam sem a
versão acompanhar, e o `sar migrar` seguinte não as recriava. Agora ele recusa antes de começar. Para a estrutura do
zero, recrie o banco (perde tudo, inclusive os usuários):

```powershell
docker compose exec -T mysql bash -c 'mysql -uroot -p"$(cat /run/secrets/mysql_root)" -e "DROP DATABASE sar; CREATE DATABASE sar CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;"'
sar migrar
sar criar-usuarios-banco
sar criar-superusuario --nome "Seu Nome" --login seu.login      # seção 5
```

Para agir no banco de testes, defina `$env:SAR_BANCO_NOME = "sar_teste"` antes (e remova depois com
`Remove-Item Env:SAR_BANCO_NOME`).

Verificação das invariantes, dos privilégios e dos logs do servidor (`verificar_esquema.sh`, 36 itens).
Roda dentro do contêiner e **insere e apaga dados**: só no banco de testes. O comando é o mesmo no
PowerShell e no Git Bash:

```powershell
docker compose exec -T mysql bash -c 'BANCO=sar_teste ADMIN="-uroot -p$(cat /run/secrets/mysql_root)" WEB_SENHA=$(cat /run/secrets/sar_web) WORKER_SENHA=$(cat /run/secrets/sar_worker) EXPURGO_SENHA=$(cat /run/secrets/sar_expurgo) bash /sar/scripts/verificar_esquema.sh'
```

Abrir o cliente do MySQL dentro do contêiner, como root:

```powershell
docker compose exec mysql bash -c 'mysql -uroot -p"$(cat /run/secrets/mysql_root)" sar'
```

---

## 5. Usuários

Superusuário de desenvolvimento (DD-85). Mostra a senha provisória, trocada na primeira entrada:

```powershell
sar criar-superusuario --nome "Seu Nome" --login seu.login     # exige SAR_AMBIENTE=desenvolvimento
```

Primeiro TI da implantação. Só funciona quando não há nenhum TI ativo, e exige confirmar que o termo de
ciência foi assinado (DEC-47). Também é a recuperação se o sistema ficar sem TI:

```powershell
sar criar-usuario-ti --nome "Nome do TI" --login login.ti --termo-assinado
```

Os demais usuários são criados pela tela do TI.

---

## 6. Testes e qualidade

Os testes usam o banco `sar_teste` sozinhos: nunca mexem no banco `sar` da aplicação. Precisam do MySQL no
ar e das variáveis `SAR_SEGREDOS` e `SAR_BANCO_PORTA` (seção 1). Os testes do antimalware usam o ClamAV do
compose e são pulados se ele estiver fora do ar; com `$env:SAR_EXIGIR_CLAMAV = "1"` (como no CI), falham.

```powershell
pytest testes -m "not integracao and not sistema"   # unidade: rápido, sem banco
pytest testes -m integracao                          # com o MySQL
pytest testes -m sistema                             # navegador (Playwright e axe-core)
pytest testes                                        # tudo
pytest testes --cov                                  # tudo, com cobertura (piso de 80%)
pytest testes\modulo_01_acesso -k sessao             # só um módulo, ou só os testes com "sessao" no nome
```

Ciclo rápido, durante o desenvolvimento de uma etapa: unidade de tudo mais todos os testes do módulo mexido
(aqui, o MOD-02). A suíte inteira roda uma vez antes de cada commit, e o pipeline do GitHub roda tudo.

```powershell
pytest testes -m "not integracao and not sistema"; pytest testes\modulo_02_cadastro
```

As mesmas etapas do pipeline do GitHub (PT §8), na ordem:

```powershell
ruff check .; ruff format --check .                  # 1. estilo
mypy sar                                             # 2. tipos
lint-imports                                         # 3. fronteiras entre módulos (25 contratos)
pip-audit --skip-editable                            # 4. dependências com vulnerabilidade
bandit -q -c pyproject.toml -r sar                   # 5. análise estática
python scripts\verificar_rastreabilidade.py --estrito-citacoes   # 11. rastreabilidade com a ERS
```

Lista de componentes (SBOM, ASVS V14.2.5, DD-124) das dependências que vão ao servidor, sem as de desenvolvimento,
em CycloneDX. O CI gera a mesma lista a cada execução, no artefato `relatorios` (`sbom-python.cdx.json`). As imagens
(MySQL, ClamAV, Gotenberg, socat) têm a versão fixada no `compose.yaml`.

```powershell
py -3.14 -m venv "$env:TEMP\sar-sbom"; & "$env:TEMP\sar-sbom\Scripts\python.exe" -m pip install -q .
$env:PIPAPI_PYTHON_LOCATION = "$env:TEMP\sar-sbom\Scripts\python.exe"
pip-audit -f cyclonedx-json -o sbom-python.cdx.json; Remove-Item Env:PIPAPI_PYTHON_LOCATION
Remove-Item -Recurse -Force build, "$env:TEMP\sar-sbom"   # sobras da instalação
```

Corrigir o estilo automaticamente: `ruff format .` e `ruff check --fix .`

Os testes da emissão, dos modelos e dos relatórios usam o conversor do compose e são pulados se ele estiver fora do
ar; com `$env:SAR_EXIGIR_CONVERSOR = "1"` (como no CI), falham.

Capturas das telas do Incremento 5 nas larguras de referência (1900, 1100 e 700), para revisar o leiaute:

```powershell
$env:SAR_CAPTURAS = "$env:TEMP\sar-capturas"; New-Item -ItemType Directory -Force $env:SAR_CAPTURAS | Out-Null
pytest testes\web\test_emissao_sistema.py -m sistema
Remove-Item Env:SAR_CAPTURAS
```

Varredura básica do OWASP ZAP (PT §6.1, antes do go-live), pelo Docker, numa estação da rede da clínica. É passiva: o
robô navega e analisa as respostas, sem atacar nem enviar formulários. Rode uma vez sem sessão e uma por perfil,
trocando `<token>` pelo valor do cookie `__Host-sar_sessao` de uma sessão aberta no navegador com aquele perfil
(F12 → Aplicativo → Cookies). O relatório sai na pasta atual. O resultado de desenvolvimento está em
`docs\zap-desenvolvimento.md`, e a lista do ASVS em `docs\asvs-nivel2.md`.

```powershell
$alvo = "https://<ip-do-servidor>/"                  # a homologação
docker run --rm -v "${PWD}:/zap/wrk:rw" ghcr.io/zaproxy/zaproxy:stable zap-baseline.py -t $alvo -m 3 -I `
  -r zap-sem-sessao.html -z "-config spider.postform=false"
docker run --rm -v "${PWD}:/zap/wrk:rw" ghcr.io/zaproxy/zaproxy:stable zap-baseline.py -t $alvo -m 3 -I `
  -r zap-recepcao.html -z ("-config spider.postform=false -config replacer.full_list(0).description=sessao " +
  "-config replacer.full_list(0).enabled=true -config replacer.full_list(0).matchtype=REQ_HEADER " +
  "-config replacer.full_list(0).matchstr=Cookie -config replacer.full_list(0).regex=false " +
  "-config replacer.full_list(0).replacement=__Host-sar_sessao=<token>")
```

A sessão expira em 10 min sem uso (DD-19): rode cada perfil logo depois de entrar.

---

## 7. Interface (CSS)

Sempre que um modelo HTML ganhar classes novas, gere o CSS de novo:

```powershell
.\bin\tailwindcss.exe -i sar\web\src\sar.css -o sar\web\static\css\sar.css --minify
```

CSS do protótipo e do guia de componentes (`docs\prototipo\componentes.html`):

```powershell
.\bin\tailwindcss.exe -i docs\prototipo\src\sar.css -o docs\prototipo\static\css\sar.css --minify
```

---

## 8. Dados de referência

Tabela de municípios do IBGE (`dados\municipios_ibge.csv`), regerada quando o IBGE criar ou renomear
município:

```powershell
python scripts\gerar_municipios_ibge.py
```

Modelos .docx iniciais da emissão (versão 0, DD-103), em `sar\modulo_05_emissao\modelos_iniciais\`, regerados
depois de mudar o script. Cada modelo reproduz o formulário em branco da clínica, criado do zero: nada dos arquivos
originais é copiado. O teste de validação passa cada um pela mesma conferência do envio:

```powershell
python scripts\gerar_modelos_iniciais.py
python -m pytest testes\modulo_05_emissao\test_validacao.py -q
```

---

## 9. Carga inicial (MOD-10)

A carga é do TI, no servidor, e roda uma vez só (DDS §14, DD-65, DD-66). O terminal mostra só contagens; o relatório
com as linhas fica na aplicação, para a recepção e a administração. O TI entra com o próprio login e a senha, pedida
sem eco, sem abrir sessão: a sessão dele na tela continua (DD-113).

Preparar a pasta (protegida, fora do repositório) com as três planilhas, salvas como `.xlsx` e com estes nomes. A P4
da clínica é `.xls`: abra no Excel ou no LibreOffice e salve como `.xlsx` antes. No Excel, escolha
**"Pasta de Trabalho do Excel (*.xlsx)"**, e não "Planilha Strict Open XML", que também é `.xlsx` mas o leitor não
entende (a carga recusa com o aviso de formato Strict).

| Arquivo na pasta | Planilha |
|---|---|
| `p1_enderecos.xlsx` | P1, endereços e telefones (a base). A carga lê a única aba visível com fichas; abas ocultas e a tentativa de tabela ficam de fora |
| `p4_entradas.xlsx` | P4, entradas (só completa e confere) |
| `p3_eventos.xlsx` | P3, eventos (só conferida) |

```powershell
sar carga simular D:\carga --login ti.fulano                 # quantas vezes for preciso; desfaz tudo no fim
sar carga efetivar D:\carga --login ti.fulano --definitiva   # uma vez só, depois do relatório aceito
```

Cada simulação substitui o relatório da anterior. Sem `--definitiva`, a efetivação é recusada. Se a conta de alguma
planilha não fechar (RNF-103), o comando falha com `carga.contagem_nao_fecha` e nada é gravado.

Planilhas sintéticas para ensaiar no banco de desenvolvimento ou na homologação (dados fictícios, PT §5.3; nunca use
planilha real para ensaio):

```powershell
python scripts\gerar_planilhas_sinteticas.py armazenamento\carga_sintetica              # 146 fichas, como a base real
python scripts\gerar_planilhas_sinteticas.py armazenamento\carga_sintetica --fichas 30 --semente 3
sar carga simular armazenamento\carga_sintetica --login ti.fulano
```

Para repetir o ensaio da efetivação no banco de desenvolvimento, zere-o com `sar zerar-desenvolvimento --confirmo`
(seção 4), porque a efetivação não se desfaz pela aplicação. Os usuários continuam; entre de novo pela tela.

---

## 10. Problemas comuns

| Sintoma | Causa e solução |
|---|---|
| `'export' não é reconhecido` | PowerShell com sintaxe do Git Bash. Use `$env:NOME = "valor"` |
| `sar` não é reconhecido | O `.venv` não está ativo: `.\.venv\Scripts\Activate.ps1` |
| `Can't connect to MySQL` / conexão recusada | O banco não está no ar: abra o Docker Desktop e rode `docker compose up -d --wait mysql` |
| `ModuleNotFoundError: No module named 'sar'` ao rodar `sar` | A instalação do projeto no `.venv` ficou pela metade (atualização de dependência interrompida). Na pasta do projeto, com o `.venv` ativado: `pip install -e ".[dev]"`. Se o pip avisar de `Ignoring invalid distribution ~...`, apague as pastas que começam com `~` em `.venv\Lib\site-packages` antes |
| `sar migrar` para com `Períodos com mais de uma cobertura` | A migração 0006 (uma cobertura por período, DD-101) não escolhe sozinha qual cobertura fica. A administração decide; depois, no banco (seção 4, `mysql` como root), apague as que sobram com `DELETE FROM cobertura WHERE id IN (...)` e rode `sar migrar` de novo |
| `sar worker` falha com `SAR_COFRE e SAR_QUARENTENA são obrigatórias` | O terminal do worker não tem `SAR_AMBIENTE=desenvolvimento`, e sem ela o SAR se comporta como produção (DD-85). Prepare o segundo terminal com as variáveis da seção 1, como o do servidor |
| `cannot load library 'libgobject-2.0-0'` ao gerar PDF ou nos testes | Falta o Pango do MSYS2 ou a variável `WEASYPRINT_DLL_DIRECTORIES` neste terminal (seções 1 e 2) |
| Emissão falha com o conversor fora do ar | `docker compose up -d --wait conversor conversor-ponte`; confira com `curl.exe http://127.0.0.1:3000/health` |
| `segredo ausente` | `SAR_SEGREDOS` não definida neste terminal (seção 1) |
| Formulário dá "Forbidden" (403) | Página aberta como `localhost`. Use `http://127.0.0.1:8080` |
| Tela sem estilo | Falta gerar o CSS (seção 7) |
| `login_repetido` ao criar superusuário | O usuário já existe; entre com ele. Esqueceu a senha: um usuário TI a redefine na tela de usuários |
| Servidor não sobe: `SAR_SUPERUSUARIOS cita login que não existe` | A grafia na variável é diferente da gravada (ponto e sublinhado contam). Use o login que o `criar-superusuario` mostrou como "Login gravado" |
| O seletor "Agir como" não aparece | O login não está em `SAR_SUPERUSUARIOS`, ou o servidor foi iniciado antes de mudar a variável: pare com Ctrl+C e suba de novo no mesmo terminal |
| Esqueci a senha e não há outro TI | Crie outro superusuário, entre com ele, escolha TI no seletor e redefina a senha na tela de Usuários |
| `Activate.ps1 não pode ser carregado` | Política de execução do PowerShell: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, uma vez |
