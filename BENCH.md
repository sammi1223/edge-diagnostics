# Bench guide · Rev A

The experiment asks whether an increase in bus loading coincides with sensor checksum failures. Start with a short harness. Change one variable at a time and keep the original capture.

## Assemble the fixture

[Open the board in KiCad](fixture.kicad_pcb). The 50 × 24 mm through-hole interposer is passive. The ESP32 supplies power and the sensor module provides its own local decoupling. Verify footprint dimensions, connector orientation, clearances and drill tolerances against the parts in hand before ordering.

| Part | Quantity | Specification |
| --- | ---: | --- |
| Controller | 1 | Original ESP32 DevKit with GPIO21/22 and BLE |
| Sensor | 1 | 3.3 V-compatible SHT31-D breakout at 0x44 |
| J1, J2 | 2 | 1×4 straight header, 2.54 mm pitch |
| JP1, JP2 | 2 each | 1×2 header and removable shunt, 2.54 mm pitch |
| R1, R2 | 2 optional | 4.7 kΩ axial, 7.62 mm lead spacing, body length ≤ 5 mm |
| Harness | 1 | Four short leads per side, plus USB to the ESP32 |

Use the square pad as pin 1. Both headers have the same ordering. Wire by the signal names on the breakout since module layouts vary.

| J1 pin | ESP32 | Path | J2 pin | Sensor |
| --- | --- | --- | --- | --- |
| 1 | 3V3 | Direct | 1 | VDD |
| 2 | GPIO21 | JP1, R1 pulls host side to 3V3 | 2 | SDA |
| 3 | GPIO22 | JP2, R2 pulls host side to 3V3 | 3 | SCL |
| 4 | GND | Direct | 4 | GND |


Check for pull-ups already fitted on the module. Populate R1/R2 only as needed and account for parallel resistance. Keep both shunts installed for normal operation. Disconnect USB and all other power before resistance checks or shunt changes. Use 3.3 V logic only. Do not feed the board from two supplies.

Regenerate the layout using `python3 fixture.py` from the repository root. This overwrites the board file. The generator checks endpoint connectivity. KiCad DRC checks the board geometry separately. The repository has no production fabrication sign-off.

## Flash and collect

Install PlatformIO Core in an isolated environment. Run `pio run` to compile both targets. Set a distinct node number in [esp32.cpp](esp32.cpp) for each board.

**USB serial** — Start with the Wi-Fi build and leave the credentials header absent. Run `pio run -e wifi -t upload` and `pio device monitor -b 115200`. Save the 40-character hex lines into a text file and import them with `python3 gateway.py --db run.sqlite < capture.txt`. Boot messages outside the format are skipped.

**Wi-Fi** — Create the ignored local file `wifi_local.h` with these three string macros. Replace the example address with the receiver's LAN address. Keep credentials and compiled binaries out of version control.

```cpp
#define EDGE_SSID "your-lab-ssid"
#define EDGE_PASSWORD "your-lab-password"
#define EDGE_GATEWAY "192.0.2.10"
```

Upload the Wi-Fi target again. On the receiver run `python3 gateway.py --bind RECEIVER_IPV4 --db run.sqlite`. Allow UDP 9707 only on a trusted test network. Each sample is sent once. Serial output continues while the network is down.

**Bluetooth LE** — Run `pio run -e ble -t upload`. Install Bleak with `python3 -m pip install bleak` in a virtual environment. Scan for Edge-07 with the OS Bluetooth tools and use the device address or platform UUID in `python3 ble_capture.py ADDRESS | python3 gateway.py --db run.sqlite`. Restart the client after a disconnect. The two radio builds are alternatives. Neither provides application-level authentication or encryption.

## Understand a capture

All unsigned fields use network byte order. The only signed field is temperature.

| Offset | Bytes | Value |
| ---: | ---: | --- |
| 0 | 1 | Version 1 |
| 1 | 1 | 0 valid, 1 bus failure, 2 sensor CRC, 3 out of range |
| 2 | 2 | Node number |
| 4 | 4 | Random boot identifier |
| 8 | 4 | Sequence within boot, starting at zero |
| 12 | 2 | Signed hundredths of °C |
| 14 | 2 | Hundredths of %RH |
| 16 | 2 | Consecutive failures, saturating at 65535 |
| 18 | 2 | CRC-16/CCITT-FALSE of bytes 0–17 |

Fault frames carry zero measurement fields, stored as SQL NULL. A checksum detects accidental damage. It cannot establish sender identity. Boot identifiers can collide. Sequence gaps are counted between the lowest and highest observed values within a boot. A gap may close after reordering. The analysis assumes no wrap and cannot infer missing first or last packets.

Find captures with `sqlite3 run.sqlite 'SELECT node,boot,status,count(*) FROM frames GROUP BY node,boot,status;'`. Use one boot per experiment. For a software rehearsal the following commands use the synthetic node, boot and probe values.

```sh
make build/replay
build/replay crc | python3 gateway.py --db rehearsal.sqlite
python3 lab.py --db rehearsal.sqlite --node 7 --boot 42 --rail-v 3.29 --rise-ns 1510 --sda-ohm 0.4
```

## Test the slow-edge hypothesis

1. **Power off.** Disconnect the controller and sensor. Zero the meter leads and check SDA continuity across the fitted JP1. Record ohms. Check SCL across JP2 separately. A value above 10 Ω is a fixture investigation threshold.
2. **Restore power.** Measure the minimum J2 rail under load relative to J2 ground. This experiment uses 3.1–3.5 V as a screening band around a nominal 3.3 V supply. It is a project limit.
3. **Measure SDA.** Use a low-capacitance 10× probe and short ground return at J2. Record 30–70% rise time at 100 kHz. At 3.3 V the crossings are 0.99 V and 2.31 V. Include probe loading when estimating capacitance.
4. **Compare runs.** Capture at least 100 attempts on each harness and repeat the original setup. Keep firmware, supply, probe and pull-ups constant. Record attempts, bad sensor CRCs, gaps, minimum rail and worst observed rise time. Compare errors per attempt because backoff changes elapsed time.
5. **Try to disprove it.** A repeatable drop below 1,000 ns alongside fewer CRC errors supports a loading hypothesis. If timing improves and failures persist, investigate address selection, connectors, clock quality and local supply noise. If only packet gaps change, compare serial and gateway captures first.

For a first-order RC model, rise time ≈ 0.8473 × R × C. At an effective 4.7 kΩ, 1,510 ns implies about 379 pF. The modeled baseline of 380 ns implies about 95 pF. Both are estimates. The synthetic replay injects faults directly and cannot establish causation.

## References

- [Sensirion SHT3x-DIS data sheet](https://sensirion.com/media/documents/213E6A3B/63A5A569/Datasheet_SHT3x_DIS.pdf) covers the single-shot command, CRC vector and conversion equations.
- [TI I²C bus pull-up resistor calculation](https://www.ti.com/lit/an/slva689/slva689.pdf) explains the rise-time equation and timing limits.
- [Ollama generate API](https://docs.ollama.com/api/generate) documents the local JSON generation interface.
