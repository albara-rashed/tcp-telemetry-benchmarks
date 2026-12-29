"""Paced application replay, not kernel network shaping. Use trusted peers only."""
import argparse
import csv
import socket
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from replay import read, HEADER, load
from formats import encode, decode

METHODS = ('json','json-zlib','fixed','delta','delta-zlib','delta-zstd')


def trials(rows, paced):
    for mbps, rtt in ([(.1, 5), (1, 50), (10, 0)] if paced else [(0, 0)]):
        for codec in METHODS:
            for i in range(30):
                yield mbps, rtt, codec, rows[i*15:i*15+15]


def serve(listener, rows, paced):
    with listener.accept()[0] as s:
        s.settimeout(15)
        for speed, delay, codec, expected in trials(rows, paced):
            n, = HEADER.unpack(read(s, 4))
            if n > 4096:
                raise ValueError('frame too large')
            data = read(s, n)
            if data != encode(expected, codec) or decode(data, codec) != expected:
                raise ValueError('different data or codec version')
            if paced:
                time.sleep(delay/1000 + 8*(5+n)/(speed*1e6))
            s.sendall(b'Y')


def client(address, rows, paced):
    out = csv.writer(sys.stdout)
    out.writerow('mode mbps added_rtt_ms codec frame bytes elapsed_ms'.split())
    with socket.create_connection(address, timeout=15) as s:
        for i, (speed, delay, codec, segment) in enumerate(trials(rows, paced)):
            start = time.perf_counter_ns()
            data = encode(segment, codec)
            s.sendall(HEADER.pack(len(data))+data)
            if read(s, 1) != b'Y':
                raise ValueError('bad response')
            out.writerow(['paced' if paced else 'peer',speed,delay,codec,i%30,
                          5+len(data),(time.perf_counter_ns()-start)/1e6])


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('path')
    p.add_argument('mode', choices=['local','server','client'])
    p.add_argument('host', nargs='?', default='127.0.0.1')
    args = p.parse_args()
    rows = load(args.path)[:450]
    if len(rows) < 450:
        p.error('need 450 readings')
    if args.mode == 'client':
        client((args.host, 8542), rows, False)
    else:
        local = args.mode == 'local'
        with socket.socket() as listener, ThreadPoolExecutor(1) as pool:
            listener.bind(('127.0.0.1',0) if local else (args.host,8542))
            listener.listen(1)
            listener.settimeout(120)
            task = pool.submit(serve, listener, rows, local)
            if local:
                client(listener.getsockname(), rows, True)
            task.result()
