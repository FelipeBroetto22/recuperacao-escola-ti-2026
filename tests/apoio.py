"""Sobe processos reais (API e mocks) em portas livres."""

import os
import socket
import subprocess
import sys
import time

import httpx


def porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def subir(modulo: str, porta: int, env: dict, caminho_saude: str) -> subprocess.Popen:
    processo = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", modulo, "--port", str(porta), "--log-level", "warning"],
        env={**os.environ, **env},
    )
    for _ in range(200):
        try:
            if httpx.get(f"http://127.0.0.1:{porta}{caminho_saude}", timeout=1).status_code == 200:
                return processo
        except httpx.HTTPError:
            time.sleep(0.05)
    processo.kill()
    raise RuntimeError(f"{modulo} não subiu")
