# BodyTrack — Fase 1: teste BLE

Prova de conceito para Xiaomi Mi Body Composition Scale 2 (XMTZC05HM). Não requer pareamento. Não é um aplicativo de saúde final.

## Windows (PowerShell)

Com Python 3.10+ instalado e Bluetooth ativado, abra o terminal na pasta extraída:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scale_test.py
```

Se `python` não for reconhecido, tente `py -3` no primeiro comando ou instale Python pelo site oficial https://www.python.org/downloads/.

## Linux (Ubuntu)

```bash
sudo apt install python3-venv bluez
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scale_test.py
```

Verifique `bluetoothctl show` caso o adaptador não seja reconhecido. O serviço Bluetooth deve estar ativo.

## Procedimento

1. Feche o Zepp Life e, se necessário, desative temporariamente o Bluetooth do iPhone em Ajustes.
2. Deixe o notebook perto da balança (0,5 a 1 m).
3. Inicie o script e suba descalço na balança. Aguarde a conclusão da bioimpedância.
4. Confirme se o peso estável corresponde ao visor e se a impedância foi recebida.
5. Encerre com Ctrl+C. O arquivo capturas.jsonl contém os anúncios recebidos e pode incluir pacotes repetidos, instáveis e de outros dispositivos com o mesmo UUID. Não é um histórico de pesagens validado.
6. Repita no PC, com a balança no local habitual, para testar a distância.

O log contém endereço Bluetooth e dados corporais; não publique sem revisar. Não há upload automático.

## Testes unitários (sem balança)

Windows: `.\.venv\Scripts\python.exe -m unittest -v`
Linux: `.venv/bin/python -m unittest -v`

## Referências

- https://esphome.io/components/sensor/xiaomi_miscale/
- https://api-docs.esphome.io/xiaomi__miscale_8cpp_source
- https://bleak.readthedocs.io/en/latest/api/scanner.html

O decodificador foi testado com pacotes sintéticos, não com hardware físico. O scanner depende de BLE e do suporte do sistema operacional.
