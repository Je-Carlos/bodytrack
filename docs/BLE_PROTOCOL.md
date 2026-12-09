# Protocolo Bluetooth — Xiaomi XMTZC05HM

## Evidências e limite da investigação
Modelo Mi Body Composition Scale 2; nome observado MIBFS. Usuário confirmou recepção com notebook no quarto e balança no banheiro, e concordância do peso com o visor nas pesagens de teste. Uma captura de oito anúncios demonstrou peso estável, impedância e remoção. RSSI observado de -79 a -63 dBm. A BIA chegou cerca de 21,5 s após o primeiro peso estável; houve pacote instável entre os dois. O relógio interno indicava 1970-01-02; usar hora do receptor. Nenhuma nova bateria física exigida antes de implementar. Alcance do dongle desktop não testado; perda de anúncios/retransmissões em outros cenários não totalmente caracterizada. A captura real continha dados pessoais e endereço Bluetooth e não está neste pacote.

## Layout
Anúncios BLE, sem pareamento; service data `0000181b-0000-1000-8000-00805f9b34fb`, comprimento 13 bytes, campos multibyte little-endian, offsets base zero:

| Bytes | Interpretação |
|---|---|
| 0 | 0x02 kg; 0x03 lb (documentado, não testado fisicamente); 0x06 observado, peso não interpretado |
| 1 | flags: 0x02 impedância presente; 0x20 estável; 0x80 removido |
| 2–3 | ano |
| 4–8 | mês, dia, hora, minuto, segundo |
| 9–10 | inteiro de impedância em ohms |
| 11–12 | inteiro de peso |

Kg = raw/200. Para lb = raw/100 × 0.45359237. Impedância válida para parser inicial se flag presente e 0 < Z < 3000 (filtro técnico, não validação clínica). Formato desconhecido não produz peso; flag de remoção pode encerrar ciclo mesmo nesse formato. Filtrar identificador configurado e UUID. Não assumir que o nome BLE identifica exclusivamente a balança. Não confundir data interna com horário de pesagem.

## Consolidação
- Não persistir pacotes intermediários instáveis como pesagem. Peso estável é candidato, mesmo se surgir pacote instável depois.
- Uma sessão pode receber peso antes da impedância. Consolidar ao sair ou após timeout de inatividade configurável (60 s proposto), preservando peso válido; salvar uma vez. Impedância ausente = null, nunca herdar de outra sessão. Ignorar repetição isolada do pacote encerrado sem indício de novo ciclo.
- Novas sessões com peso igual devem ser aceitas. Identidade da sessão é diferente de identidade do peso. Se anúncios se perderem, deduplicação é best effort; não prometer recuperação quando host desligado.
- Horário UTC da primeira leitura estável válida; armazenar fuso local. Guardar pacote relevante e dados medidos sem sobrescrever valores brutos.

## Referências de implementação
- `../reference/ble-poc/`: protótipo previamente usado, não coletor de produção. Ele não filtra endereço, grava logs brutos e usa I/O no callback; não reproduzir essas limitações em produção.
- `../fixtures/ble_sessions.jsonl`: sequência inteiramente sintética, com padrão de flags e atraso inspirado no teste físico. Não é captura real.
- https://esphome.io/components/sensor/xiaomi_miscale/
- https://api-docs.esphome.io/xiaomi__miscale_8cpp_source
- https://bleak.readthedocs.io/en/latest/api/scanner.html
