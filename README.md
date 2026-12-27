# Edge Diagnostics

[![Verify](https://github.com/sammi1223/edge-diagnostics/actions/workflows/verify.yml/badge.svg)](https://github.com/sammi1223/edge-diagnostics/actions/workflows/verify.yml)
**ESP32 · C++ · Python · KiCad · SQLite · Ollama**

An environmental monitor sends six packets. All six arrive intact. Three contain unusable readings. **Where would you put the scope probe first?**

![Simulated SDA transitions with 30 and 70 percent crossings. The baseline rises in 380 ns and the long-cable case takes 1,510 ns.](trace.svg)

The ESP32 verifies the sensor's checksum before transmitting. The gateway checks a second checksum around the packet. That distinction lets us narrow this case to the sensor side, then test whether the SDA line rises too slowly. The graph shows modeled RC curves from the two synthetic cases.

## Run the investigation

Use Python 3.10+, Make and a C++11 compiler on Linux, macOS or WSL. The default experiment runs offline with the Python standard library.

```sh
git clone https://github.com/sammi1223/edge-diagnostics.git
cd edge-diagnostics
make demo
make test
```

The demo compiles the same decoder and packet encoder used by the ESP32. Look for **3 bad sensor CRCs**, **0 sequence gaps** and **1,510 ns** in the report. The recommended experiment is to shorten the cable and measure again. A slow edge alone cannot identify the faulty component.

Try `python3 lab.py missing-probe` next. With the rise time removed, the correct decision changes to **review**. Use `make scenarios` to see all eight cases.

## Six parts of the investigation

| Project | Engineering decision | Start here |
| --- | --- | --- |
| 01 · Sensor firmware | Check both SHT31 words, suppress stale values and cap retry delays at 32 s. | [Driver](sensor.hpp) · [ESP32 loop](esp32.cpp) |
| 02 · Wireless telemetry | Share one 20-byte format across Wi-Fi UDP, BLE notifications and serial. | [Wire format](packet.hpp) · [BLE client](ble_capture.py) |
| 03 · Gateway | Keep duplicate delivery, conflicting payloads and genuine reboots distinct in SQLite. | [Ingest path](gateway.py) |
| 04 · PCB troubleshooting | Open either bus line independently and compare both sides of the break. | [KiCad layout](fixture.kicad_pcb) · [Bench guide](BENCH.md) |
| 05 · Fault injection | Corrupt a sensor word before encoding, or drop a packet after encoding. Compare the signatures. | [C++ replay](replay.cpp) · [Cases](lab.py) |
| 06 · Multi-agent triage | Ask an analyst for a hypothesis and a skeptical reviewer for a verdict. Reject unsupported recommendations. | [Agents](agents.py) · [Evidence rules](diagnostics.py) · [Tests](test_lab.py) |

## What changes the decision?

| Synthetic case | Evidence | Next step |
| --- | --- | --- |
| Baseline | Six good samples | Retain a comparison capture |
| Long cable | CRC failures and slow SDA rise | Shorten the cable and repeat |
| Open jumper | Bus errors and high SDA resistance | Inspect JP1 with power removed |
| Supply dip | 2.84 V at the sensor | Check power integrity first |
| Lost packet | Missing sequence number | Compare with serial output |
| Missing probe | CRC failures without rise time | Request a scope capture |
| Conflicting | Slow edge and sequence gap | Investigate both layers separately |
| Invalid temperature | Valid checksum outside the accepted range | Check raw conversion against a reference |

## Run the optional AI review

With Ollama running locally, substitute an installed model tag in this command.

```sh
python3 lab.py long-cable --model YOUR_MODEL_TAG
python3 lab.py all --model YOUR_MODEL_TAG
```

The analyst sees the measurements and evidence vocabulary. The reviewer sees the proposal and a predefined next test. Each role gets a separate model call. Python checks the proposed label, exact evidence keys and a strict boolean verdict. The model cannot issue commands or change the device. Missing evidence, multiple competing explanations, invalid replies and timeouts route the case to human review.

The offline path uses rules alone. The tests use controlled model responses. Eight scenario matches measure regression behavior on designed examples, not accuracy on field failures.

## Reproduce it on hardware

The [bench guide](BENCH.md) includes wiring, board components, how to capture a boot over each transport, and an A/B experiment with a falsification criterion. [GitHub Actions](https://github.com/sammi1223/edge-diagnostics/actions) tracks the host suite, firmware builds and KiCad checks separately.

**Validation boundary** — All supplied readings are synthetic. Physical assembly, radio performance, live-model judgment and oscilloscope measurements still need independent validation.
