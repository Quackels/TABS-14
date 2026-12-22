"""TABS-14 assembler and physical host-frame encoder (standard library only)."""

import argparse
from pathlib import Path
import re
import sys


REG_OPS = {"ADD": 0x10, "SUB": 0x11, "AND": 0x12,
           "OR": 0x13, "XOR": 0x14}
UNARY_OPS = {"NOT": 0x15, "SHL": 0x16, "SHR": 0x17}
IMM_OPS = {"ADDI": 0x20, "SUBI": 0x21, "ANDI": 0x22,
           "ORI": 0x23, "XORI": 0x24}
CONDITIONS = {name: n for n, name in enumerate(
    "AL EQ NE CS CC MI PL VS VC HI LS GE LT GT LE".split()
)}

CSR = {
    "GPIO_IN": 0x00, "GPIO_OUT": 0x01, "GPIO_OE": 0x02,
    "GPIO_SET": 0x03, "GPIO_CLR": 0x04, "GPIO_XOR": 0x05,
    "GPIO_OE_SET": 0x06, "GPIO_OE_CLR": 0x07,
    "ATU_TIME_LO": 0x10, "ATU_TIME_HI": 0x11,
    "ATU_SNAPSHOT": 0x12, "ATU_EDGE_CFG": 0x13,
    "ATU_EDGE_STATUS": 0x14, "ATU_EDGE_SNAPSHOT": 0x15,
    "ATU_INTERVAL_SNAP": 0x16, "ATU_DEADLINE_LO": 0x17,
    "ATU_DEADLINE_HI": 0x18, "ATU_DEADLINE_CMD": 0x19,
    "ATU_DEADLINE_STATUS": 0x1A, "ATU_PERIOD_STATUS": 0x1B,
    "ATU_PERIOD_SNAP": 0x1C, "ATU_FRAC_CMD": 0x1D,
    "ATU_FRAC_STATUS": 0x1E,
}
CSR_READ = {0x00, 0x01, 0x02, 0x10, 0x11, 0x13, 0x14,
            0x17, 0x18, 0x1A, 0x1B, 0x1E}
CSR_WRITE = set(range(0x01, 0x08)) | {
    0x12, 0x13, 0x15, 0x16, 0x17, 0x18, 0x19, 0x1C, 0x1D
}
IDENT = re.compile(r"[A-Z_][A-Z0-9_]*\Z")


class AssemblyError(ValueError):
    pass


def integer(token, symbols):
    if token in symbols:
        return symbols[token]
    try:
        return int(token, 0)
    except ValueError as exc:
        raise AssemblyError(f"Unknown symbol or invalid number: {token}") from exc


def bounded(token, symbols, lo, hi):
    n = integer(token, symbols)
    if not lo <= n <= hi:
        raise AssemblyError(f"{token} outside range {lo}..{hi}")
    return n


def reg(token):
    if not re.fullmatch(r"R[0-7]", token):
        raise AssemblyError(f"Invalid register: {token}")
    return int(token[1])


def encode(op, args, symbols, depth):
    def operands(count):
        if len(args) != count:
            raise AssemblyError(f"{op} needs {count} operand(s)")

    def imm16(token):
        return bounded(token, symbols, -32768, 65535) & 0xFFFF

    if op in ("NOP", "HALT"):
        operands(0)
        return 0 if op == "NOP" else 0x04000000
    if op in REG_OPS:
        operands(3)
        return ((REG_OPS[op] << 26) | (reg(args[0]) << 23)
                | (reg(args[1]) << 20) | (reg(args[2]) << 17))
    if op in UNARY_OPS:
        operands(2)
        return ((UNARY_OPS[op] << 26) | (reg(args[0]) << 23)
                | (reg(args[1]) << 20))
    if op in IMM_OPS:
        operands(3)
        return ((IMM_OPS[op] << 26) | (reg(args[0]) << 23)
                | (reg(args[1]) << 20) | imm16(args[2]))
    if op == "MOV":
        operands(2)
        return (0x18 << 26) | (reg(args[0]) << 23) | (reg(args[1]) << 17)
    if op == "CMP":
        operands(2)
        return (0x19 << 26) | (reg(args[0]) << 20) | (reg(args[1]) << 17)
    if op in ("MOVI", "CMPI"):
        operands(2)
        code, shift = (0x28, 23) if op == "MOVI" else (0x29, 20)
        return (code << 26) | (reg(args[0]) << shift) | imm16(args[1])
    if op in ("BR", "JMP"):
        operands(2 if op == "BR" else 1)
        cond, target = args if op == "BR" else ("AL", args[0])
        if cond not in CONDITIONS:
            raise AssemblyError(f"Invalid branch condition: {cond}")
        return ((0x02 << 26) | (CONDITIONS[cond] << 22)
                | bounded(target, symbols, 0, depth - 1))
    if op in ("RDCSR", "WRCSR"):
        operands(2)
        register, address = args if op == "RDCSR" else args[::-1]
        address = bounded(address, symbols, 0, 255)
        allowed = CSR_READ if op == "RDCSR" else CSR_WRITE
        if address not in allowed:
            raise AssemblyError(f"{op} not permitted at CSR 0x{address:02X}")
        code, shift = (0x03, 23) if op == "RDCSR" else (0x04, 20)
        return (code << 26) | (reg(register) << shift) | address
    if op == "WAIT":
        operands(1)
        return (0x30 << 26) | bounded(args[0], symbols, 0, (1 << 26) - 1)
    if op == "WAITR":
        operands(1)
        return (0x31 << 26) | (reg(args[0]) << 20)
    if op == ".WORD":
        operands(1)
        return bounded(args[0], symbols, 0, 0xFFFFFFFF)
    raise AssemblyError(f"Unknown instruction: {op}")


def assemble(source, depth=64):
    """Two passes: resolve symbols, then encode instructions."""
    if not 1 <= depth <= 256:
        raise AssemblyError("Memory depth must be 1..256 words")
    symbols = dict(CSR)
    pending = []

    def define(name, value):
        if not IDENT.fullmatch(name) or name in symbols:
            raise AssemblyError(f"Invalid or duplicate symbol: {name}")
        symbols[name] = value

    for line_no, raw in enumerate(source.splitlines(), 1):
        line = re.split(r"[;#]", raw, maxsplit=1)[0].strip().upper()
        if not line:
            continue
        try:
            if ":" in line:
                name, line = line.split(":", 1)
                define(name.strip(), len(pending))
                line = line.strip()
            if not line:
                continue
            op, *args = re.split(r"[\s,]+", line)
            if op == ".EQU":
                if len(args) != 2:
                    raise AssemblyError(".EQU needs a name and value")
                define(args[0], integer(args[1], symbols))
            else:
                if len(pending) >= depth:
                    raise AssemblyError(f"Program exceeds {depth} words")
                pending.append((line_no, op, args))
        except AssemblyError as exc:
            raise AssemblyError(f"Line {line_no}: {exc}") from exc

    words = []
    for line_no, op, args in pending:
        try:
            words.append(encode(op, args, symbols, depth))
        except AssemblyError as exc:
            raise AssemblyError(f"Line {line_no}: {exc}") from exc
    return words


def program_frames(words):
    """Address byte followed by four big-endian instruction bytes."""
    return b"".join(bytes([addr]) + word.to_bytes(4, "big")
                    for addr, word in enumerate(words))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("-o", "--output", type=Path)
    parser.add_argument("--depth", type=int, default=64)
    parser.add_argument("--format", choices=("hex", "bin", "frames"),
                        default="hex")
    args = parser.parse_args()
    try:
        words = assemble(args.source.read_text(), args.depth)
        if args.format == "hex":
            data = "".join(f"{word:08X}\n" for word in words).encode()
        elif args.format == "bin":
            data = b"".join(word.to_bytes(4, "big") for word in words)
        else:
            data = program_frames(words)
        if args.output:
            args.output.write_bytes(data)
        else:
            sys.stdout.buffer.write(data)
    except (AssemblyError, OSError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
