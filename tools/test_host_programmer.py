import unittest
from types import SimpleNamespace

from assembler import assemble, program_frames
from host_programmer import (
    HOST, LOAD, START_SEL, PROJECT, HostError,
    validate_frames, decode_status, session, run_board,
)


class Port:
    def __init__(self, value=0):
        self.value = value


class FakeBoard:
    """Checks programming electrical direction and frame clocks, not RTL."""

    def __init__(self):
        self.shuttle = SimpleNamespace(enabled=SimpleNamespace(name=PROJECT))
        self.manual_project_clock = SimpleNamespace(monitoring=True)
        self.ui_in = Port()
        self.uio_in = Port()
        self.uio_oe_pico = Port()
        self.uo_out = Port()
        self.uio_out = Port()
        self.bytes = []
        self.clocks = 0
        self.reset = False
        self.stopped = False

    def clock_project_stop(self):
        self.stopped = True

    def reset_project(self, active):
        self.reset = active
        self.uo_out.value = 0 if active else 0x43

    def clock_project_once(self):
        assert self.stopped
        assert not self.manual_project_clock.monitoring
        self.clocks += 1
        if self.reset:
            return
        if self.ui_in.value & HOST:
            if self.ui_in.value & LOAD:
                assert self.uio_oe_pico.value == 255
                self.bytes.append(self.uio_in.value)
        else:
            assert self.uio_oe_pico.value == 0

    # Read values according to the requested multiplexer selection.
    def read(self):
        if self.ui_in.value & HOST:
            return 0 if self.ui_in.value & START_SEL else 0x43
        return 0x01


class ReadPort:
    def __init__(self, board):
        self.board = board

    @property
    def value(self):
        return self.board.read()


class HostTests(unittest.TestCase):
    def test_frames_contract(self):
        frame = program_frames(assemble("HALT"))
        self.assertEqual(validate_frames(frame), b"\x00\x04\x00\x00\x00")
        self.assertEqual(len(validate_frames(program_frames([0] * 64))), 320)
        for bad in (b"", b"1234", bytes(325), b"\x01\x04\x00\x00\x00",
                    b"\x00" * 10, "04000000"):
            with self.assertRaises(HostError):
                validate_frames(bad)

    def test_status_decode(self):
        self.assertEqual(decode_status(0x63), {
            "raw": 0x63, "fault": False, "halted": True,
            "flags": 8, "prog_ready": True, "frame_idle": True,
        })
        self.assertTrue(decode_status(0xC1)["fault"])

    def test_bad_arguments_before_pin_actions(self):
        frames = program_frames([0])
        for cycles, inputs in ((0, 0), (1000001, 0), (1, 32), (1, -1)):
            with self.assertRaises(HostError):
                next(session(frames, cycles, inputs))

    def test_board_adapter(self):
        frames = program_frames(assemble("MOVI R1,0x1234\nHALT"))
        board = FakeBoard()
        # Fake mux reads are dynamic; no CPU implementation is implied.
        board.uo_out = ReadPort(board)
        board.reset_project = lambda active: setattr(board, "reset", active)
        result = run_board(board, frames, 20)
        self.assertEqual(bytes(board.bytes), frames)
        self.assertEqual(board.clocks, 2 + len(frames) + 1 + 20)
        self.assertEqual(board.uio_oe_pico.value, 0)
        self.assertEqual(board.ui_in.value, 0)
        self.assertTrue(board.manual_project_clock.monitoring)
        self.assertEqual(result["program_words"], 2)
        self.assertTrue(result["status"]["halted"])

    def test_wrong_project_does_not_drive(self):
        board = FakeBoard()
        board.shuttle.enabled.name = "wrong_project"
        with self.assertRaises(HostError):
            run_board(board, program_frames([0]), 1)
        self.assertFalse(board.stopped)
        self.assertEqual(board.clocks, 0)

    def test_release_after_transport_failure(self):
        board = FakeBoard()
        board.uo_out = ReadPort(board)
        board.reset_project = lambda active: setattr(board, "reset", active)
        original = board.clock_project_once

        def fail_on_load():
            if board.ui_in.value & LOAD:
                raise OSError("simulated clock error")
            original()

        board.clock_project_once = fail_on_load
        with self.assertRaises(OSError):
            run_board(board, program_frames([0]), 1)
        self.assertEqual(board.uio_oe_pico.value, 0)
        self.assertTrue(board.manual_project_clock.monitoring)


if __name__ == "__main__":
    unittest.main()
