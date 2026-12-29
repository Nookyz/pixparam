"""Make a flashed board use the parameters embedded in its firmware. No Qt here.

Values saved on the board override embedded ones, so the parameters are reset.
Everything that can be checked is checked before the reset.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from pixparam import apj, romfs
from pixparam.diffing import compare_expected
from pixparam.errors import ToolError
from pixparam.mav import ParamLink, open_connection
from pixparam.params import format_value, write_file

from .link import BoardLink

STAGES = ("Firmware file", "Connection", "Backup", "Parameter reset", "Reboot", "Verification")


BAUD = 115200


class Cancelled(Exception):
  pass


@dataclass
class Report:
  total: int
  backup: Path | None
  # name, expected value, value on the board
  problems: list[tuple[str, str, str]] = field(default_factory=list)

  @property
  def ok(self) -> bool:
    return not self.problems


def embedded_defaults(fw: apj.Firmware) -> dict[str, float]:
  """Embedded values in the order the firmware applies them: ROMFS, then PARMDEF."""
  values: dict[str, float] = {}
  text = romfs.read_defaults(fw)
  if text is not None:
    values.update(apj.parse_embedded(text).values)
  area = apj.read_embedded(apj.load_apj_tool(), fw.path)
  if area is not None:
    values.update(apj.parse_embedded(area.text).values)
  return values


def list_ports() -> list:
  from serial.tools import list_ports as serial_ports

  return sorted(serial_ports.comports(), key=lambda p: p.device)


def usb_serial(port: str) -> str | None:
  return next((p.serial_number for p in list_ports() if p.device == port), None)


def candidates(port: str, serial: str | None) -> list[str]:
  """Ports where the same board may be: its number can change after a reboot."""
  if not serial:
    return [port]
  found = [p.device for p in list_ports() if p.serial_number == serial]
  return sorted(found, key=lambda device: device != port)


def open_link(kind: type[ParamLink], port: str, timeout: float, **kwargs) -> ParamLink:
  link = kind(open_connection(port, BAUD), **kwargs)
  try:
    link.wait_vehicle(timeout)
  except BaseException:
    link.close()
    raise
  return link


def backup_path(folder: Path, kind: str, port: str, serial: str | None) -> Path:
  stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
  board = re.sub(r"\W+", "_", serial or port).strip("_")
  return folder / f"{kind}-{stamp}-{board}.param"


def stages(*, backup: bool) -> list[str]:
  return [name for name in STAGES if backup or name != "Backup"]


class BoardSetup:
  boot_timeout = 60.0
  settle = 2.0  # time for the old USB port to disappear after the reboot command
  poll = 0.5

  def __init__(
    self,
    port: str,
    firmware: str | Path,
    *,
    backup_dir: str | Path | None = None,
    on_stage: Callable[[int], None] = lambda index: None,
    on_progress: Callable[[int, int], None] = lambda done, total: None,
    on_log: Callable[[str], None] = lambda text: None,
    cancelled: Callable[[], bool] = lambda: False,
  ):
    self.port = port
    self.firmware = Path(firmware)
    # None: the previous parameters are not saved.
    self.backup_dir = Path(backup_dir) if backup_dir else None
    self.stages = stages(backup=self.backup_dir is not None)
    self.on_stage, self.on_progress, self.on_log = on_stage, on_progress, on_log
    self.cancelled = cancelled
    self.link: BoardLink | None = None

  def run(self) -> Report:
    try:
      return self._run()
    finally:
      if self.link is not None:
        self.link.close()

  def _stage(self, name: str) -> None:
    self.on_stage(self.stages.index(name))

  def _check_cancel(self) -> None:
    if self.cancelled():
      raise Cancelled

  def _progress(self, done: int, total: int) -> None:
    self._check_cancel()
    self.on_progress(done, total)

  def _run(self) -> Report:
    self._stage("Firmware file")
    fw = apj.load_firmware(self.firmware)
    expected = embedded_defaults(fw)
    if not expected:
      raise ToolError(f"{fw.path.name} has no embedded parameters, nothing to apply")
    git = fw.meta.get("git_identity")
    if not isinstance(git, str) or len(git) < 7:
      raise ToolError(f"{fw.path.name} does not say which commit it was built from")
    self.on_log(f"Embedded parameters: {len(expected)}")

    self._check_cancel()
    self._stage("Connection")
    serial = usb_serial(self.port)
    self.link = self._open(self.port, 30.0)
    running = self.link.firmware_hash()
    if not running or running[:7] != git[:7]:
      raise ToolError(
        f"The board runs firmware {running or 'unknown'}, the file is {git}. Flash the file first."
      )
    self.on_log(f"Connected: {self.link.vehicle_name}, firmware {running}")

    backup, saved = None, ""
    if self.backup_dir is not None:
      self._stage("Backup")
      current = self.link.fetch_all()
      backup = backup_path(self.backup_dir, "backup", self.port, serial)
      write_file(backup, current, [f"Before parameter reset, port {self.port}"])
      self.on_log(f"Backup: {backup} ({len(current)} parameters)")
      saved = f"\nPrevious parameters are saved in {backup}"

    self._check_cancel()
    # From here to the reboot the job cannot be cancelled: the values in memory
    # no longer match the erased storage.
    self._stage("Parameter reset")
    try:
      self.link.reset_parameters()
      self.on_log("Parameters reset")
      self._stage("Reboot")
      self.link.reboot()
      self.link.close()
      self.link = None
      self.link = self._reconnect(serial)
      self._stage("Verification")
      actual = self.link.fetch_all()
    except Cancelled:
      raise ToolError(
        f"Cancelled before verification, but the parameters are already reset.{saved}"
      ) from None
    except ToolError as exc:
      raise ToolError(f"{exc}{saved}") from None

    result = compare_expected(expected, actual)
    problems = [
      (name, format_value(want), format_value(got))
      for name, (want, got) in result.mismatched.items()
    ]
    problems += [(name, format_value(want), "missing") for name, want in result.missing.items()]
    self.on_log(f"Checked: {len(expected)}, mismatches: {len(problems)}")
    return Report(len(expected), backup, problems)

  def _open(self, port: str, timeout: float) -> BoardLink:
    return open_link(BoardLink, port, timeout, progress=self._progress)

  def _reconnect(self, serial: str | None) -> BoardLink:
    time.sleep(self.settle)
    deadline = time.monotonic() + self.boot_timeout
    while time.monotonic() < deadline:
      for port in candidates(self.port, serial):
        self._check_cancel()
        try:
          link = self._open(port, 5.0)
        except ToolError:
          continue  # still booting, or the bootloader's port
        self.on_log(f"The board is back on {port}")
        return link
      self._check_cancel()
      time.sleep(self.poll)
    raise ToolError("The board did not come back after the reboot. Reconnect the USB cable.")
