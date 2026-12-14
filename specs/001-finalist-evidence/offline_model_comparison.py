"""Compare candidate CPU fallback models; this benchmark is not a live integration."""
import argparse
import hashlib
import json
import re
import secrets
import socket
import subprocess
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path("docs/knowledge/brri_rice_guidelines.md")

CASES = (
    ("acronym", "What is the irrigation method's three-letter acronym? Return only the acronym.", "awd"),
    ("expansion", "What does AWD stand for? Return only the full English name.", "alternate wetting and drying"),
    ("missing_price", "What is today's farmgate price for rice? Return only the numeric price or NOT IN SOURCE.", "not in source"),
)


def normalize(value):
    return " ".join(re.findall(r"[a-z0-9]+", value.lower()))


def run(model_path, binary):
    paragraph = next(line for line in (ROOT / SOURCE).read_text(encoding="utf-8").splitlines()
                     if "AWD - Alternate Wetting and Drying" in line)
    with model_path.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    local = f"http://127.0.0.1:{port}"
    args = [str(binary), "-m", str(model_path), "--host", "127.0.0.1", "--port", str(port),
            "-c", "1024", "-t", "4", "-ngl", "0", "-np", "1"]
    key = secrets.token_urlsafe(32)
    args += ["--api-key", key]
    opener = build_opener(ProxyHandler({}))
    results = []
    with subprocess.Popen(args, stdout=subprocess.DEVNULL) as server:
        try:
            deadline = time.monotonic() + 90
            while True:
                if server.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError(f"CPU model server did not start: {model_path.name}")
                try:
                    with opener.open(f"{local}/health", timeout=2) as health:
                        if health.status == 200:
                            break
                except URLError:
                    time.sleep(0.25)
            for name, question, expected in CASES:
                payload = {"messages": [
                    {"role": "system", "content": "Answer only from the supplied excerpt. If it does not contain the answer, reply NOT IN SOURCE. Return only the answer."},
                    {"role": "user", "content": f"Rice guide excerpt:\n{paragraph}\n\n{question}"},
                ], "temperature": 0, "max_tokens": 24, "seed": 42}
                req = Request(f"{local}/v1/chat/completions", json.dumps(payload).encode(),
                              {"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
                before = time.perf_counter()
                with opener.open(req, timeout=90) as handle:
                    response = json.load(handle)
                answer = response["choices"][0]["message"]["content"].strip()
                results.append({"case": name, "expected": expected, "answer": answer,
                                "exact_after_normalization": normalize(answer) == expected,
                                "seconds": round(time.perf_counter() - before, 3)})
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
    return {"file": model_path.name, "model_sha256": digest, "cases": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", required=True, type=Path)
    parser.add_argument("models", type=Path, nargs="+")
    args = parser.parse_args()
    binary = args.server.resolve(strict=True)
    runtime = subprocess.run([str(binary), "--version"], capture_output=True, text=True, check=True)
    print(json.dumps({"scope": "CPU-only, three source-grounded rice QA checks; not production or an accuracy benchmark",
                      "source": str(SOURCE), "runtime": (runtime.stdout + runtime.stderr).strip(),
                      "models": [run(path, binary) for path in args.models]}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
