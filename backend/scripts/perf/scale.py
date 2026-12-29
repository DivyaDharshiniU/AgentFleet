"""Scale the supplied data pack up by copying the agents with new IDs.

Copy 0 keeps the original IDs, so scale(files, 1) is the real data. Every copy is independent, so the
engine's counts for N copies must be exactly N times the real ones (the tests check this).
"""
import csv
import io
import re

FILE_KINDS = ("agents", "employees", "connectors", "exemptions")
STEP = 1000  # IDs in the pack are below 1000, so copies never collide
_DIGITS = re.compile(r"\d+")


def remap_agent_id(value: str, copy: int) -> str:
    """Shift the number in an agent ID by STEP per copy, keeping spaces and letter case.

    ' agt-0042' becomes ' agt-1042' for copy 1.
    """
    if copy == 0 or not value:
        return value

    def shift(match: re.Match) -> str:
        number = int(match.group())
        if number >= STEP:
            raise ValueError(f"agent number {number} is not below {STEP}; copies could collide")
        return str(number + copy * STEP).zfill(len(match.group()))

    if not _DIGITS.search(value):
        return f"{value}-{copy}"
    return _DIGITS.sub(shift, value, count=1)


def _rewrite(content: bytes, copies: int, columns: dict[str, callable]) -> bytes:
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig"), newline=""))
    header = reader.fieldnames or []
    rows = list(reader)
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=header, lineterminator="\n")
    writer.writeheader()
    for copy in range(copies):
        for row in rows:
            new = dict(row)
            for column, fn in columns.items():
                new[column] = fn(row[column], copy)
            writer.writerow(new)
    return out.getvalue().encode("utf-8")


def scale_files(files: dict[str, bytes], copies: int) -> dict[str, bytes]:
    """Return the four files with the agents and exemptions repeated `copies` times."""
    if copies < 1:
        raise ValueError("copies must be at least 1")
    return {
        "agents": _rewrite(files["agents"], copies, {"agent_id": remap_agent_id}),
        "exemptions": _rewrite(files["exemptions"], copies, {
            "agent_id": remap_agent_id,
            "exemption_id": lambda v, c: v if c == 0 else f"{v}-c{c}",
        }),
        "employees": files["employees"],
        "connectors": files["connectors"],
    }
