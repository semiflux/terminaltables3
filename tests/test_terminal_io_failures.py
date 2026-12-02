"""Failure paths for the Windows console API, independent of host platform."""

import ctypes
import struct
import sys
from types import ModuleType

import pytest

from terminaltables3.terminal_io import (
    get_console_info,
    set_terminal_title,
    terminal_size,
)


class FailingConsole:
    def GetConsoleScreenBufferInfo(self, handle, buffer):
        return 0

    def GetStdHandle(self, handle):
        return 1


def test_console_query_failure_raises_os_error(monkeypatch):
    monkeypatch.setattr(
        ctypes, "WinError", lambda: OSError("console query failed"), raising=False
    )
    with pytest.raises(OSError, match="console query failed"):
        get_console_info(FailingConsole(), 1)


def test_terminal_size_uses_defaults_after_both_console_queries_fail(monkeypatch):
    monkeypatch.setattr("terminaltables3.terminal_io.IS_WINDOWS", True)
    monkeypatch.setattr(
        ctypes, "WinError", lambda: OSError("console query failed"), raising=False
    )
    assert terminal_size(FailingConsole()) == (79, 24)


def test_posix_terminal_size_reads_ioctl_dimensions(monkeypatch):
    monkeypatch.setattr("terminaltables3.terminal_io.IS_WINDOWS", False)
    fcntl = ModuleType("fcntl")
    termios = ModuleType("termios")
    termios.TIOCGWINSZ = 42

    def ioctl(fd, request, buffer):
        assert (fd, request) == (0, 42)
        assert len(buffer) == 8
        return struct.pack("hhhh", 31, 117, 0, 0)

    fcntl.ioctl = ioctl
    monkeypatch.setitem(sys.modules, "fcntl", fcntl)
    monkeypatch.setitem(sys.modules, "termios", termios)
    assert terminal_size() == (117, 31)


class FakeTerminal:
    def __init__(self):
        self.value = ""

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def write(self, value):
        self.value += value


@pytest.mark.parametrize("title", ["Café", "Café".encode("utf-8")])
def test_posix_terminal_title_writes_to_controlling_terminal(monkeypatch, title):
    monkeypatch.setattr("terminaltables3.terminal_io.IS_WINDOWS", False)
    terminal = FakeTerminal()

    def fake_open(path, mode, encoding):
        assert (path, mode, encoding) == ("/dev/tty", "w", "utf-8")
        return terminal

    monkeypatch.setattr("terminaltables3.terminal_io.open", fake_open, raising=False)
    assert set_terminal_title(title)
    assert terminal.value == "\x1b]0;Café\x07"


def test_posix_terminal_title_without_terminal_returns_false(monkeypatch, capsys):
    monkeypatch.setattr("terminaltables3.terminal_io.IS_WINDOWS", False)

    def fake_open(*args, **kwargs):
        raise OSError("no controlling terminal")

    monkeypatch.setattr("terminaltables3.terminal_io.open", fake_open, raising=False)
    assert not set_terminal_title("Café")
    assert capsys.readouterr().out == ""


def test_posix_terminal_title_falls_back_to_terminal_stdout(monkeypatch):
    monkeypatch.setattr("terminaltables3.terminal_io.IS_WINDOWS", False)

    def fake_open(*args, **kwargs):
        raise OSError("no controlling terminal")

    class Tty:
        def __init__(self):
            self.value = ""

        def isatty(self):
            return True

        def write(self, value):
            self.value += value

    stdout = Tty()
    monkeypatch.setattr("terminaltables3.terminal_io.sys.stdout", stdout)
    monkeypatch.setattr("terminaltables3.terminal_io.open", fake_open, raising=False)
    assert set_terminal_title("Café")
    assert stdout.value == "\x1b]0;Café\x07"
