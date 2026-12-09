# BodyTrack — instruções de desenvolvimento

## Missão e estado
Construir uma aplicação pessoal, privada, self-hosted de acompanhamento corporal usando a Xiaomi Mi Body Composition Scale 2 (XMTZC05HM). A captura BLE e o alcance foram validados; o produto ainda não foi implementado. Este é o único guia central de agentes. Começar a implementar somente quando solicitado.

## Leitura e ordem
- Leia `TODO.md` para a ordem de execução e `docs/DECISIONS.md` para decisões e pendências.
- Consulte `docs/PRODUCT_SPEC.md` para comportamento, `docs/ARCHITECTURE.md` para arquitetura/API/dados, `docs/BLE_PROTOCOL.md` para captura e `docs/BODY_COMPOSITION.md` para cálculos. Leia apenas os detalhes pertinentes à tarefa, além das decisões.
- Em caso de conflito, decisões confirmadas pelo usuário prevalecem; não resolver conflitos científicos ou mudanças de direção silenciosamente. Defaults propostos podem ser usados no MVP, registrando ajustes necessários.

## Arquitetura e escopo
- Python + FastAPI + Bleak + SQLite no host, React/TypeScript/Vite + Tailwind + Recharts; monólito modular, 1 worker em produção, frontend servido na mesma origem.
- Captura, parser, sessão, cálculos, persistência e API devem ter responsabilidades claras. Preferir funções simples e bibliotecas já adotadas. Não criar camadas ou dependências sem necessidade concreta.
- Registro automático sem confirmação obrigatória. Dados brutos são a fonte de verdade; regras de cálculo no backend, não duplicadas no frontend.
- Fora do MVP: Apple Health, HealthKit, Atalhos, integrações Apple Watch, IA, microserviços, Redis, PostgreSQL, Docker obrigatório, multiusuário, cloud obrigatória e acesso remoto público. Não criar stubs ou tabelas antecipadas para essas funcionalidades.

## Fluxo de trabalho
1. Identifique a próxima tarefa não concluída em `TODO.md` e leia a especificação associada.
2. Faça uma alteração lógica pequena; para parser, sessão, cálculo, persistência e regras de histórico, escreva teste de comportamento que falhe antes de implementar, depois faça-o passar e simplifique se necessário. Testes visuais não precisam seguir TDD estrito.
3. Rode os testes afetados; antes de concluir fase, rode a suíte relevante e build/typecheck do frontend quando aplicável. Não alegue execução de comandos que não foram realizados. Se não puder rodar, reporte motivo.
4. Atualize TODO apenas para tarefas efetivamente concluídas; documente mudanças de comportamento e limitações reais. Não invente evidências, paths ou métricas.
5. Alterações de arquitetura, protocolos, fórmulas, dependências estruturais e escopo devem ser propostas em `docs/DECISIONS.md` antes de serem adotadas. Não reescrever decisão confirmada sem aprovação. Não fazer commits, push, deploy ou ações destrutivas sem solicitação.

## Regras críticas de dados e ciência
- Filtrar dispositivo e serviço; nunca salvar peso instável. Peso estável seguido de BIA tardia constitui uma sessão, não duas. Não deduplicar pelo peso. Ausência de impedância não impede registro de peso; jamais usar impedância anterior.
- Usar hora do coletor, UTC e fuso do perfil; relógio da balança não confiável. Não inventar medições durante indisponibilidade.
- Preservar dados brutos de BLE e origem manual/automática. Não alterar peso bruto; correções de BLE são substituição manual ou exclusão. `null` para indisponível, não zero. Não inserir perfil fictício em banco real.
- Equações somente das especificações científicas, com unidades, fonte, versão, snapshot de inputs e motivo de indisponibilidade. Não ajustar coeficientes para resultado agradável. Wu experimental desativado por padrão, não equivaler massa livre de gordura a músculo. Não mostrar indicadores sem sustentação para este equipamento. Não recalcular histórico silenciosamente.
- Não incluir registros de teste em histórico real. Usar fixtures sintéticas e banco temporário em testes; proibir teste que limpe ou altere banco de produção. Sem logs pessoais por padrão, credenciais ou banco no Git, telemetria ou envio externo.

## Operação e qualidade
- Mapa de diretórios inicial proposto: `backend/` (app e testes), `frontend/` (app web), `docs/`, `fixtures/`, `reference/` (prova de conceito, não produção). Criar apenas o necessário por etapa.
- `reference/ble-poc/` contém código comprovado como referência de comunicação, não implementar o produto dentro dele. Seus comandos e testes são executáveis agora; comandos de produção só documentar depois de existirem.
- Manter documentação real de setup, execução, teste, build, backup e restauração no README conforme forem implementados. Pin de dependências e execução nativa do BLE no SO definitivo. Não depender de navegador para coleta.
- API continua consultável se scanner falhar. Exibir estado do coletor e última captura, sem sugerir conexão permanente. Não exigir nova bateria física de pré-desenvolvimento.
- Proteger acesso a dados reais; autenticação simples, HTTPS confiável, firewall LAN, sem exposição pública. Não cachear dados de saúde em service worker por padrão.

## Definition of Done
Requisito da tarefa atendido; testes relevantes executados e aprovados ou bloqueios explicitados; build verificado quando aplicável; dados fictícios isolados; documentação e TODO atualizados; nenhuma expansão de escopo. Entrega final resume alterações, comandos executados, resultados e pendências. Não marcar validação clínica ou compatibilidade em hardware não demonstrada.
