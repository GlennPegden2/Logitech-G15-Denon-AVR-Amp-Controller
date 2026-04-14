#!/usr/bin/env python3
"""Control a Denon AVR input over the network.

Examples:
    python denon_input.py list-inputs
  python denon_input.py query
  python denon_input.py select SIBD
  python denon_input.py cycle --cycle-inputs SIBD SIGAME SITV
    python denon_input.py lcd-monitor
  python denon_input.py query --target Glenn-s-Office-AV --fallback-ip 192.168.95.67
"""

from __future__ import annotations

import argparse
import ctypes
import os
import socket
import time
from typing import Iterable, Sequence


DEFAULT_TARGET = "Glenn-s-Office-AV"
DEFAULT_PORT = 23
DEFAULT_TIMEOUT = 0.75
LOGI_LCD_TYPE_MONO = 0x00000001
LOGI_LCD_MONO_BUTTON_0 = 0x00000001
LOGI_LCD_MONO_BUTTON_1 = 0x00000002
LOGI_LCD_MONO_BUTTON_2 = 0x00000004
LOGI_LCD_MONO_BUTTON_3 = 0x00000008
MONO_LCD_MAX_LINES = 4
MONO_LCD_LINE_WIDTH = 26
KNOWN_INPUTS: tuple[tuple[str, str], ...] = (
    ("SIPHONO", "Phono"),
    ("SICD", "CD"),
    ("SITUNER", "Tuner"),
    ("SIDVD", "DVD"),
    ("SIBD", "Blu-ray"),
    ("SITV", "TV audio"),
    ("SISAT/CBL", "Satellite/Cable"),
    ("SIMPLAY", "Media player"),
    ("SIGAME", "Game"),
    ("SIAUX1", "AUX1"),
    ("SIAUX2", "AUX2"),
    ("SINET", "Network"),
    ("SIBT", "Bluetooth"),
    ("SISERVER", "Media server"),
    ("SIIRADIO", "Internet radio"),
    ("SIFAVORITES", "Favorites"),
)
DEFAULT_LCD_BROWSE_INPUTS = tuple(token for token, _label in KNOWN_INPUTS)
KNOWN_INPUT_LABELS = {token: label for token, label in KNOWN_INPUTS}


class LogitechMonoLcd:
    def __init__(self, app_name: str, dll_name: str = "LogitechLcd.dll") -> None:
        if not hasattr(ctypes, "WinDLL"):
            raise RuntimeError("The Logitech LCD SDK is only available on Windows.")

        dll_path = self._resolve_dll_path(dll_name)
        dll_dir = os.path.dirname(dll_path)
        self._dll_directory = None
        if hasattr(os, "add_dll_directory"):
            self._dll_directory = os.add_dll_directory(dll_dir)

        try:
            self._dll = ctypes.WinDLL(dll_path)
        except OSError as exc:
            raise RuntimeError(
                "Unable to load LogitechLcd.dll. "
                f"Tried {dll_path}. Ensure the DLL is present and that its dependencies match your Python architecture."
            ) from exc

        self._dll.LogiLcdInit.argtypes = [ctypes.c_wchar_p, ctypes.c_int]
        self._dll.LogiLcdInit.restype = ctypes.c_bool
        self._dll.LogiLcdIsConnected.argtypes = [ctypes.c_int]
        self._dll.LogiLcdIsConnected.restype = ctypes.c_bool
        self._dll.LogiLcdIsButtonPressed.argtypes = [ctypes.c_int]
        self._dll.LogiLcdIsButtonPressed.restype = ctypes.c_bool
        self._dll.LogiLcdUpdate.argtypes = []
        self._dll.LogiLcdUpdate.restype = None
        self._dll.LogiLcdShutdown.argtypes = []
        self._dll.LogiLcdShutdown.restype = None
        self._dll.LogiLcdMonoSetText.argtypes = [ctypes.c_int, ctypes.c_wchar_p]
        self._dll.LogiLcdMonoSetText.restype = ctypes.c_bool
        self._app_name = app_name
        self._is_open = False

    @staticmethod
    def _resolve_dll_path(dll_name: str) -> str:
        if os.path.isabs(dll_name):
            return dll_name

        script_dir = os.path.dirname(os.path.abspath(__file__))
        candidate_paths = [
            os.path.join(script_dir, dll_name),
            os.path.abspath(dll_name),
        ]

        for candidate in candidate_paths:
            if os.path.exists(candidate):
                return candidate

        return os.path.join(script_dir, dll_name)

    def open(self) -> None:
        if not self._dll.LogiLcdInit(self._app_name, LOGI_LCD_TYPE_MONO):
            raise RuntimeError("LogiLcdInit failed. Confirm Logitech software and the LCD service are running.")

        self._is_open = True

    def close(self) -> None:
        if self._is_open:
            self._dll.LogiLcdShutdown()
            self._is_open = False

        if self._dll_directory is not None:
            self._dll_directory.close()
            self._dll_directory = None

    def is_connected(self) -> bool:
        return bool(self._dll.LogiLcdIsConnected(LOGI_LCD_TYPE_MONO))

    def is_button_pressed(self, button: int) -> bool:
        return bool(self._dll.LogiLcdIsButtonPressed(button))

    def set_lines(self, lines: Sequence[str]) -> None:
        padded_lines = list(lines[:MONO_LCD_MAX_LINES])
        while len(padded_lines) < MONO_LCD_MAX_LINES:
            padded_lines.append("")

        for index, line in enumerate(padded_lines):
            self._dll.LogiLcdMonoSetText(index, line[:MONO_LCD_LINE_WIDTH])

    def update(self) -> None:
        self._dll.LogiLcdUpdate()

    def __enter__(self) -> "LogitechMonoLcd":
        self.open()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        del exc_type, exc, tb
        self.close()


def format_input_label(input_token: str) -> str:
    return KNOWN_INPUT_LABELS.get(input_token, input_token)


def fit_line(text: str, width: int = MONO_LCD_LINE_WIDTH) -> str:
    return text[:width]


def build_header_line(target: str) -> str:
    return fit_line(f"Denon AVR ({target})")


def build_current_input_line(current_input: str) -> str:
    combined = f"Current: {format_input_label(current_input)}"
    return fit_line(combined)


def build_pending_input_line(pending_input: str | None) -> str:
    if pending_input is None:
        return fit_line("Switch to: -")

    return fit_line(f"Switch to: {format_input_label(pending_input)}")


def build_button_legend_line() -> str:
    return fit_line("< Prev  > Next       OK")


def build_lcd_lines(current_input: str, target: str, pending_input: str | None = None) -> list[str]:
    return [
        build_header_line(target),
        build_current_input_line(current_input),
        build_pending_input_line(pending_input),
        build_button_legend_line(),
    ]


def handle_button_edge(current_state: bool, previous_state: bool) -> tuple[bool, bool]:
    return current_state and not previous_state, current_state


def resolve_candidates(target: str, fallback_ip: str | None) -> list[str]:
    candidates: list[str] = []

    try:
        for result in socket.getaddrinfo(target, None, family=socket.AF_INET, type=socket.SOCK_STREAM):
            address = result[4][0]
            if isinstance(address, str) and address not in candidates:
                candidates.append(address)
    except socket.gaierror:
        pass

    if target not in candidates:
        candidates.insert(0, target)

    if fallback_ip and fallback_ip not in candidates:
        candidates.append(fallback_ip)

    return candidates


def send_command(
    command: str,
    *,
    target: str,
    fallback_ip: str | None,
    port: int,
    timeout: float,
    expect_reply: bool,
) -> str:
    errors: list[str] = []

    for candidate in resolve_candidates(target, fallback_ip):
        try:
            with socket.create_connection((candidate, port), timeout=timeout) as sock:
                sock.settimeout(timeout)
                sock.sendall((command + "\r").encode("ascii"))

                if not expect_reply:
                    return ""

                chunks: list[bytes] = []
                while True:
                    try:
                        chunk = sock.recv(4096)
                    except socket.timeout:
                        break

                    if not chunk:
                        break

                    chunks.append(chunk)
                    if b"\r" in chunk:
                        break

                response = b"".join(chunks).decode("ascii", errors="ignore")
                for line in response.split("\r"):
                    line = line.strip()
                    if line:
                        return line

                return ""
        except OSError as exc:
            errors.append(f"{candidate}: {exc}")

    joined = "; ".join(errors) if errors else "no candidates generated"
    raise ConnectionError(f"Unable to reach Denon target {target!r}: {joined}")


def query_input(args: argparse.Namespace) -> int:
    response = send_command(
        "SI?",
        target=args.target,
        fallback_ip=args.fallback_ip,
        port=args.port,
        timeout=args.timeout,
        expect_reply=True,
    )
    print(response)
    return 0


def list_inputs(args: argparse.Namespace) -> int:
    del args

    for token, description in KNOWN_INPUTS:
        print(f"{token:<12} {description}")

    print()
    print("These are common Denon input tokens. Actual support varies by AVR model.")
    return 0


def monitor_lcd(args: argparse.Namespace) -> int:
    query_interval = max(args.interval, 0.25)
    button_poll_interval = 0.1
    last_lines: list[str] | None = None
    current_input = "Unknown"
    current_error = False
    browse_inputs = tuple(args.cycle_inputs)
    pending_index: int | None = None
    next_query_at = 0.0
    button_states = {
        LOGI_LCD_MONO_BUTTON_0: False,
        LOGI_LCD_MONO_BUTTON_1: False,
        LOGI_LCD_MONO_BUTTON_2: False,
    }

    with LogitechMonoLcd(args.app_name, args.dll_name) as lcd:
        while True:
            lines = [build_header_line(args.target), "Current: Starting", "Switch to: -", build_button_legend_line()]

            now = time.monotonic()
            if now >= next_query_at:
                try:
                    current_input = send_command(
                        "SI?",
                        target=args.target,
                        fallback_ip=args.fallback_ip,
                        port=args.port,
                        timeout=args.timeout,
                        expect_reply=True,
                    )
                    current_error = False
                except (ConnectionError, OSError) as exc:
                    current_error = True
                    current_input = type(exc).__name__
                    pending_index = None
                    lines = [
                        build_header_line(args.target),
                        "Offline",
                        type(exc).__name__,
                        build_button_legend_line(),
                    ]

                next_query_at = now + query_interval

            if not current_error and pending_index is None and current_input in browse_inputs:
                pending_index = browse_inputs.index(current_input)

            if not current_error:
                pressed_prev, button_states[LOGI_LCD_MONO_BUTTON_0] = handle_button_edge(
                    lcd.is_button_pressed(LOGI_LCD_MONO_BUTTON_0),
                    button_states[LOGI_LCD_MONO_BUTTON_0],
                )
                pressed_next, button_states[LOGI_LCD_MONO_BUTTON_1] = handle_button_edge(
                    lcd.is_button_pressed(LOGI_LCD_MONO_BUTTON_1),
                    button_states[LOGI_LCD_MONO_BUTTON_1],
                )
                pressed_select, button_states[LOGI_LCD_MONO_BUTTON_2] = handle_button_edge(
                    lcd.is_button_pressed(LOGI_LCD_MONO_BUTTON_2),
                    button_states[LOGI_LCD_MONO_BUTTON_2],
                )

                if browse_inputs:
                    if pending_index is None:
                        pending_index = 0

                    if pressed_prev:
                        pending_index = (pending_index - 1) % len(browse_inputs)

                    if pressed_next:
                        pending_index = (pending_index + 1) % len(browse_inputs)

                    if pressed_select and pending_index is not None:
                        selected_input = browse_inputs[pending_index]
                        try:
                            send_command(
                                selected_input,
                                target=args.target,
                                fallback_ip=args.fallback_ip,
                                port=args.port,
                                timeout=args.timeout,
                                expect_reply=False,
                            )
                            current_input = selected_input
                            current_error = False
                            next_query_at = time.monotonic() + query_interval
                        except (ConnectionError, OSError):
                            current_error = True
                            lines = [
                                build_header_line(args.target),
                                "Select failed",
                                fit_line(selected_input),
                                build_button_legend_line(),
                            ]

                pending_input = browse_inputs[pending_index] if pending_index is not None and browse_inputs else None
                if not current_error:
                    lines = build_lcd_lines(current_input, args.target, pending_input)

            if not lcd.is_connected():
                lines = [build_header_line(args.target), "LCD missing", "Check device", build_button_legend_line()]

            if lines != last_lines:
                lcd.set_lines(lines)
                last_lines = lines

            lcd.update()
            time.sleep(button_poll_interval)


def select_input(args: argparse.Namespace) -> int:
    send_command(
        args.input_name,
        target=args.target,
        fallback_ip=args.fallback_ip,
        port=args.port,
        timeout=args.timeout,
        expect_reply=False,
    )
    print(args.input_name)
    return 0


def cycle_input(args: argparse.Namespace) -> int:
    current = send_command(
        "SI?",
        target=args.target,
        fallback_ip=args.fallback_ip,
        port=args.port,
        timeout=args.timeout,
        expect_reply=True,
    )

    cycle_inputs = tuple(args.cycle_inputs)
    try:
        index = cycle_inputs.index(current)
        next_input = cycle_inputs[(index + 1) % len(cycle_inputs)]
    except ValueError:
        next_input = cycle_inputs[0]

    send_command(
        next_input,
        target=args.target,
        fallback_ip=args.fallback_ip,
        port=args.port,
        timeout=args.timeout,
        expect_reply=False,
    )
    print(next_input)
    return 0


def add_common_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--target", default=DEFAULT_TARGET, help="Host name or IP of the AVR")
    parser.add_argument("--fallback-ip", help="Optional IP to try if name resolution fails")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Control port, default 23")
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help="Socket timeout in seconds, default 0.75",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Control Denon AVR input selection")
    subparsers = parser.add_subparsers(dest="command", required=True)

    list_parser = subparsers.add_parser("list-inputs", help="List common Denon input tokens")
    list_parser.set_defaults(handler=list_inputs)

    lcd_parser = subparsers.add_parser(
        "lcd-monitor",
        help="Continuously show the current AVR input on a Logitech monochrome LCD",
    )
    lcd_parser.add_argument(
        "--interval",
        type=float,
        default=1.0,
        help="AVR refresh interval in seconds, default 1.0",
    )
    lcd_parser.add_argument(
        "--app-name",
        default="Denon AVR",
        help="Friendly app name shown to Logitech software",
    )
    lcd_parser.add_argument(
        "--dll-name",
        default="LogitechLcd.dll",
        help="DLL name or path, default LogitechLcd.dll",
    )
    lcd_parser.add_argument(
        "--cycle-inputs",
        nargs="+",
        default=list(DEFAULT_LCD_BROWSE_INPUTS),
        help="Input tokens available when browsing with the LCD buttons",
    )
    add_common_arguments(lcd_parser)
    lcd_parser.set_defaults(handler=monitor_lcd)

    query_parser = subparsers.add_parser("query", help="Query the current input")
    add_common_arguments(query_parser)
    query_parser.set_defaults(handler=query_input)

    select_parser = subparsers.add_parser("select", help="Select an input, for example SIBD")
    select_parser.add_argument("input_name", help="Denon input token such as SIBD or SITV")
    add_common_arguments(select_parser)
    select_parser.set_defaults(handler=select_input)

    cycle_parser = subparsers.add_parser("cycle", help="Cycle through a predefined input list")
    cycle_parser.add_argument(
        "--cycle-inputs",
        nargs="+",
        default=list(DEFAULT_LCD_BROWSE_INPUTS),
        help="Input tokens to rotate through",
    )
    add_common_arguments(cycle_parser)
    cycle_parser.set_defaults(handler=cycle_input)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())