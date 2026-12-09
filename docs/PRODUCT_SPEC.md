# BodyTrack — Especificação do produto (v1.0)

Status: especificação de handoff. Registro automático e adiamento de Apple Health aprovados; defaults técnicos em DECISIONS.md. Implementar apenas mediante solicitação do usuário.

## Objetivo
Aplicação pessoal, local-first e self-hosted para substituir o uso cotidiano do Zepp Life na coleta e no acompanhamento do peso e da composição corporal. Priorizar simplicidade, privacidade, informação fundamentada e acesso pelo iPhone sem depender de um Mac ou assinatura Apple.

## Evidências e restrições
- O usuário confirmou que o notebook no quarto recebe dados da Xiaomi XMTZC05HM no banheiro e que os pesos recebidos coincidiram com o visor nos testes realizados.
- A captura de impedância foi demonstrada em uma pesagem de teste. Não importar esses registros como histórico pessoal.
- O coletor precisa estar ativo e ao alcance da balança; o celular não precisa participar da captura.
- O motor científico deve seguir a especificação BODY_COMPOSITION, sujeita a revisão da aplicabilidade das equações ao hardware. Nenhuma estimativa experimental é apresentada como medição clínica.
- Apple Health, HealthKit, Atalhos e Apple Watch como fonte de dados estão fora do MVP. Não criar infraestrutura antecipada para essas integrações.

## MVP
1. Capturar automaticamente anúncios BLE da balança configurada, sem pareamento.
2. Consolidar uma pesagem estável por sessão: se a impedância chegar depois do peso, atualizar a mesma sessão; se não chegar, encerrar a sessão com peso apenas após um intervalo configurável. Não inventar campos faltantes. Deduplicar retransmissões da mesma sessão sem eliminar uma nova pesagem de peso idêntico. Limites temporais são parâmetros a validar durante a implementação.
3. Registrar horário de recepção do coletor; manter a carga original para diagnóstico local. Não confiar no relógio da balança para datar novas pesagens.
4. Salvar automaticamente cada sessão consolidada, sem confirmação obrigatória. Proposta: primeira medição válida do dia local é oficial; demais são avulsas automaticamente, mas permanecem no histórico. Permitir reclassificar, descartar ou substituir a oficial manualmente. Não criar uma segunda medição ao reclassificar. Apenas oficiais entram nas tendências por padrão.
5. Mostrar peso, impedância quando disponível, IMC, gasto energético de repouso estimado e métricas experimentais opcionais, com indicação da origem e do método. Não confundir massa livre de gordura com músculo. Não exibir pontuação corporal ou idade metabólica.
6. Manter perfil pessoal editável: altura, data de nascimento ou idade na medição, parâmetro de sexo exigido pela equação, unidade de exibição. Não fixar dados pessoais no código.
7. Histórico consultável e editável, com opção de exclusão; incluir registros manuais identificados pela origem. Exibir dados ausentes como indisponíveis.
8. Tendências com média dos últimos sete dias de calendário (usar apenas valores oficiais válidos; mostrar contagem de dias disponíveis, não preencher ausências com zero). Para evitar sobreponderar dias, usar uma medição oficial por dia por padrão; se houver outra, classificá-la automaticamente como avulsa e permitir substituição posterior. Comparações de composição corporal devem usar o mesmo método e versão ou separar as séries.
9. Interface responsiva mobile-first, acessível no Safari pela rede local; ícone na tela inicial quando possível. PWA com recursos offline não é condição para a primeira versão. Mostrar horário da última sincronização e estado do coletor sem afirmar que a balança está conectada continuamente.
10. Autenticação e controle de acesso antes de qualquer exposição remota; sem telemetria ou upload externo por padrão. Dados fictícios exclusivos para desenvolvimento, separados do armazenamento pessoal.

## Telas propostas
- Hoje: peso oficial mais recente, variação de tendência, última captura automática, composição corporal opcional e estado do coletor.
- Evolução: séries de peso, média de sete dias, cintura e composição estimada; filtros de 7, 30, 90 dias e período completo; lacunas explícitas.
- Histórico: registros oficiais e avulsos; edição, descarte, detalhes do método e origem. Registros manuais identificados.
- Configurações: perfil, dispositivo, métricas visíveis, exportação quando disponível.

## Pós-MVP, por prioridade
- Apple Health: adiado, sem tarefas de implementação ou investigação no MVP.
- Metas opcionais de peso e composição, registro de circunferência da cintura e RFM como série separada.
- Exportação CSV/JSON e backup/restauração local. Exportação pode ser antecipada se simples.
- Acesso remoto privado, somente se necessário; múltiplos usuários, integrações adicionais e aplicativo nativo fora do primeiro escopo.
- Sem IA, pontuações corporais arbitrárias ou arquitetura distribuída complexa por padrão.

## Critérios de aceitação essenciais
- Um pacote estável seguido de impedância válida gera uma única pesagem salva automaticamente com ambos os valores.
- Uma sessão estável sem impedância permanece utilizável com estimativas dependentes de impedância indisponíveis.
- Pacote instável não cria histórico; retransmissão não duplica; uma sessão distinta com mesmo peso pode ser registrada.
- Salvar a primeira pesagem válida do dia atualiza dashboard e tendências sem ação manual; novas sessões do mesmo dia são salvas como avulsas por padrão. Reclassificar ou excluir atualiza os indicadores; avulsa fica fora das tendências padrão.
- Sem dados de um dia não há preenchimento artificial; teste com perfis fictícios e capturas anonimizadas.
- O iPhone consegue consultar a aplicação pela rede local sem executar software BLE no navegador.
- A aplicação funciona integralmente sem integração Apple Health.

## Decisões em aberto
- Registro totalmente automático: aprovado. Política proposta para tendências: primeira sessão válida do dia como oficial, demais avulsas; revisar se desejado.
- Quais métricas experimentais serão visíveis por padrão (proposta: ocultas até opção explícita).
- Hospedagem definitiva no notebook ou desktop; SO e capacidade de execução contínua.
- Stack e armazenamento: ver ARCHITECTURE.md. Autenticação e HTTPS devem ser configuradas antes do uso de dados reais via LAN; acesso remoto opcional.
- Aparência, metas e prioridade do registro manual de cintura.
