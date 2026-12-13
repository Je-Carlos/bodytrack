<p align="center">
  <img src="frontend/public/icons/icon-192.png" alt="Ícone do BodyTrack" width="96" />
</p>

<h1 align="center">BodyTrack</h1>

<p align="center">
  Acompanhamento corporal pessoal, privado e self-hosted — a balança fala BLE com o seu servidor local, e o histórico mora no seu disco, não na nuvem.
</p>

<p align="center">
  <a href="LICENSE"><img alt="Licença: PolyForm Noncommercial 1.0.0" src="https://img.shields.io/badge/Licen%C3%A7a-PolyForm_Noncommercial_1.0-blue" /></a>
  <a href="https://github.com/Je-Carlos/bodytrack/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/Je-Carlos/bodytrack/actions/workflows/ci.yml/badge.svg" /></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white" />
  <img alt="React + TypeScript" src="https://img.shields.io/badge/React_%2B_TypeScript-61DAFB?logo=react&logoColor=black" />
  <img alt="FastAPI + SQLite" src="https://img.shields.io/badge/FastAPI_%2B_SQLite-009688" />
</p>

O BodyTrack substitui o uso cotidiano do Zepp Life: um computador captura os anúncios Bluetooth da **Xiaomi Mi Body Composition Scale 2 (XMTZC05HM)** sem pareamento, consolida cada pesagem em uma sessão e persiste tudo automaticamente em SQLite local. Você consulta pelo iPhone na rede de casa — sem depender do telefone durante a pesagem, sem conta e sem telemetria.

## Telas

Dados 100% sintéticos (instância demo), gerados para estas capturas:

<table>
  <tr>
    <td align="center"><img src="docs/screenshots/hoje.png" alt="Tela Hoje com peso oficial, variação, média de 7 dias e estimativas" width="300" /><br /><strong>Hoje</strong></td>
    <td align="center"><img src="docs/screenshots/evolucao.png" alt="Tela Evolução com gráfico de peso, média de 7 dias e lacunas explícitas" width="300" /><br /><strong>Evolução</strong></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/screenshots/historico.png" alt="Tela Histórico com medições oficiais e avulsas, origem e IMC" width="300" /><br /><strong>Histórico</strong></td>
    <td align="center"><img src="docs/screenshots/ajustes.png" alt="Tela Ajustes com perfil, balança, segurança e exportação" width="300" /><br /><strong>Ajustes</strong></td>
  </tr>
</table>

## Funcionalidades

- **Registro totalmente automático** — peso estável + bioimpedância tardia viram uma única sessão; sem confirmação no dia a dia, com correção/exclusão depois.
- **Coleta BLE real** — scanner Bleak filtrando o endereço configurado e o UUID `181B`, fila/consumidor sem I/O no callback, retry com backoff sem derrubar a API.
- **Regras de sessão fiéis ao protocolo** — nunca salva peso instável, encerra por remoção ou timeout configurável, não deduplica pelo peso (duas pesagens iguais são duas sessões) e nunca herda uma impedância de outra pesagem.
- **Histórico editável** — primeira medição válida do dia local vira oficial (as demais, avulsas, ficam fora das tendências); reclassificar faz troca transacional, excluir **não** promove outra em silêncio, e medições BLE são imutáveis (correção = excluir e registrar manual).
- **Tendências honestas** — média de 7 dias de calendário sobre as oficiais, com contagem de dias com dados; dia sem dados é lacuna no gráfico, nunca zero.
- **Exportação e backup** — CSV/JSON com proveniência completa e download consistente do banco SQLite.
- **Multiusuário isolado** — o administrador cria contas (sem autorregistro); cada usuário tem perfil, medições, dashboard, histórico e preferências próprios. Ninguém acessa os dados de outro.
- **Múltiplas balanças BLE** — cada usuário cadastra a própria balança (busca por descoberta subindo nela, ou MAC manual); a pesagem é roteada pelo endereço para o dono, e cadastros valem na hora, sem reiniciar o coletor.
- **Acesso pela LAN com login local** — senha com PBKDF2, cookie `httpOnly`, HTTPS via CA local (mkcert) e serviço systemd no host.

## Como funciona

```mermaid
flowchart LR
    subgraph banheiro [Banheiro]
        scale["Mi Body Composition Scale 2<br/>(anúncios BLE, sem pareamento)"]
    end
    subgraph host [Host local — notebook sempre ligado]
        collector["Coletor Bleak<br/>fila → consumidor"]
        consolidator["Consolidador de sessões<br/>estável + BIA tardia, timeout, dedup"]
        api["FastAPI<br/>API + coletor no mesmo processo"]
        db[("SQLite<br/>medições + estimativas")]
        survivor["Serviço systemd<br/>HTTPS (mkcert) na LAN"]
    end
    iphone["iPhone — Safari / PWA<br/>Hoje · Evolução · Histórico · Ajustes"]

    scale -->|"181B, 13 bytes"| collector
    collector --> consolidator
    consolidator -->|"sessão concluída"| db
    api --> db
    survivor --> api
    iphone -->|"HTTPS na rede local"| survivor
```

## Ciência transparente (e sem invencionice)

As estimativas seguem equações publicadas, com modelo, versão, unidade e **snapshot dos inputs** gravados por medição — e nunca são recalculadas em silêncio (editar o perfil não altera o passado; só a edição explícita de um registro manual regrava as dele):

- **IMC** (`BMI_V1`) e **gasto energético de repouso** pela equação de **Mifflin–St Jeor (1990)** — este último só dentro do domínio populacional original (19–78 anos); fora dele (ou sem altura/idade/sexo no perfil) o valor é `null` com motivo legível na tela, nunca um número chutado.
- A equação de **Wu (2015)** para gordura/massa livre de gordura fica **desligada por padrão** (`experimental_disabled`): não há validação clínica dela nesta balança nem compatibilidade elétrica comprovada. Pode ser ligada/desligada em **Ajustes → Métricas experimentais** (preferência salva por usuário no banco, vale na hora para registros novos) ou pela variável `BODYTRACK_ENABLE_WU_EXPERIMENTAL=1` como estado inicial; dentro dos domínios (idade 18–75, IMC 15.8–43.1), ela é calculada apenas em registros novos, sempre rotulada como experimental — e massa livre de gordura não é “músculo”.
- **Nada de métricas sem fundamento**: sem massa muscular, água corporal, gordura visceral ou idade metabólica fabricadas.

Detalhes, fontes e limitações em [`docs/BODY_COMPOSITION.md`](docs/BODY_COMPOSITION.md).

## Quick start

Requisitos: Python 3.10+, Node.js 22+ e um host com Bluetooth (Linux validado). Nenhuma conta, nuvem ou Docker.

```bash
git clone https://github.com/Je-Carlos/bodytrack.git
cd bodytrack/backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Em outro terminal, gere o frontend (ele é servido na mesma origem pelo backend):

```bash
cd bodytrack/frontend
npm ci
npm run build
```

Abra <http://127.0.0.1:8000>: no primeiro acesso você cria o usuário administrador (usuário, nome e senha local). Depois, em **Ajustes**, complete o seu perfil (altura, nascimento, parâmetro de sexo, fuso) e cadastre a sua balança em **Ajustes → Balança** — pela busca ("Procurar balança": suba nela e selecione a encontrada) ou digitando o endereço Bluetooth (descubra com `bluetoothctl`). Cada usuário vê só as próprias balanças, e o cadastro vale na hora, sem reiniciar. A partir daí, cada pesagem entra sozinha no perfil do dono daquela balança.

Testes (banco temporário, fixtures sintéticas — nenhum dado real é tocado):

```bash
cd backend && .venv/bin/python -m pytest -q
```

| Variável | Default | Efeito |
|---|---|---|
| `BODYTRACK_DB_PATH` | `backend/data/bodystate.db` | caminho do SQLite |
| `BODYTRACK_BLE_ADDRESS` | — | endereço inicial legado: se nenhuma balança estiver cadastrada, vira a do primeiro admin |
| `BODYTRACK_SESSION_TIMEOUT_S` | `60` | inatividade que encerra a sessão |
| `BODYTRACK_ENABLE_WU_EXPERIMENTAL` | desligado | estado inicial do Wu; depois alternável em Ajustes, sem reiniciar |
| `BODYTRACK_TEST_MODE` | desligado | modo de teste explícito (nunca escaneia BLE) |

## Implantação (resumo)

Em produção pessoal ele roda como serviço de usuário do systemd, com dados e certificados fora do repositório:

- **Dados:** `~/.local/share/bodytrack/` (banco + TLS mkcert com permissão 600), apontados por `BODYTRACK_DB_PATH` no serviço.
- **HTTPS:** `mkcert` emite para o IP da LAN + `localhost`; a CA é instalada como perfil de confiança no iPhone; o Uvicorn termina TLS direto (sem proxy) e a sessão ganha `Secure` automaticamente. Se o IP mudar no DHCP, regenere o certificado.
- **Startup:** `systemctl --user enable --now bodytrack` + linger do usuário; logs via `journalctl --user -u bodytrack`.
- **Host sempre ligado** e sem suspender durante as pesagens — suspensão/leitura interrompida perde aquelas capturas por design (nada é inventado depois).
- **Backup/restore:** baixe o backup em Ajustes; para restaurar, pare o serviço, substitua o arquivo do banco e suba de novo.

## Privacidade e segurança

- Self-hosted de verdade: sem telemetria, sem servidor de terceiros, sem portas públicas e sem redirecionamento no roteador — o acesso é pela sua LAN, com HTTPS e login.
- Endereços Bluetooth e IPs reais nunca vão para o repositório (o banco, as chaves e as capturas da POC estão no `.gitignore`).
- O backup baixado contém o hash da senha e o segredo de sessão: guarde-o como documento sensível.
- Relatar vulnerabilidades: veja [`SECURITY.md`](SECURITY.md).

## Estrutura do repositório

```
backend/     API FastAPI, coletor Bleak, parser/sessões, SQLite e cálculos
  app/         ble.py (protocolo/sessões) · collector.py · store.py · db.py
               calculations.py · auth.py · api.py · main.py
  migrations/  SQL numerado (0001 esquema, 0002 autenticação)
  tests/       parser, sessões/replay, store, API, auth, trends
frontend/    React + TypeScript + Vite + Tailwind (PWA instalável)
  src/         Hoje · Evolução (Recharts) · Histórico · Ajustes
docs/        especificação do produto, arquitetura, protocolo BLE, ciência
fixtures/    sequências BLE e vetores científicos 100% sintéticos
reference/   prova de conceito de captura BLE (não é produção)
```

## Status

Fases 1–5 concluídas (base executável → coleta/sessões → persistência/API → cálculos → interface/auth/export). Na Fase 6, o serviço systemd + HTTPS já roda no host de desenvolvimento; pendente apenas a confirmação do smoke test físico ponta a ponta no iPhone.

## Licença

Uso gratuito **não comercial** sob a [PolyForm Noncommercial License 1.0.0](LICENSE) — você pode usar, estudar, modificar e compartilhar para fins não comerciais. Por causa da cláusula não comercial, ela **não** é certificada como open source pela OSI. Veja [`LICENSE`](LICENSE) para os termos completos.

Contribuições são bem-vindas — veja [`CONTRIBUTING.md`](CONTRIBUTING.md).
