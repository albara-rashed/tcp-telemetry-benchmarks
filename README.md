# TCP telemetry • compression under a freshness budget

How many bytes can a weather station save without waiting longer to send its readings? We replayed four numeric channels over TCP, holding the batch size constant within each comparison.

| Records/frame | Oldest wait at 1/min | Smallest format | Application bytes | JSON + zlib |
|---:|---:|---|---:|---:|
|1|0 min|Fixed / delta tie|262,080|707,338|
|5|4 min|Delta|117,009|259,675|
|15|14 min|Delta + zlib|91,517|146,568|
|60|59 min|Delta + Zstandard|56,273|98,930|

![Selected codecs: byte and CPU tradeoffs](tradeoffs.png)

At 15 records, delta + zlib saved **37.56%** against JSON + zlib (paired day bootstrap 95% interval 37.03–38.05%). It cost 6.78 vs 5.86 process CPU microseconds/record in this run. Plain delta was just 1,313 bytes larger across two weeks. At 60 records the two smallest options differed by only 532 bytes. These are descriptive winners, selected after comparison.

## Data and repeatability

Ubuntu/Linux, Python 3.12, system liblz4. From this directory:

    sudo apt-get install liblz4-1
    python -m pip install -r requirements.txt
    python -m unittest -v
    python analyze.py

The tests and figure work without private files. analyze.py rebuilds summary.csv and tradeoffs.png from daily.csv. To repeat raw measurements supply HTW Berlin 2017 minute weather CSV (external; not bundled). SHA-256 ec5ae3a37e5d59ea01381190cd1d7898657572ce748b6d1afce2ba63734daec9.

    python replay.py HTW_2017_1min.csv > daily.csv
    python link.py HTW_2017_1min.csv local > paced.csv
    python analyze.py

Use first and last 10,080 rows of 525,600. Day indices 0–6 then 7–13 are consecutive 1,440-row blocks within each window. Four columns in order: TAMB_THE1, PHI_HYG1, PATM_BAR1, VWI_ANE1. All selected values representable in tenths. Do not assume this for other periods. Tests exercise generated examples; the source file is required to reproduce raw traffic.

## What is measured

15 formats × 4 batch sizes × 14 day blocks, one pass each in seeded shuffled order. Each block opens one persistent loopback connection. Stop-and-wait; each frame includes a four-byte length plus one-byte reply. No timestamps or schema sent. Numeric equality checked on the receiver for every tuple before acknowledging. Counts exclude TCP/IP, TLS, retransmission and link overhead. No actual collection wait during replay.

JSON uses compact arrays; MessagePack and binary use double precision. Fixed stores signed 16-bit big-endian tenths. Delta starts each frame with one fixed tuple then zigzag, base-128 differences per channel. Compression resets per frame: zlib 6, Zstandard 3, LZ4 raw blocks with a known buffer limit. All are conventional baselines.

daily.csv reports nearest-rank frame latencies from encoding through validation and reply. Process CPU includes both threads and socket setup/teardown; not energy or embedded CPU. Implementation costs include Python and native library bindings. summary.csv averages equal-size daily CPU measurements. Intervals resample seven paired days with replacement within each week, 10,000 draws, seed 42. They describe sensitivity to sampled days, not annual variation, independent machines or timing uncertainty. Adjacent days may correlate.

## Link sensitivity

paced.csv: six methods × 30 successive 15-record frames × three profiles. Local TCP, receiver sleeps before reply for added RTT plus application bits divided by target bit rate. Includes re-encoding on receiver for validation. No kernel shaping, packet loss, contention or real WAN. Small timing differences may reflect jitter.

| Mbps / added RTT | JSON + zlib median | Delta + zlib median |
|---|---:|---:|
|0.1 / 5 ms|14.056 ms|11.038 ms|
|1 / 50 ms|51.330 ms|50.963 ms|
|10 / 0 ms|0.242 ms|0.221 ms|

## Optional two-host run

Use two trusted machines on a private network with identical input, libraries and code. Replace HOST_IP with the server's private address. Start server first; TCP port 8542, one client, no authentication or encryption.

    python link.py HTW_2017_1min.csv server HOST_IP
    python link.py HTW_2017_1min.csv client HOST_IP > peer.csv

Peer mode has no injected delays (zero fields mean disabled). Its protocol was tested on loopback only. No two-host measurements are claimed.
