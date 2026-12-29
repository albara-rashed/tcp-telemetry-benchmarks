"""Replay minute telemetry over a persistent loopback TCP connection."""
import csv
import random
import math
import socket
import struct
import sys
import time
from formats import CODECS, encode, decode
from concurrent.futures import ThreadPoolExecutor

FIELDS = ('TAMB_THE1', 'PHI_HYG1', 'PATM_BAR1', 'VWI_ANE1')
HEADER = struct.Struct('!I')


def read(sock, size):
    buf = bytearray()
    while len(buf) < size:
        part = sock.recv(size - len(buf))
        if not part:
            raise EOFError('incomplete frame')
        buf.extend(part)
    return bytes(buf)


def receive(listener, rows, codec, batch):
    with listener.accept()[0] as conn:
        conn.settimeout(10)
        for i in range(0, len(rows), batch):
            size, = HEADER.unpack(read(conn, 4))
            if size > 65536:
                raise ValueError('oversized frame')
            if decode(read(conn, size), codec) != rows[i:i+batch]:
                raise ValueError('round trip mismatch')
            conn.sendall(b'Y')


def replay(rows, codec, batch):
    cpu = time.process_time_ns()
    elapsed = []
    total = 0
    with socket.socket() as server, ThreadPoolExecutor(1) as pool:
        server.bind(('127.0.0.1', 0))
        server.listen()
        server.settimeout(10)
        with socket.create_connection(server.getsockname(), timeout=10) as client:
            task = pool.submit(receive, server, rows, codec, batch)
            for i in range(0, len(rows), batch):
                start = time.perf_counter_ns()
                data = encode(rows[i:i+batch], codec)
                client.sendall(HEADER.pack(len(data)) + data)
                if read(client, 1) != b'Y':
                    raise ValueError('bad acknowledgement')
                elapsed.append((time.perf_counter_ns()-start)/1000)
                total += len(data) + 5
            task.result()
    elapsed.sort()
    return [total, len(elapsed), (time.process_time_ns()-cpu)/1000/len(rows), *[elapsed[math.ceil(p*len(elapsed))-1] for p in (.5,.95,.99)]]


def load(path):
    with open(path) as f:
        rows = [tuple(float(row[k]) for k in FIELDS) for row in csv.DictReader(f)]
    if not rows or not all(math.isfinite(v) for row in rows for v in row):
        raise ValueError('expected finite readings')
    return rows


if __name__ == '__main__':
    rows = load(sys.argv[1])
    if len(rows) < 20160:
        raise ValueError('need two disjoint weeks')
    out = csv.writer(sys.stdout)
    out.writerow('day codec batch bytes frames cpu_us_per_row p50_us p95_us p99_us'.split())
    jobs = [(day, c, b) for day in range(14) for c in CODECS for b in (1,5,15,60)]
    random.Random(17).shuffle(jobs)
    sample = rows[:10080] + rows[-10080:]
    for day, codec, batch in jobs:
        segment = sample[1440*day:1440*(day+1)]
        out.writerow([day,codec,batch,*replay(segment,codec,batch)])
