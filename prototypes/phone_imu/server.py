import argparse
import csv
import datetime

import ipaddress
import json
import math
import os
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parent
FIELDS = ["seq", "phone_ms", "ax", "ay", "az", "alpha", "beta", "gamma"]


def tracker_address():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(("192.168.4.1", 4210))
        ip = probe.getsockname()[0]
    if not ip.startswith("192.168.4."):
        raise ValueError("Join TSC-Tracker on this laptop first. For another subnet use --ip YOUR_WIFI_IP.")
    return ip


def certificate(ip):
    folder = ROOT / ("tls-" + ip)
    folder.mkdir(exist_ok=True)
    key, cert, ca = [folder / name for name in ("server.key", "server.pem", "TSC-Phone-CA.cer")]
    if all(path.exists() for path in (key, cert, ca)):
        return key, cert, ca
    git_ssl = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Git/mingw64/bin/openssl.exe"
    exe = str(git_ssl) if git_ssl.exists() else (shutil.which("openssl") or "openssl")
    def openssl(*args):
        subprocess.run([exe, *map(str, args)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        root_key, root_cert, csr, ext = [work / n for n in ("ca.key", "ca.pem", "server.csr", "ext.cnf")]
        openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "90", "-subj",
                "/CN=TSC Phone IMU Local CA", "-addext", "basicConstraints=critical,CA:TRUE,pathlen:0",
                "-addext", "keyUsage=critical,keyCertSign", "-keyout", root_key, "-out", root_cert)
        openssl("req", "-new", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=TSC Phone IMU",
                "-keyout", work/"server.key", "-out", csr)
        ext.write_text(f"subjectAltName=IP:{ip}\nbasicConstraints=CA:FALSE\nextendedKeyUsage=serverAuth\n")
        openssl("x509", "-req", "-in", csr, "-CA", root_cert, "-CAkey", root_key, "-CAcreateserial",
                "-days", "89", "-extfile", ext, "-out", work/"server.pem")
        openssl("x509", "-in", root_cert, "-outform", "DER", "-out", work/"ca.cer")
        for src, dst in [(work/"server.key", key), (work/"server.pem", cert), (work/"ca.cer", ca)]:
            shutil.copyfile(src, dst)
    return key, cert, ca


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, body=b"", mime="text/plain"):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/":
            self.reply(200, (ROOT/"index.html").read_bytes(), "text/html; charset=utf-8")
        else:
            self.reply(404)

    def do_POST(self):
        if self.path != "/samples" or self.headers.get("Content-Type") != "application/json":
            return self.reply(400)
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 64000:
                return self.reply(413)
            rows = json.loads(self.rfile.read(length))
            if not isinstance(rows, list) or not 1 <= len(rows) <= 256:
                raise ValueError()
            for row in rows:
                if not isinstance(row, list) or len(row) != 8 or not all(
                    type(v) in (int, float) and math.isfinite(v) for v in row
                ):
                    raise ValueError()
        except (ValueError, OverflowError, UnicodeError):
            return self.reply(400)
        with self.server.lock:
            self.server.csv.writerows(rows)
            self.server.file.flush()
            for row in rows:
                packet = "ARM," + ",".join(map(str, row))
                self.server.udp.sendto(packet.encode("ascii"), ("127.0.0.1", 4211))
            self.server.total += len(rows)
            print(f"Received {self.server.total} samples | accel {rows[-1][2:5]}            ", end="\r", flush=True)
        self.reply(200, str(len(rows)).encode())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ip")
    ip = str(ipaddress.IPv4Address(parser.parse_args().ip or tracker_address()))
    key, cert, ca = certificate(ip)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    path = ROOT / f"arm-{stamp}.csv"
    with ThreadingHTTPServer((ip, 8443), Handler) as server, path.open("x", newline="") as file, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
        server.socket = context.wrap_socket(server.socket, server_side=True)
        server.file, server.csv, server.udp = file, csv.writer(file), udp
        server.csv.writerow(FIELDS)
        server.lock, server.total = threading.Lock(), 0
        print(f"Phone URL: https://{ip}:8443\nAndroid CA certificate: {ca}\nRecording: {path}\nPress Ctrl+C to finish.", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.stderr.decode(errors="replace"))
    except (OSError, ValueError) as error:
        raise SystemExit(str(error))
