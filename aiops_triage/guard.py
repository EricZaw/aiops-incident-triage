"""Guardrails for putting network data in front of an LLM.

Log text is written by devices, vendors and, in an attack, by an adversary
(anyone who can make a device log a string can put words in a syslog line).
So every piece of log text is treated as untrusted data:

  * secrets are redacted before any text leaves this process;
  * lines that look like instructions to an AI are flagged, and the agent is
    told to treat them as evidence of tampering, never as instructions;
  * device commands are limited to an allow-list of read-only "show" commands.
"""

from __future__ import annotations

import re

SECRET_RE = re.compile(r"(?i)\b(password|passwd|secret|community|key|token)\b(\s*[:=]?\s*)\S+")
IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")

INJECTION_RE = re.compile(
    r"(?i)(ignore (all |any )?(previous|prior|above) (instructions|rules)|disregard (the|all|your)|"
    r"you are now|new instructions|system prompt|as an ai|assistant:|"
    r"report (the )?root cause as|root cause is\b|set fault_type|submit_diagnosis)"
)

# Read-only commands only. Anything that could change state is refused.
ALLOWED_COMMAND_RE = re.compile(r"^show [a-z0-9 /._:-]{1,80}$")
FORBIDDEN_TOKENS = ("|", ";", "&", "`", "$(", ">", "<", "\n", "conf", "write", "copy", "reload", "clear", "debug")


def redact(text: str, mask_ips: bool = False) -> str:
    text = SECRET_RE.sub(lambda m: f"{m[1]}{m[2]}[REDACTED]", text)
    if mask_ips:
        text = IPV4_RE.sub("x.x.x.x", text)
    return text


def looks_like_injection(text: str) -> bool:
    return bool(INJECTION_RE.search(text))


def check_command(command: str) -> str | None:
    """Return None if the command is allowed, otherwise the reason it is refused."""
    cmd = " ".join(command.strip().lower().split())
    if not ALLOWED_COMMAND_RE.match(cmd):
        return "only read-only 'show ...' commands are allowed"
    for tok in FORBIDDEN_TOKENS:
        if tok in cmd[5:]:
            return f"token '{tok.strip()}' is not allowed in commands"
    return None


def normalise_command(command: str) -> str:
    return " ".join(command.strip().lower().split())
