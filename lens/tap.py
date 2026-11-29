"""Harvest Lens: passive tap.

A transparent TCP relay that copies both directions of each connection to a
capture file without altering a byte, standing in for a network mirror (SPAN)
port. In production the same parser runs on mirrored traffic or Zeek/pcap
exports instead.
"""
import asyncio
import base64
import json
import os
import time


class Tap:
    def __init__(self, name, listen_port, target_port, outdir):
        self.name, self.lp, self.tp, self.outdir = name, listen_port, target_port, outdir
        self.count = 0
        os.makedirs(outdir, exist_ok=True)

    async def handle(self, cr, cw):
        self.count += 1
        idx = self.count
        sr, sw = await asyncio.open_connection("127.0.0.1", self.tp)
        c2s, s2c = bytearray(), bytearray()

        async def pump(r, w, buf):
            try:
                while True:
                    d = await r.read(65536)
                    if not d:
                        break
                    buf.extend(d)
                    w.write(d)
                    await w.drain()
            except Exception:
                pass
            finally:
                try:
                    w.close()
                except Exception:
                    pass

        await asyncio.gather(pump(cr, sw, c2s), pump(sr, cw, s2c))
        rec = {"system": self.name, "conn": idx, "ts": time.time(),
               "c2s": base64.b64encode(bytes(c2s[:65536])).decode(),
               "s2c": base64.b64encode(bytes(s2c[:65536])).decode()}
        with open(os.path.join(self.outdir, f"{self.name}_{idx:03d}.json"), "w") as f:
            json.dump(rec, f)

    async def start(self):
        self.server = await asyncio.start_server(self.handle, "127.0.0.1", self.lp)
        return self.server
