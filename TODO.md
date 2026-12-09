# Plano de implementação — BodyTrack MVP

Todos os itens de produção começam pendentes. A coleta física preliminar já funcionou; não recomeçar a engenharia reversa. Avançar na ordem abaixo; cada fase termina com uma verificação pequena, não uma bateria desnecessária de hardware. Leia AGENTS.md e specs pertinentes.

## 1. Base executável
- [x] Criar estrutura mínima backend/frontend; dependências compatíveis e fixadas; configuração local, `.gitignore`, banco de teste separado, README com comandos reais.
- [x] Criar API status e teste simples; iniciar sem hardware em modo teste/mock explícito. Criar frontend mínimo e build servível na mesma origem.

## 2. Coleta e sessões
- [x] Reaproveitar conhecimento do parser e testar flags, tamanho, unidade kg, formato desconhecido e impedância ausente. Replay de `fixtures/ble_sessions.jsonl` sem BLE real.
- [x] Consolidar sessões com peso válido, BIA tardia, encerramento e timeout. Verificar duas sessões com peso igual, repetição isolada e ciclo interrompido. Não exigir pareamento.
- [x] Integrar scanner Bleak e ciclo de vida único; selecionar dispositivo configurado; fila/consumidor sem I/O no callback; recuperação de falha sem derrubar API.

## 3. Persistência e histórico
- [x] SQLite, migrações numeradas, perfil/dispositivo/medições/estimativas e unicidade de sessão e oficial/dia conforme arquitetura. Criar banco de teste isolado.
- [x] Persistir sessão automaticamente, primeira oficial/dia e extras; registro manual, exclusão e reclassificação transacional; timestamps e fuso.
- [x] API CRUD, status, dashboard, histórico e trends. Testar persistência após restart, reclassificação, lacunas e média de 7 dias.

## 4. Cálculos científicos
- [x] Implementar IMC e Mifflin com inputs validados e resultados de `fixtures/scientific_vectors.json`.
- [x] Registrar proveniência, versão, unidade e snapshot. Sem dados suficientes => null com motivo. Não recalcular histórico silenciosamente.
- [x] Wu somente como candidato experimental opt-in, desativado por padrão; se compatibilidade física não demonstrada, manter indisponível para uso normal. Não criar métricas excluídas. RFM/cintura fora da entrega essencial, avaliar depois.

## 5. Interface e acesso
- [x] Hoje, Evolução, Histórico e Ajustes responsivos pt-BR; dashboard e estado do coletor; gráficos com lacunas, médias, filtros; distinguir origem e estimativas.
- [x] Perfil editável, configuração da balança, registros manuais, reclassificação e exclusão; estados vazios, loading e erro. Polling simples, não WebSocket.
- [x] Autenticação local e autorização dos dados, validação de input; servir build pelo FastAPI. Manifest e ícones instaláveis quando HTTPS configurado; sem cache de informações de saúde. Teste de build e navegação.
- [x] Exportação CSV/JSON e backup/restauração local se simples (alta prioridade, não expandir escopo).

## 6. Implantação e aceite
- [x] Confirmar SO definitivo, iniciar nativamente no host, definir diretório de dados, firewall/HTTPS e startup apropriado; não expor portas à internet. Documentar suspensão e necessidade de host ligado.
- [ ] Executar testes automatizados essenciais e build. Um smoke test físico no host escolhido, se disponível; uma pesagem válida aparece no iPhone via LAN sem intervenção. Se não disponível, registrar pendência, não simular sucesso.
  - Pendência: testes/build OK e captura BLE já ocorreu neste host; falta instalar a CA no iPhone e confirmar a pesagem aparecendo no telefone (não simulado).
- [x] Verificar que dados de teste não entram no banco real, backup restaurável, ausência de segredos e documentos coerentes. Relatar limitações conhecidas.

## Fora deste plano
Apple Health/HealthKit/Atalhos, Apple Watch, aplicativo nativo, múltiplos usuários, IA, métricas não fundamentadas, acesso remoto e infra distribuída. Não criar tarefa preparatória para Apple. Outros incrementos somente com demanda do usuário.
