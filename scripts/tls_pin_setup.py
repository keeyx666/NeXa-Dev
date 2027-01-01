#!/usr/bin/env python3
"""Ambil SPKI SHA-256 sertifikat gateway dan siapkan nilai NEXA_TLS_PINS.

Script ini hanya membaca sertifikat publik dari host gateway. Tidak ada
kredensial, token, atau private key yang disentuh. Hasilnya adalah daftar pin
Base64 yang dipisah koma, siap disalin ke GitHub Actions variable
NEXA_TLS_PINS.

Pemakaian:
    python3 scripts/tls_pin_setup.py
    python3 scripts/tls_pin_setup.py --host api.hainexa.com --port 443
    python3 scripts/tls_pin_setup.py --json
    python3 scripts/tls_pin_setup.py --write

Keluaran default: satu baris `NEXA_TLS_PINS=...` yang bisa langsung ditempel.
"""
import argparse
import base64
import hashlib
import json
import socket
import ssl
import sys


def _spki_pin(der_cert):
    """Base64 SHA-256 dari DER SubjectPublicKeyInfo sebuah sertifikat."""
    from cryptography import x509  # opsional; fallback di bawah bila tidak ada
    cert = x509.load_der_x509_certificate(der_cert)
    spki = cert.public_key().public_bytes(
        encoding=__import__('cryptography.hazmat.primitives.serialization',
                            fromlist=['Encoding']).Encoding.DER,
        format=__import__('cryptography.hazmat.primitives.serialization',
                          fromlist=['PublicFormat']).PublicFormat.SubjectPublicKeyInfo,
    )
    return base64.b64encode(hashlib.sha256(spki).digest()).decode('ascii')


def _spki_pin_openssl(der_cert):
    """Fallback tanpa dependensi: pakai openssl CLI."""
    import subprocess
    proc = subprocess.run(
        ['openssl', 'x509', '-inform', 'DER', '-pubkey', '-noout'],
        input=der_cert, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    pub = subprocess.run(
        ['openssl', 'pkey', '-pubin', '-outform', 'DER'],
        input=proc.stdout, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    return base64.b64encode(hashlib.sha256(pub.stdout).digest()).decode('ascii')


def spki_pin(der_cert):
    try:
        return _spki_pin(der_cert)
    except Exception:
        return _spki_pin_openssl(der_cert)


def fetch_chain(host, port, timeout):
    """Kembalikan daftar DER sertifikat dari rantai TLS server."""
    context = ssl.create_default_context()
    with socket.create_connection((host, port), timeout=timeout) as raw:
        with context.wrap_socket(raw, server_hostname=host) as tls:
            chain = getattr(tls, 'get_verified_chain', None)
            if chain is None:
                chain = getattr(tls, 'get_unverified_chain', None)
            if chain is not None:
                certs = chain()
                if certs:
                    return [cert.public_bytes(ssl._ssl.ENCODING_DER) if hasattr(cert, 'public_bytes')
                            else cert for cert in certs]
            leaf = tls.getpeercert(binary_form=True)
            return [leaf] if leaf else []


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', default='api.hainexa.com')
    parser.add_argument('--port', type=int, default=443)
    parser.add_argument('--timeout', type=float, default=15.0)
    parser.add_argument('--json', action='store_true', help='keluaran JSON')
    parser.add_argument('--write', action='store_true',
                        help='tulis hasil ke app/tls-pins.txt (pin publik, bukan rahasia)')
    options = parser.parse_args()

    try:
        chain = fetch_chain(options.host, options.port, options.timeout)
    except Exception as failure:
        print(f'Gagal mengambil sertifikat dari {options.host}:{options.port}: {failure}',
              file=sys.stderr)
        print('Pastikan DNS dan sertifikat gateway sudah aktif, lalu jalankan ulang.',
              file=sys.stderr)
        return 1

    if not chain:
        print('Server tidak mengirim sertifikat.', file=sys.stderr)
        return 1

    pins = []
    for der in chain:
        pin = spki_pin(der)
        if pin and pin not in pins:
            pins.append(pin)

    if options.json:
        print(json.dumps({'host': options.host, 'port': options.port, 'pins': pins}, indent=2))
    else:
        print('NEXA_TLS_PINS=' + ','.join(pins))
        print(f'# {len(pins)} pin dari rantai {options.host}:{options.port}', file=sys.stderr)
        print('# Simpan sebagai GitHub Actions variable NEXA_TLS_PINS, lalu build ulang rilis.',
              file=sys.stderr)

    if options.write:
        from pathlib import Path
        target = Path(__file__).resolve().parent.parent / 'app' / 'tls-pins.txt'
        header = (
            '# SPKI pin gateway NeXa Dev (Base64 SHA-256, dipisah koma).\n'
            '#\n'
            '# Kosong = validasi TLS platform saja (tanpa pin).\n'
            '# Isi = fail-closed: rantai sertifikat wajib cocok dengan salah satu pin.\n'
            '#\n'
            '# File ini hanya berisi kunci publik sertifikat, bukan rahasia.\n'
            '# Dibuat oleh scripts/tls_pin_setup.py --write\n'
        )
        target.write_text(header + ','.join(pins) + '\n', encoding='utf-8')
        print(f'# Ditulis ke {target}', file=sys.stderr)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
