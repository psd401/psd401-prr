"""Build small synthetic Outlook .msg files for tests.

olefile only reads compound files, so this writes the minimum it needs: a
version 3 compound file with 512-byte sectors, streams under 4,096 bytes in
the 64-byte-sector mini stream as the format requires, larger ones in regular
sectors, and a directory whose siblings form a simple right-leaning chain.
All content is made up.
"""

import datetime as dt
import struct

_SECTOR = 512
_MINI = 64
_CUTOFF = 4096
_END = 0xFFFFFFFE
_FREE = 0xFFFFFFFF
_FATSECT = 0xFFFFFFFD
_NOSTREAM = 0xFFFFFFFF


def string_stream(prop_id: int, value: str) -> tuple[str, bytes]:
    return f"__substg1.0_{prop_id:04X}001F", value.encode("utf-16-le")


def binary_stream(prop_id: int, value: bytes) -> tuple[str, bytes]:
    return f"__substg1.0_{prop_id:04X}0102", value


def properties_stream(times: dict[int, dt.datetime]) -> tuple[str, bytes]:
    """The top-level fixed-size property stream, carrying PT_SYSTIME values."""
    body = bytearray(32)
    epoch = dt.datetime(1601, 1, 1, tzinfo=dt.UTC)
    for prop_id, when in times.items():
        ticks = int((when - epoch).total_seconds() * 10_000_000)
        body += struct.pack("<IIQ", (prop_id << 16) | 0x0040, 0x2, ticks)
    return "__properties_version1.0", bytes(body)


def build_msg(streams: dict[str, bytes], storages: dict[str, dict[str, bytes]] | None = None) -> bytes:
    """A compound file with top-level ``streams`` and named child ``storages``."""
    storages = storages or {}
    # Directory entries: (name, type, data, children indexes)
    entries: list[dict] = [{"name": "Root Entry", "type": 5, "data": b"", "kids": []}]
    for name, data in streams.items():
        entries[0]["kids"].append(len(entries))
        entries.append({"name": name, "type": 2, "data": data, "kids": []})
    for name, children in storages.items():
        index = len(entries)
        entries[0]["kids"].append(index)
        entries.append({"name": name, "type": 1, "data": b"", "kids": []})
        for child_name, data in children.items():
            entries[index]["kids"].append(len(entries))
            entries.append({"name": child_name, "type": 2, "data": data, "kids": []})

    sectors: list[bytes] = []
    chains: list[list[int]] = []

    def place(data: bytes) -> int:
        chain = []
        for offset in range(0, len(data), _SECTOR):
            chain.append(len(sectors))
            sectors.append(data[offset:offset + _SECTOR].ljust(_SECTOR, b"\0"))
        chains.append(chain)
        return chain[0]

    mini = bytearray()
    mini_fat: list[int] = []
    for entry in entries:
        data = entry["data"]
        if entry["type"] != 2 or not data:
            entry["start"] = _END if entry["type"] != 1 else 0
        elif len(data) < _CUTOFF:
            first = len(mini) // _MINI
            count = -(-len(data) // _MINI)
            mini += data.ljust(count * _MINI, b"\0")
            mini_fat += [first + n + 1 for n in range(count - 1)] + [_END]
            entry["start"] = first
        else:
            entry["start"] = place(data)
    if mini:
        entries[0]["start"] = place(bytes(mini))
        entries[0]["size"] = len(mini)
        table = struct.pack(f"<{len(mini_fat)}I", *mini_fat)
        mini_fat_start = place(table.ljust(-(-len(table) // _SECTOR) * _SECTOR, b"\xff"))
        mini_fat_count = len(chains[-1])
    else:
        mini_fat_start, mini_fat_count = _END, 0

    directory = bytearray()
    for entry in entries:
        kids = entry["kids"]
        for position, kid in enumerate(kids):
            entries[kid]["right"] = kids[position + 1] if position + 1 < len(kids) else _NOSTREAM
        name = entry["name"].encode("utf-16-le") + b"\0\0"
        directory += name.ljust(64, b"\0")
        directory += struct.pack("<HBB", len(name), entry["type"], 1)
        directory += struct.pack(
            "<III", _NOSTREAM, entry.get("right", _NOSTREAM), kids[0] if kids else _NOSTREAM
        )
        directory += b"\0" * 16 + b"\0" * 4 + b"\0" * 16
        directory += struct.pack("<IQ", entry["start"], entry.get("size", len(entry["data"])))
    directory = bytes(directory.ljust(-(-len(directory) // _SECTOR) * _SECTOR, b"\0"))
    dir_chain = []
    for offset in range(0, len(directory), _SECTOR):
        dir_chain.append(len(sectors))
        sectors.append(directory[offset:offset + _SECTOR])
    chains.append(dir_chain)

    fat_count = 1
    while (len(sectors) + fat_count) > fat_count * (_SECTOR // 4):
        fat_count += 1
    fat_sectors = list(range(len(sectors), len(sectors) + fat_count))
    fat = [_FREE] * (fat_count * (_SECTOR // 4))
    for chain in chains:
        for position, sector in enumerate(chain):
            fat[sector] = chain[position + 1] if position + 1 < len(chain) else _END
    for sector in fat_sectors:
        fat[sector] = _FATSECT
    fat_bytes = struct.pack(f"<{len(fat)}I", *fat)
    sectors.extend(
        fat_bytes[offset:offset + _SECTOR] for offset in range(0, len(fat_bytes), _SECTOR)
    )

    header = bytearray()
    header += bytes.fromhex("d0cf11e0a1b11ae1") + b"\0" * 16
    header += struct.pack("<HHHHH", 0x3E, 3, 0xFFFE, 9, 6) + b"\0" * 6
    header += struct.pack("<IIII", 0, fat_count, dir_chain[0], 0)
    header += struct.pack("<IIIII", _CUTOFF, mini_fat_start, mini_fat_count, _END, 0)
    difat = fat_sectors + [_FREE] * (109 - len(fat_sectors))
    header += struct.pack("<109I", *difat)
    return bytes(header) + b"".join(sectors)
