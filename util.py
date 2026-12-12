from __future__ import annotations

import subprocess
from collections import deque
from collections.abc import Mapping, Sequence
from pathlib import Path

_SECRETS: set[str] = set()


def register_secret(value: str) -> None:
    if value and len(value) >= 4:
        _SECRETS.add(value)


def mask(text: str) -> str:
    for s in sorted(_SECRETS, key=len, reverse=True):
        text = text.replace(s, "***")
    return text


def say(msg: str = "") -> None:
    print(mask(msg), flush=True)


class CommandError(RuntimeError):
    def __init__(self, cmd: Sequence[str], rc: int, tail: str):
        self.cmd, self.rc, self.tail = list(cmd), rc, tail
        super().__init__(mask(f"Falló (rc={rc}): {' '.join(cmd)}\n{tail}"))


def brief(exc: BaseException) -> str:
    """Una línea útil: rc + última línea no vacía de la salida (no solo el comando)."""
    if isinstance(exc, CommandError):
        lines = [ln.strip() for ln in exc.tail.splitlines() if ln.strip()]
        return mask(f"rc={exc.rc} · {lines[-1] if lines else 'sin salida'}")
    return mask(str(exc).splitlines()[0] if str(exc) else exc.__class__.__name__)


def run(cmd: Sequence[str], *, cwd: str | Path | None = None,
        env: Mapping[str, str] | None = None, check: bool = True, quiet: bool = False) -> int:
    """Ejecuta cmd; stream de salida enmascarando secretos."""
    if not quiet:
        say("$ " + " ".join(cmd))
    proc = subprocess.Popen(list(cmd), cwd=cwd, env=dict(env) if env else None,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, bufsize=1, errors="replace")
    assert proc.stdout is not None
    tail: deque[str] = deque(maxlen=40)
    for line in proc.stdout:
        tail.append(line)
        if not quiet:
            print(mask(line), end="", flush=True)
    rc = proc.wait()
    if check and rc != 0:
        raise CommandError(cmd, rc, "".join(tail))
    return rc
