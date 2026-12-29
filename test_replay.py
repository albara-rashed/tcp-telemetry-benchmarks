import unittest
import socket
import io
import contextlib
from concurrent.futures import ThreadPoolExecutor
from formats import CODECS, encode, decode
from replay import replay
from link import serve, client


class Checks(unittest.TestCase):
    rows = [(-9.1,100.,1000.,0.), (30.,0.,980.,19.8)]*225

    def test_all_formats(self):
        for c in CODECS:
            with self.subTest(codec=c):
                self.assertEqual(decode(encode(self.rows[:60],c),c),self.rows[:60])
                self.assertEqual(replay(self.rows[:7],c,5)[1],2)

    def test_precision(self):
        for c in ('fixed','delta'):
            with self.assertRaises(ValueError):
                encode([(0.01,0.,0.,0.)],c)

    def test_truncation(self):
        with self.assertRaises(ValueError):
            decode(encode(self.rows[:2],'delta')[:-1],'delta')

    def test_frame(self):
        self.assertEqual(replay(self.rows[:3],'binary',2)[0],106)

    def test_peer_protocol(self):
        with socket.socket() as listener, ThreadPoolExecutor(1) as pool:
            listener.bind(('127.0.0.1',0))
            listener.listen()
            task = pool.submit(serve,listener,self.rows,False)
            with contextlib.redirect_stdout(io.StringIO()) as stream:
                client(listener.getsockname(),self.rows,False)
            task.result()
            self.assertEqual(len(stream.getvalue().splitlines()),181)
