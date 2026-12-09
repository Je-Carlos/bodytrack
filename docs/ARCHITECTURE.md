# BodyTrack — arquitetura técnica e contratos iniciais v1.0

Estado: especificação para futura implementação por outra LLM. Registro automático aprovado; stack e detalhes abaixo são propostas justificadas, não software implementado. Este documento e PRODUCT_SPEC v1.0 substituem decisões incompatíveis do dossiê inicial. BODY_COMPOSITION v0.2 governa os cálculos. Nenhuma nova bateria de testes físicos é necessária para iniciar o MVP.

## ADR-01 — Monólito modular local-first
- Um processo Python (FastAPI + Uvicorn, 1 worker, sem reload em produção) com coletor Bleak iniciado no lifespan da aplicação e encerrado corretamente. Adaptador BLE nativo do SO. O callback entrega eventos a uma fila local; um consumidor serial consolida sessões e persiste em transação. Não bloquear o callback com I/O. Falha do scanner não derruba a API; registrar erro e tentar reiniciar com atraso limitado. O dashboard continua acessível.
- Separar módulos de captura, parser, consolidação, cálculo, persistência e API por funções/responsabilidade, não por microserviços. Reaproveitar prova de conceito como referência, não como coletor pronto para produção.
- SQLite em disco local com foreign_keys=ON, transações curtas, busy_timeout; WAL se necessário. Usar sqlite3 da biblioteca padrão, migrations SQL numeradas e versionadas. Backup via SQLite backup API, não copiar arquivo aberto ignorando WAL. Dados e logs fora do repositório.
- React + TypeScript + Vite, Tailwind e Recharts. Build estático servido pelo FastAPI na mesma origem; API sob /api/v1; fallback de SPA não intercepta API. Node necessário para build, não runtime. Polling enquanto dashboard está aberto (proposta: a cada 15 segundos) e refetch ao retornar ao app; sem WebSockets inicialmente.
- Pytest, testes de API e fixtures sintéticas; dependências fixadas em lockfile/versões testadas. Usar versão de Python e Bleak compatíveis com o SO definitivo e com o protótipo.
- Sem Docker obrigatório, PostgreSQL, Java, broker, Redis, microsserviços ou Kubernetes. Evitar WSL/containers na primeira validação BLE; executar diretamente no SO que tem acesso ao adaptador. Se objetivo mudar para estudo Java, reavaliar.

## ADR-02 — Coleta automática e sessão
- Filtrar dispositivo configurado e UUID 181B, 13 bytes; respeitar parser já investigado. Não assumir conexão permanente à balança. Identidade não pode ser inferida pelo peso. Um perfil ativo e uma balança no MVP.
- Ignorar pacote instável como registro final, mas permitir que indique atividade de uma nova sessão; carga removida encerra a sessão quando detectada, inclusive quando formato de peso desconhecido. Sem peso válido, não há registro. Manter peso estável candidato; atualizar com BIA válida da mesma sessão, nunca de outra sessão. Encerrar com peso apenas se não houver BIA. Não usar o relógio interno como horário oficial.
- Timeout de inatividade proposto: 60 s, ajustável, baseado na observação de ~21,5 s entre peso estável e BIA; não é limite comprovado. Usar relógio monotônico para timeout, UTC para data persistida. Consolidar ao detectar remoção ou timeout; evitar descartar peso estável só porque houve pacote instável posterior.
- Deduplicar retransmissões pela sessão, payload e contexto temporal; não usar peso como chave única. Guardar impressão do último pacote estável/encerrado por intervalo curto configurável e não interpretar repetição isolada como nova pesagem sem evidência de novo ciclo. Usar início/remoção e timeout; ambiguidade em perda de anúncios é risco residual aceito. Não prometer recuperação de medições durante suspensão/desligamento nem histórico anterior da balança.
- Salvar automaticamente uma vez por sessão; persistir UUID único da sessão para idempotência. Primeira sessão válida do dia local = oficial (proposta); demais = avulsas automáticas, mantendo todas no histórico. Permitir exclusão/reclassificação sem confirmação diária. Se excluir a oficial, não promover outra silenciosamente: permitir selecionar substituta. Registros de teste ficam em DB separada, nunca em produção. Se perfil ainda não configurado, coletar peso/impedância e deixar estimativas ausentes até configuração explícita, não usar perfil fictício em produção.

## ADR-03 — Dados
Modelo lógico mínimo (não DDL final):
- profile: id, height_cm, birth_date, sex_parameter, timezone (default America/Sao_Paulo), created_at, updated_at. Unidade de exibição kg. Um perfil ativo. Dados opcionais até configurados.
- device: id, ble_address, label, service_uuid, enabled. MAC não vai ao frontend público/logs publicados; configurável, nunca hardcoded.
- measurement: id UUID, profile_id, device_id nullable, session_id unique nullable, measured_at_utc (hora da recepção do peso estável ou pacote completo, conforme regra consistente: primeira leitura estável da sessão), local_day derivado do fuso registrado, timezone_at_capture, weight_kg, impedance_ohm nullable, source (ble/manual), classification (official/extra), raw_payload_hex nullable (pacote relevante), rssi_dbm nullable, created_at, updated_at. Pesagem manual não tem payload BLE. Não alterar valores brutos recebidos; correções de peso de origem BLE por substituição manual com referência ao original ou exclusão e novo registro manual. Um índice único parcial para oficial por perfil/dia; troca de classificação em uma transação.
- estimate: measurement_id, metric_key, model_id, model_version, value nullable, unit, status (ok/unavailable/experimental), reason nullable, inputs_json (snapshot), created_at. Chave única por measurement + metric + model/version. Preservar estimativas históricas, sem recálculo silencioso; cálculo experimental Wu desativado por padrão até avaliação da comparabilidade elétrica; RFM opcional em fase posterior, separado da BIA.
- Configuração e estado efêmero do coletor: estado scanning/retrying/stopped, última atividade BLE, último registro, erro resumido. Não criar tabela para cada anúncio recebido; logs diagnósticos opcionais com retenção curta, sem guardar MAC e peso em logs normais.
- Persistir timestamps ISO 8601 UTC; definir dia conforme fuso da medição. Preservar valores internos sem arredondar prematuramente. Campos ausentes null. Validar entradas e unidades. Uma média de 7 dias usa oficiais de até 7 dias de calendário incluindo o dia selecionado; contar dias com dados, não preencher lacunas. Sem oficiais, retornar null.

## ADR-04 — API REST (contrato inicial)
Tudo JSON, exceto download CSV. Endpoints protegidos após configuração local; status de saúde sem dados pessoais pode ser separado. Versionar /api/v1. Validação Pydantic e schemas OpenAPI. Erros previsíveis, 404/422/409 conforme caso. Nunca exigir chamada ao servidor para captar BLE externo ao host.

| Método | Rota | Finalidade |
|---|---|---|
| GET | /api/v1/status | Estado do coletor e última captura |
| GET/PUT | /api/v1/profile | Consultar/editar perfil |
| GET/PUT | /api/v1/device | Configurar balança |
| GET | /api/v1/dashboard | Última oficial, tendência e métricas |
| GET | /api/v1/measurements | Histórico, filtros de data/classificação e paginação |
| POST | /api/v1/measurements | Registro manual |
| GET | /api/v1/measurements/{id} | Detalhe e proveniência |
| PATCH | /api/v1/measurements/{id} | Reclassificar; edição de dados manuais |
| DELETE | /api/v1/measurements/{id} | Excluir e recalcular indicadores |
| GET | /api/v1/trends | Séries e média de 7 dias, de/até |
| GET | /api/v1/export?format=csv ou json | Exportar; implementar cedo se simples |

Exemplo sintético de resposta de medição (não usar dados reais):
```json
{"id":"demo-001","measured_at":"2026-12-08T10:00:00Z","local_day":"2026-12-08","weight_kg":80.0,"impedance_ohm":410,"source":"ble","classification":"official","estimates":[{"metric":"bmi","model":"BMI_V1","value":26.1224489796,"unit":"kg/m2","status":"ok"},{"metric":"ree","model":"MIFFLIN_ST_JEOR_1990_V1","value":1773.75,"unit":"kcal/day","status":"ok"}]}
```
IDs reais UUID; exemplos não são dados de produção. Perfil sintético: 175 cm, 25 anos, masculino; não representa o usuário. Alterações no perfil não recalculam histórico automaticamente. Implementar autenticação local simples; integração Apple Health fora do escopo.

## ADR-05 — Hospedagem e acesso
- Primeiro host: notebook cujo alcance BLE foi confirmado. Desktop opcional; apenas testar se migração ocorrer. O host deve estar ligado, com Bluetooth ativo e sem suspensão; reiniciar aplicativo automaticamente após reboot (systemd Linux ou tarefa agendada Windows, conforme SO). Não assumir serviço Windows antes de validar acesso BLE na sessão escolhida.
- Acesso inicial via navegador local (`https://<IP_DA_LAN>:8000`); bind LAN somente quando configurado e firewall restrito à rede confiável. Preferir reserva DHCP. Nunca redirecionar portas no roteador. Senha/autenticação local antes de uso com dados reais; usar HTTPS confiável para credenciais e acesso fora do host. PWA com manifest, ícones e modo standalone; service worker exige contexto seguro (HTTPS no iPhone; localhost é exceção apenas no próprio host). Não tornar cache offline requisito inicial e não cachear respostas de saúde por padrão.
- Acesso remoto opcional por rede privada (Tailscale ou equivalente) e HTTPS; não expor publicamente. Chaves fora do Git. Backup local consistente, teste de restauração, permissões de arquivo, sem telemetria externa.
- Apple Health, HealthKit e Atalhos fora do MVP. Não criar adapters, endpoints, tabelas ou flags de integração antecipadamente.

## Critérios essenciais de implementação
1. Reprocessar captura de teste e fixtures sem hardware; obter uma única sessão válida por ciclo, com impedância tardia quando presente.
2. Sem impedância -> peso persistido; métricas dependentes null. Pacotes inválidos não criam registros. Duas novas sessões com peso igual não se fundem por peso.
3. Reiniciar aplicação e manter histórico. Erro de Bluetooth não impede consulta. Exclusão/reclassificação atualiza tendências; testar dois registros no mesmo dia.
4. Verificar cálculos pelos vetores de BODY_COMPOSITION v0.2; exibir método e limitações; não apresentar métricas sem fundamento.
5. iPhone em mesma rede consulta interface; host ativo continua coletando sem navegador aberto. Teste real simples no fim do MVP, sem nova bateria prévia.

## Pendências e decisões não explícitas do usuário
Stack e monólito são recomendação; primeira pesagem oficial do dia, timeout 60 s, polling 15 s, ocultar BIA experimental inicialmente e um único perfil são defaults propostos/revisáveis. SO definitivo e mecanismo de inicialização não informados. HTTPS/PWA completa precisa validação de implantação. Ainda não há código de produção, teste de API ou validação clínica específica da Xiaomi.

## Referências técnicas
- https://fastapi.tiangolo.com/advanced/events/ (lifespan)
- https://bleak.readthedocs.io/en/latest/api/scanner.html (scanner)
- https://www.sqlite.org/wal.html (SQLite local)
- https://webkit.org/blog/17333/webkit-features-in-safari-26-0/ (web app na tela inicial)
- https://developer.mozilla.org/en-US/docs/Web/API/Service_Worker_API (contexto seguro)
