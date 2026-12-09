import asyncio
import json
from datetime import datetime
from pathlib import Path

SCALE_UUID = '0000181b-0000-1000-8000-00805f9b34fb'
LOG = Path(__file__).with_name('capturas.jsonl')


def decode(data):
    if len(data) != 13:
        return None
    unit, flags = data[:2]
    raw_weight = int.from_bytes(data[11:13], 'little')
    factor = {0x02: 0.005, 0x03: 0.00453592}.get(unit)
    stable = bool(flags & 0x20)
    removed = bool(flags & 0x80)
    raw_impedance = int.from_bytes(data[9:11], 'little')
    impedance = raw_impedance if flags & 0x02 and 0 < raw_impedance < 3000 else None
    return {
        'weight_kg': round(raw_weight * factor, 3) if factor is not None else None,
        'stable': stable,
        'removed': removed,
        'impedance_ohm': impedance,
    }


def on_detection(device, advertisement):
    data = advertisement.service_data.get(SCALE_UUID)
    if data is None:
        return
    reading = decode(data)
    record = {
        'received_at': datetime.now().astimezone().isoformat(timespec='milliseconds'),
        'address': device.address,
        'name': advertisement.local_name or device.name,
        'rssi_dbm': advertisement.rssi,
        'raw_hex': data.hex(),
        'reading': reading,
    }
    with LOG.open('a', encoding='utf-8') as f:
        f.write(json.dumps(record, ensure_ascii=False) + '\n')
    print(f"[{record['received_at']}] {device.address} | RSSI {advertisement.rssi} dBm | {data.hex()}", flush=True)
    if reading is None:
        print(f'  Formato inesperado: {len(data)} bytes', flush=True)
        return
    if reading['removed']:
        print('  Carga removida', flush=True)
    elif not reading['stable']:
        print(f"  Peso em estabilizacao: {reading['weight_kg']} kg", flush=True)
    else:
        print(f"  PESO ESTAVEL: {reading['weight_kg']} kg", flush=True)
        if reading['impedance_ohm'] is not None:
            print(f"  IMPEDANCIA: {reading['impedance_ohm']} ohms", flush=True)
        else:
            print('  Impedancia ainda indisponivel', flush=True)


async def main():
    from bleak import BleakScanner

    print('BodyTrack - teste BLE da Xiaomi Mi Body Composition Scale 2', flush=True)
    print(f'Log: {LOG}', flush=True)
    print('Aguardando pesagem. CTRL+C para encerrar.', flush=True)
    async with BleakScanner(detection_callback=on_detection):
        while True:
            await asyncio.sleep(1)


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print('\nTeste encerrado.')
    except Exception as exc:
        raise SystemExit(f'Falha ao executar o scanner: {exc}') from exc
