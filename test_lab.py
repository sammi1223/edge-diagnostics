import binascii
import io
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

import agents
import ble_capture
import diagnostics
import fixture
import gateway
import lab


def packet(status=0, seq=0, boot=42, temp=-125, rh=5000, failures=0, version=1):
    body = gateway.WIRE.pack(version, status, 7, boot, seq, temp, rh, failures, 0)[:-2]
    return body + binascii.crc_hqx(body, 0xffff).to_bytes(2, "big")


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.db = gateway.database()
        self.addCleanup(self.db.close)

    def test_device_bytes(self):
        lines = subprocess.check_output([lab.REPLAY, "crc"], text=True).splitlines()
        self.assertEqual(bytes.fromhex(lines[0]), packet(temp=2500))
        decoded = [gateway.decode(bytes.fromhex(s)) for s in lines]
        self.assertEqual([r.failures for r in decoded], [0, 0, 1, 2, 3, 0])
        self.assertIsNone(decoded[3].celsius)
        self.assertIsNone(decoded[3].humidity)

    def test_signed_temperature(self):
        self.assertEqual(gateway.decode(packet()).celsius, -1.25)

    def test_single_bit_damage(self):
        for i in range(160):
            raw = bytearray(packet())
            raw[i // 8] ^= 1 << (i % 8)
            with self.assertRaisesRegex(ValueError, "frame_crc"):
                gateway.ingest(self.db, raw)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM frames").fetchone()[0], 0)

    def test_invalid_semantics(self):
        for raw in [packet()[:-1], packet() + b"x", packet(status=8), packet(version=0),
                    packet(status=1), packet(rh=10001), packet(failures=1), packet(temp=-4001)]:
            with self.assertRaises(ValueError):
                gateway.decode(raw)

    def test_redelivery_and_reboot(self):
        self.assertEqual(gateway.ingest(self.db, packet()), "ok")
        self.assertEqual(gateway.ingest(self.db, packet()), "duplicate")
        self.assertEqual(gateway.ingest(self.db, packet(boot=43)), "ok")

    def test_collision_preserves_original(self):
        gateway.ingest(self.db, packet())
        with self.assertRaisesRegex(ValueError, "identity_conflict"):
            gateway.ingest(self.db, packet(temp=11))
        self.assertEqual(self.db.execute("SELECT raw FROM frames").fetchone()[0], packet())

    def test_reordering_closes_gap(self):
        for seq, gaps in [(4, 0), (2, 1), (3, 0)]:
            gateway.ingest(self.db, packet(seq=seq))
            self.assertEqual(diagnostics.telemetry(self.db, 7, 42)["gaps"], gaps)

    def test_ble_hex_bridge(self):
        with patch("sys.stdout", new_callable=io.StringIO) as out:
            ble_capture.output(None, packet())
        self.assertEqual(bytes.fromhex(out.getvalue()), packet())


class FixtureTests(unittest.TestCase):
    def test_generated_board(self):
        self.assertEqual(fixture.board(), Path("fixture.kicad_pcb").read_text())

    def test_broken_trace(self):
        with patch.object(fixture, "ROUTES", fixture.ROUTES[:-1]):
            with self.assertRaisesRegex(ValueError, "SCL_SENSOR"):
                fixture.validate()

    def test_split_sda_scl(self):
        parts = fixture.PARTS
        for i, ref in [(1, "JP1"), (2, "JP2")]:
            nets = [parts[j][1][i][2] for j in ("J1", "J2")]
            self.assertNotEqual(*nets)
            self.assertEqual(nets, [p[2] for p in parts[ref][1]])

    def test_rise_estimate(self):
        self.assertAlmostEqual(diagnostics.estimate_pf(1510, 4700), 379.2, delta=0.1)

    def test_invalid_measurements(self):
        for v in [True, -1, float("inf"), float("nan"), "3300"]:
            with self.assertRaises(ValueError):
                diagnostics.electrical(v)

    def test_boundary_and_unknown(self):
        for rise in (None, 1000):
            facts = diagnostics.electrical(3.3, rise) | {"bad_crc": 1}
            self.assertEqual(agents.triage(facts)["decision"], "review")

    def test_cases(self):
        for name, (_, _, expected) in lab.CASES.items():
            with self.subTest(case=name):
                self.assertEqual(lab.replay(name)["decision"], expected)


class AgentTests(unittest.TestCase):
    proposal = {"label": "slow_edge", "cite": ["bad_crc", "rise_ns", "rail_v"]}
    vote = {"label": "slow_edge", "approve": True}

    def run_roles(self, *answers):
        it = iter(answers)
        return lab.replay("long-cable", lambda *_: next(it))

    def test_agreement(self):
        result = self.run_roles(self.proposal, self.vote)
        self.assertEqual(len(result["trace"]), 2)
        self.assertEqual(result["decision"], "slow_edge")

    def test_wrong_label(self):
        report = self.run_roles(dict(self.proposal, label="rail"))
        self.assertEqual(report["decision"], "review")

    def test_missing_citation(self):
        self.assertEqual(self.run_roles(dict(self.proposal, cite=[]))["decision"], "review")

    def test_untrusted_action(self):
        report = self.run_roles(dict(self.proposal, action="replace sensor"))
        self.assertNotIn("replace sensor", str(report))

    def test_veto_and_string_boolean(self):
        for value in (False, "true", 1):
            report = self.run_roles(self.proposal, dict(self.vote, approve=value))
            self.assertEqual(report["decision"], "review")

    def test_model_failure(self):
        with patch("agents.urlopen", side_effect=TimeoutError):
            report = lab.replay("long-cable", agents.ollama("mock"))
        self.assertEqual(report["decision"], "review")

    def test_ollama_contract(self):
        def respond(request, timeout):
            request_data = json.loads(request.data)
            self.assertEqual(request_data["format"], "json")
            self.assertFalse(request_data["stream"])
            answer = self.proposal if "analyst" in request_data["system"] else self.vote
            return io.BytesIO(json.dumps({"done": True, "response": json.dumps(answer)}).encode())
        with patch("agents.urlopen", side_effect=respond) as mock:
            report = lab.replay("long-cable", agents.ollama("mock"))
        self.assertEqual(report["decision"], "slow_edge")
        self.assertEqual(mock.call_count, 2)

    def test_conflict_skips_model(self):
        self.assertEqual(lab.replay("conflicting", self.fail)["reason"], "ambiguous")
