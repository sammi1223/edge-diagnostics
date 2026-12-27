"""Optional BLE central. Pipe stdout into gateway.py."""
import asyncio
import sys

UUID = "d4460002-82fb-41ce-885e-6ccaf1947582"


def output(_sender, data):
    print(data.hex(), flush=True)


async def capture(address):
    from bleak import BleakClient

    disconnected = asyncio.Event()
    async with BleakClient(address, disconnected_callback=lambda _: disconnected.set()) as client:
        await client.start_notify(UUID, output)
        await disconnected.wait()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python3 ble_capture.py DEVICE_ADDRESS_OR_UUID")
    asyncio.run(capture(sys.argv[1]))
