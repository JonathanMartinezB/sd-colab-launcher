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
    pass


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
        raise CommandError(mask(f"Falló (rc={rc}): {' '.join(cmd)}\n{''.join(tail)}"))
    return rc
