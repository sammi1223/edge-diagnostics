"""One ingest path for serial captures, BLE notifications and UDP datagrams."""
import argparse
import binascii
import socket
import sqlite3
import struct
import sys
from dataclasses import dataclass

WIRE = struct.Struct(">BBHIIhHHH")
STATUS = ("ok", "bus_error", "bad_crc", "out_of_range")


@dataclass(frozen=True)
class Reading:
    node: int
    boot: int
    seq: int
    status: str
    celsius: float | None
    humidity: float | None
    failures: int


def decode(raw: bytes) -> Reading:
    if len(raw) != WIRE.size:
        raise ValueError("length")
    ver, status, node, boot, seq, temp, rh, failures, crc = WIRE.unpack(raw)
    if binascii.crc_hqx(raw[:-2], 0xffff) != crc:
        raise ValueError("frame_crc")
    if ver != 1 or status >= len(STATUS):
        raise ValueError("protocol")
    if status and (temp or rh or not failures):
        raise ValueError("fault_payload")
    if not status and (failures or not -4000 <= temp <= 12500 or rh > 10000):
        raise ValueError("measurement")
    return Reading(node, boot, seq, STATUS[status], None if status else temp / 100,
                   None if status else rh / 100, failures)


def database(path=":memory:"):
    db = sqlite3.connect(path)
    db.execute("""CREATE TABLE IF NOT EXISTS frames(
        node INTEGER, boot INTEGER, seq INTEGER, status TEXT, celsius REAL,
        humidity REAL, failures INTEGER, raw BLOB, received TEXT DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(node,boot,seq))""")
    return db


def ingest(db, raw: bytes) -> str:
    sample = decode(raw)
    key = sample.node, sample.boot, sample.seq
    with db:
        inserted = db.execute(
            """INSERT INTO frames(node,boot,seq,status,celsius,humidity,failures,raw)
               VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(node,boot,seq) DO NOTHING""",
            (*key, sample.status, sample.celsius, sample.humidity, sample.failures, raw))
        if inserted.rowcount:
            return sample.status
        original, = db.execute(
            "SELECT raw FROM frames WHERE node=? AND boot=? AND seq=?", key).fetchone()
        if original != raw:
            raise ValueError("identity_conflict")
        return "duplicate"


def consume(db, raw):
    try:
        print(ingest(db, raw), raw.hex(), flush=True)
    except ValueError as exc:
        print("rejected", exc, file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", help="listen on this trusted IPv4 interface, UDP 9707")
    parser.add_argument("--db", default="edge.sqlite")
    args = parser.parse_args()
    db = database(args.db)
    try:
        if args.bind:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.bind((args.bind, 9707))
                while True:
                    raw, _ = sock.recvfrom(WIRE.size + 1)
                    consume(db, raw)
        else:
            for line in sys.stdin:
                try:
                    raw = bytes.fromhex(line)
                except ValueError:
                    print("skipped non-hex line", file=sys.stderr)
                    continue
                consume(db, raw)
    finally:
        db.close()


if __name__ == "__main__":
    main()
