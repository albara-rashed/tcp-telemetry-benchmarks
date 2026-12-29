"""Frame-local codecs. Fixed point requires exact numeric recovery."""
import ctypes as c
from ctypes.util import find_library
import json
import struct
import zlib
import msgpack
import zstandard as zstd

CODECS = ('json','binary','msgpack','binary-zlib','json-zlib','json-zstd',
          'json-lz4','fixed','fixed-zlib','fixed-zstd','fixed-lz4',
          'delta','delta-zlib','delta-zstd','delta-lz4')
ROW = struct.Struct('!4d')
SHORT = struct.Struct('!4h')
lz = c.CDLL(find_library('lz4') or 'liblz4.so.1')
for fn in (lz.LZ4_compress_default, lz.LZ4_decompress_safe):
    fn.argtypes = [c.c_char_p, c.c_void_p, c.c_int, c.c_int]
    fn.restype = c.c_int
compressor = zstd.ZstdCompressor(level=3)
decoder = zstd.ZstdDecompressor()


def block(data, unpack=False):
    buf = c.create_string_buffer(65536)
    fn = lz.LZ4_decompress_safe if unpack else lz.LZ4_compress_default
    n = fn(data, buf, len(data), len(buf))
    if n <= 0:
        raise ValueError('invalid LZ4 block')
    return buf.raw[:n]


def tenths(row):
    values = tuple(round(x*10) for x in row)
    if any(i/10 != x for i, x in zip(values, row)):
        raise ValueError('input cannot be represented in tenths')
    return values


def differences(rows):
    prev = tenths(rows[0])
    out = bytearray(SHORT.pack(*prev))
    for row in rows[1:]:
        cur = tenths(row)
        for x, y in zip(cur, prev):
            d = x-y
            u = 2*d if d >= 0 else -2*d-1
            while u >= 128:
                out.append(128 | (u & 127))
                u >>= 7
            out.append(u)
        prev = cur
    return bytes(out)


def restore(data):
    state = list(SHORT.unpack(data[:8]))
    yield tuple(state)
    i = 8
    while i < len(data):
        for j in range(4):
            u = shift = 0
            while True:
                if i >= len(data) or shift > 21:
                    raise ValueError('bad delta')
                b = data[i]
                i += 1
                u |= (b & 127) << shift
                if b < 128:
                    break
                shift += 7
            state[j] += (u >> 1) ^ -(u & 1)
        yield tuple(state)


def encode(rows, codec):
    base, _, comp = codec.partition('-')
    if base == 'json':
        raw = json.dumps(rows, separators=(',', ':')).encode()
    elif base == 'msgpack':
        raw = msgpack.packb(rows)
    elif base == 'binary':
        raw = b''.join(ROW.pack(*r) for r in rows)
    elif base == 'fixed':
        raw = b''.join(SHORT.pack(*tenths(r)) for r in rows)
    elif base == 'delta':
        raw = differences(rows)
    else:
        raise ValueError(base)
    if comp == 'zstd':
        return compressor.compress(raw)
    if comp == 'lz4':
        return block(raw)
    if comp == 'zlib':
        return zlib.compress(raw, 6)
    if comp:
        raise ValueError(comp)
    return raw


def decode(data, codec):
    base, _, comp = codec.partition('-')
    if comp == 'zstd':
        data = decoder.decompress(data)
    elif comp == 'lz4':
        data = block(data, True)
    elif comp == 'zlib':
        data = zlib.decompress(data)
    if base == 'json':
        return list(map(tuple, json.loads(data)))
    if base == 'msgpack':
        return list(map(tuple, msgpack.unpackb(data)))
    if base == 'binary':
        return list(ROW.iter_unpack(data))
    values = restore(data) if base == 'delta' else SHORT.iter_unpack(data)
    return [tuple(x/10 for x in r) for r in values]
