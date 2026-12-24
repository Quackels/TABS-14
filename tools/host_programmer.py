"""TABS-14 host programmer: portable pin transaction plan + TT board adapter.

No CPython-only imports; copy this module and assembler-generated frames
to the Tiny Tapeout demo board's MicroPython filesystem.
"""

HOST = 0x80
LOAD = 0x20
START_SEL = 0x40
DEPTH = 64
PROJECT = "tt_um_quackels_tabs14"


class HostError(Exception):
    pass


def validate_frames(frames):
    """Accept exactly the assembler's contiguous five-byte frame stream."""
    if not isinstance(frames, (bytes, bytearray)):
        raise HostError("Expected binary frames, not hex text")
    if not 5 <= len(frames) <= DEPTH * 5 or len(frames) % 5:
        raise HostError("Expected 1..64 complete five-byte frames")
    for offset in range(0, len(frames), 5):
        if frames[offset] != offset // 5:
            raise HostError("Frame addresses must be contiguous from zero")
    return bytes(frames)


def decode_status(raw):
    return {
        "raw": raw,
        "fault": bool(raw & 0x80),
        "halted": bool(raw & 0x40),
        "flags": (raw >> 2) & 0xF,
        "prog_ready": bool(raw & 2),
        "frame_idle": bool(raw & 1),
    }


def require_ready(raw):
    # prog_ready is eligibility to load, not memory readback.
    if raw & 0xC3 != 0x43:
        raise HostError("Processor not ready for programming: 0x%02X" % raw)


def session(frames, cycles, gpio_inputs=0):
    """Yield pin operations; receive read results through generator.send().

    Execution is clock-stepped, not real-time. External peripherals must
    not drive the programming bus. Result snapshots precede host status
    selection; runtime pins are restored without a clock afterward.
    """
    frames = validate_frames(frames)
    if type(cycles) is not int or not 1 <= cycles <= 1000000:
        raise HostError("cycles must be in 1..1000000")
    if type(gpio_inputs) is not int or not 0 <= gpio_inputs <= 31:
        raise HostError("gpio_inputs must be a five-bit value")

    # Release the host bus before selecting/resetting the ASIC.
    yield ("release", None)
    yield ("ui", HOST)
    yield ("reset", True)
    yield ("clock", 2)
    yield ("reset", False)
    raw = yield ("read_uo", None)
    require_ready(raw)
    yield ("ui", HOST | START_SEL)
    pc = yield ("read_uo", None)
    if pc != 0:
        raise HostError("Reset did not clear the PC")
    yield ("ui", HOST)

    # One accepted rising edge per byte, in assembler frame order.
    for byte in frames:
        yield ("drive", byte)
        yield ("ui", HOST | LOAD)
        yield ("clock", 1)

    yield ("ui", HOST)
    yield ("release", None)
    raw = yield ("read_uo", None)
    require_ready(raw)

    # Release all eight host drivers BEFORE entering runtime.
    yield ("ui", gpio_inputs | START_SEL)
    yield ("clock", 1)
    yield ("ui", gpio_inputs)
    yield ("clock", cycles)
    runtime_uo = yield ("read_uo", None)
    runtime_uio = yield ("read_uio", None)

    # The clock remains stopped while selecting status/PC.
    yield ("ui", HOST | gpio_inputs)
    raw = yield ("read_uo", None)
    yield ("ui", HOST | START_SEL | gpio_inputs)
    pc = yield ("read_uo", None)
    yield ("ui", gpio_inputs)

    yield ("result", {
        "program_words": len(frames) // 5,
        "execution_clocks": cycles,
        "uo": runtime_uo,
        "uio_sample": runtime_uio,
        "status": decode_status(raw),
        "pc": pc,
    })


def run_board(tt, frames, cycles, gpio_inputs=0):
    """Execute a session on a selected TT DemoBoard in ASIC_RP_CONTROL mode."""
    # Validate before accessing the board.
    requests = session(frames, cycles, gpio_inputs)
    op, value = next(requests)
    selected = getattr(tt.shuttle.enabled, "name", None)
    if selected != PROJECT:
        raise HostError("Select " + PROJECT + " before running the loader")

    tt.clock_project_stop()
    manual_clock = getattr(tt, "manual_project_clock", None)
    monitoring = getattr(manual_clock, "monitoring", None)
    try:
        if monitoring is not None:
            manual_clock.monitoring = False

        while True:
            reply = None
            if op == "release":
                tt.uio_oe_pico.value = 0
            elif op == "ui":
                tt.ui_in.value = value
            elif op == "reset":
                tt.reset_project(value)
            elif op == "drive":
                # The ASIC is in host mode, so its uio drivers are off.
                tt.uio_oe_pico.value = 0xFF
                tt.uio_in.value = value
            elif op == "clock":
                for _ in range(value):
                    tt.clock_project_once()
            elif op == "read_uo":
                reply = int(tt.uo_out.value)
            elif op == "read_uio":
                reply = int(tt.uio_out.value)
            elif op == "result":
                return value
            else:
                raise HostError("Unknown operation: " + op)
            op, value = requests.send(reply)

    finally:
        # Never leave the board driving a runtime GPIO bus on failure.
        tt.uio_oe_pico.value = 0
        if monitoring is not None:
            manual_clock.monitoring = monitoring


def run_file(tt, path, cycles, gpio_inputs=0):
    with open(path, "rb") as stream:
        frames = stream.read()
    return run_board(tt, frames, cycles, gpio_inputs)
