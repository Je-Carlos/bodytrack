# Registro de decisões

Este documento resolve conflitos com rascunhos anteriores. Alterações de direção exigem proposta breve (contexto, alternativas, decisão, consequências) e aprovação do usuário antes da implementação. Trabalho ordinário não exige ADR individual.

## Confirmado pelo usuário
- D01: aplicação pessoal web e self-hosted, acessível no iPhone. O computador captura BLE; não depender do Zepp Life ou do telefone durante a pesagem.
- D02: teste físico foi suficiente; peso corresponde ao visor. Não exigir nova bateria de testes antes do MVP.
- D03: registro totalmente automático, com exclusão/correção depois; sem confirmação diária.
- D04: priorizar equações publicadas e evidência científica, não imitar resultados do Zepp Life. Dados de desenvolvimento fictícios.
- D05: Apple Health fora do MVP. Não desenvolver integração ou infraestrutura preparatória.
- D06: AGENTS.md como único guia central para agentes; não criar CLAUDE.md.
- D07: outra LLM implementará; esta entrega é especificação, não aplicação pronta.

## Defaults propostos, revisáveis
| Decisão | Escolha e razão | Alternativa / restrição |
|---|---|---|
| Stack | Python/FastAPI/Bleak/SQLite + React/TS/Vite/Tailwind/Recharts; menor custo operacional | Spring Boot/PostgreSQL adicionariam serviço e dependências sem necessidade atual |
| Runtime | Monólito modular; 1 worker; coletor no host | Sem microsserviços, Docker obrigatório ou múltiplos scanners |
| Perfil | Um perfil ativo e uma balança | Sem identificação automática por peso; multiusuário futuro se necessário |
| Sessão | Encerrar em remoção ou inatividade de 60 s, configurável | Valor inicial não validado para todos os casos; não deduplicar por peso |
| Histórico | Primeira sessão válida do dia local oficial; demais avulsas, todas persistidas | Reclassificação manual; não promover outra silenciosamente após exclusão |
| Ciência | IMC, Mifflin; Wu experimental desativado por padrão até compatibilidade avaliada | RFM e cintura opcionais; não fabricar músculo, gordura visceral ou idade metabólica |
| UI | Mobile-first, pt-BR, quatro seções; polling de 15 s enquanto aberta | Sem WebSocket, offline sensível ou app nativo obrigatório |
| Host | Notebook já validado (Fedora + systemd + mkcert na Fase 6); desktop só se necessário | Executar direto no SO com acesso BLE; sem portas públicas |
| Acesso | Autenticação local e HTTPS confiável para dados reais via LAN; acesso remoto adiado | Sem portas públicas, cloud obrigatória ou telemetria |

## Limitações e questões abertas
Compatibilidade da frequência/impedância da Xiaomi com Wu não comprovada; nenhuma validação clínica individual. Timeout e deduplicação precisam testes sintéticos, com eventual ajuste após uso real. Sistema operacional definitivo definido na Fase 6 (host Fedora atual, serviço systemd de usuário e HTTPS via CA local mkcert); smoke físico no iPhone segue pendente de confirmação. Estilo visual detalhado, cintura/metas e acesso remoto não são bloqueantes. Nome BodyTrack provisório. Não afirmar que um default proposto foi explicitamente aprovado.

## Referências metodológicas
- Familiar: https://github.com/seethroughlab/familiar/blob/main/AGENTS.md — fonte central, decisões e armadilhas documentadas.
- Kent Beck: https://github.com/KentBeck/BPlusTree3/blob/main/rust/docs/CLAUDE.md — TDD incremental, mudanças pequenas.
- Pydantic: https://github.com/pydantic/genai-prices/blob/main/CLAUDE.md — dados de origem, validação e proveniência.
- https://github.com/josix/awesome-claude-md — catálogo de referências. Práticas adaptadas, não arquivos copiados.
