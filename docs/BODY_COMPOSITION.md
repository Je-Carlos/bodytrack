# BodyTrack — Especificação de composição corporal (v0.2)

Status: proposta de pré-desenvolvimento, não implementação clínica. Este adendo substitui a preferência anterior por fórmulas legadas do Zepp Life e a bateria extensa de testes físicos; o Bluetooth foi considerado suficiente para o MVP pelo usuário. Não contém medições pessoais.

## Decisões

- Medir e armazenar peso e impedância bruta, independentemente de fórmulas. Altura, idade no momento da medição e sexo usado pelo modelo pertencem ao perfil, com snapshot da entrada.
- IMC e gasto energético de repouso (GER) podem ser obtidos sem impedância. Gordura e massa livre de gordura por BIA são estimativas experimentais, nunca medições diretas.
- Não oferecer massa muscular, água, massa óssea, proteína, gordura visceral ou idade metabólica como resultados automáticos no MVP: não há validação suficiente com as entradas disponíveis. Massa livre de gordura não equivale a músculo.
- Não reproduzir escores ou classificações proprietárias, nem manipular coeficientes para gerar valores mais agradáveis.

## Modelos

### BMI_V1
`BMI = weight_kg / (height_cm / 100)^2`. Resultado em kg/m². Não estima gordura corporal.

### MIFFLIN_ST_JEOR_1990_V1
`REE = 10*weight_kg + 6.25*height_cm - 5*age_years + c`, c = 5 (masculino), -161 (feminino). Unidade kcal/dia. População original: 498 adultos, 19–78 anos; calorimetria indireta. Não representa gasto diário total. Fonte: https://pubmed.ncbi.nlm.nih.gov/2305711/ ; revisão https://pubmed.ncbi.nlm.nih.gov/15883556/.

### WU_FOOT_TO_FOOT_2015_V1 — candidato experimental
`FFM = 13.055 + 0.204*weight_kg + 0.394*height_cm^2/impedance_ohm - 0.136*age_years + 8.125*s`, s = 1 masculino, 0 feminino.
`FM = weight_kg - FFM`; `BF_pct = 100*FM/weight_kg`.
Wu et al., Nutrition Journal 14:52 (2015), DOI 10.1186/s12937-015-0041-0, https://link.springer.com/article/10.1186/s12937-015-0041-0. BIA em pé, pé a pé, 50 kHz, DXA, população taiwanesa saudável, idade 16–75, IMC 15.8–43.1, R² 0.92, SEE 3.17 kg. Não validado nesta Xiaomi nem em brasileiros; frequência elétrica e comparabilidade do valor BLE não confirmadas. R² não é precisão individual; SEE não é intervalo de confiança individual. Não usar em produção como medida validada; se incluído no MVP, rotular experimental, manter opção de ocultar e verificar a compatibilidade elétrica antes de ativar por padrão. Não confundir resistência, reatância e magnitude de impedância.

### RFM_WOOLCOTT_2018_V1 — opcional, método independente
`BF_pct = 64 - 20*height_cm/waist_cm + 12*s`, s = 0 masculino, 1 feminino. Medir cintura no local anatômico do protocolo original; altura e cintura na mesma unidade. Não requer BIA. Não combinar automaticamente com Wu; armazenar séries separadas. Fonte: https://pubmed.ncbi.nlm.nih.gov/30030479/ ; https://www.nature.com/articles/s41598-018-29362-1 ; validação externa mexicana https://pmc.ncbi.nlm.nih.gov/articles/PMC6938316/.

## Critérios de aceitação e fixtures sintéticas

Perfil A: 80 kg, 175 cm, 25 anos, masculino, 410 Ω, cintura hipotética 85 cm.
- IMC: 26.1224489796
- GER: 1773.75 kcal/dia
- Wu FFM: 63.5298780488 kg; FM: 16.4701219512 kg; BF: 20.5876524390%
- RFM: 22.8235294118%
- Ausência de impedância: Wu e métricas derivadas null; IMC e GER disponíveis. Sem cintura: RFM null.
- Valores ausentes, não finitos, zero/negativos nas entradas físicas, FFM fora de (0, peso) ou BF fora de (0,100): retornar indisponível com motivo; não limitar artificialmente o resultado.
- Para modelos com faixa etária/IMC, sinalizar fora do domínio e não produzir resultado por padrão. MVP para adultos; restringir Wu a 18–75 anos e Mifflin a 19–78. A faixa da amostra não garante validade para todas as pessoas.
- Conservar precisão interna; arredondar só para exibição (peso conforme resolução da balança; BF estimado em percentual inteiro, massa estimada em kg inteiro ou com rótulo de estimativa; GER inteiro). Não prometer precisão a partir de casas decimais.
- Registrar modelo/versão, entradas, unidade, proveniência (medido/calculado/estimado), data de recebimento, status e motivo de indisponibilidade. Não alterar silenciosamente históricos após troca de modelo. Não apresentar estimativas experimentais como medidas clínicas.
- Acompanhar média móvel de peso de 7 dias usando pesagens oficiais; composição em tendências de várias semanas, sem interpretar pequenas oscilações isoladas como mudança de tecido. Padronizar horário, antes da refeição e exercício, após usar banheiro, hidratação habitual, pés descalços. Não exigir evacuação ou desidratação para registrar.

## Referências de limitações e seleção

- Revisão sistemática de equações BIA (2024): https://pmc.ncbi.nlm.nih.gov/articles/PMC11137940/ — ausência de equações pé a pé que atenderam os critérios estritos da revisão.
- Smart scales vs DXA (2021): https://pubmed.ncbi.nlm.nih.gov/33929337/ — três modelos, peso mais próximo do DXA que composição, não Xiaomi.
- Quinze aparelhos BIA vs modelo de quatro compartimentos: https://pmc.ncbi.nlm.nih.gov/articles/PMC10404482/ — desempenho longitudinal varia por dispositivo.
- Padrões metodológicos: https://ajcn.nutrition.org/article/S0002-9165%2826%2900092-4/fulltext.
- Equação de Kyle (2001): https://pubmed.ncbi.nlm.nih.gov/11312069/ — exige reatância, não disponível no BLE.
- Estudo brasileiro com equação de FFM: https://pubmed.ncbi.nlm.nih.gov/30269899/ — utiliza resistência e reatância; não transferir diretamente.
- Estudo brasileiro com Tanita BC-418: https://pmc.ncbi.nlm.nih.gov/articles/PMC12815710/ — tecnologia distinta, não aplicar coeficientes automaticamente.

## Pendência deliberada

Não há validação clínica do motor na balança específica nem calibração individual. Não exigir novos testes físicos para iniciar implementação. Se desejado futuramente, comparar medições em condições próximas com DXA, sem ajustar um modelo geral com um único exame. A escolha de fórmulas e do escopo pode ser revisada antes do desenvolvimento.
