# Contribuindo com o BodyTrack

Obrigado pelo interesse! Este é um projeto pessoal e self-hosted; mudanças
pequenas e bem testadas são bem-vindas.

## Antes de começar

- Leia `AGENTS.md` (guia central de desenvolvimento) e a especificação da
  área em `docs/` (`PRODUCT_SPEC.md`, `ARCHITECTURE.md`, `BLE_PROTOCOL.md`,
  `BODY_COMPOSITION.md`).
- **Nunca** commite dados reais: banco (`.db`), capturas BLE brutas,
  credenciais, endereços IP/MAC reais ou arquivos de certificado.
  Use apenas as fixtures sintéticas em `fixtures/` e bancos temporários
  de teste.

## Desenvolvimento local

Backend (os testes usam sempre banco temporário):

```bash
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest -q
```

Frontend:

```bash
cd frontend
npm ci
npm run build
```

Para mudanças em parser BLE, sessões, cálculos, persistência e regras de
histórico, escreva primeiro um teste de comportamento que falhe e depois
a implementação.

## Envios

- Mudanças de arquitetura, protocolo, fórmulas ou dependências estruturais
  devem ser propostas primeiro em `docs/DECISIONS.md`.
- Mantenha o escopo: sem integrações não pedidas, telemetria ou métricas
  sem equação publicada na especificação científica.
