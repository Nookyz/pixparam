"""Write a parameter file to the board, asking the user through callbacks. No Qt here."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from pixparam.applier import apply_params, check_values
from pixparam.diffing import VerifyResult, compare_expected
from pixparam.errors import ToolError
from pixparam.mav import ParamLink
from pixparam.params import load_file, write_file

from . import job


@dataclass
class WriteReport:
  outcome: str  # done, unchanged, declined, incomplete
  written: int = 0
  backup: Path | None = None
  undo: Path | None = None
  reason: str = ""
  result: VerifyResult = field(default_factory=lambda: VerifyResult({}, {}, {}))


class ParameterWriter:
  open_timeout = 15.0

  def __init__(
    self,
    port: str,
    path: str | Path,
    backup_dir: str | Path,
    *,
    ask: Callable[[str, object], bool],
    on_log: Callable[[str], None],
    on_progress: Callable[[int, int], None],
    check_cancel: Callable[[], None],
  ):
    """ask("review", VerifyResult) and ask("reboot", error text) wait for the user."""
    self.port, self.path, self.backup_dir = port, Path(path), Path(backup_dir)
    self.ask, self.on_log, self.on_progress = ask, on_log, on_progress
    self.check_cancel = check_cancel
    self.link: ParamLink | None = None

  def run(self) -> WriteReport:
    try:
      return self._run()
    finally:
      if self.link is not None:
        self.link.close()

  def _progress(self, done: int, total: int) -> None:
    self.check_cancel()
    self.on_progress(done, total)

  def _open(self, port: str) -> ParamLink:
    return job.open_link(ParamLink, port, self.open_timeout, writable=True, progress=self._progress)

  def _run(self) -> WriteReport:
    desired = load_file(self.path).values
    check_values(desired)
    serial = job.usb_serial(self.port)
    self.link = self._open(self.port)
    if self.link.armed:
      raise ToolError("The vehicle is armed. Disarm it and try again.")

    current = self.link.fetch_all()
    backup = job.backup_path(self.backup_dir, "backup", self.port, serial)
    write_file(backup, current, [f"Before writing {self.path.name}"])
    self.on_log(f"Backup saved: {backup}")

    plan = compare_expected(desired, current)
    if not plan.mismatched and not plan.missing:
      return WriteReport("unchanged", backup=backup)
    if not self.ask("review", plan):
      return WriteReport("declined", backup=backup)

    undo = None
    if plan.mismatched:
      undo = job.backup_path(self.backup_dir, "undo", self.port, serial)
      write_file(undo, {name: got for name, (_, got) in plan.mismatched.items()})

    def say(text: str) -> None:
      self.on_log(text.strip("\n"))
      self.check_cancel()

    def reboot() -> ParamLink | None:
      self.link.close()
      error = ""
      while self.ask("reboot", error):
        for port in job.candidates(self.port, serial):
          try:
            self.link = self._open(port)
            return self.link
          except ToolError as exc:
            error = str(exc)
        error = error or "The board is not connected."
      return None

    try:
      outcome = apply_params(self.link, desired, current, reboot, say)
    except (ToolError, job.Cancelled) as exc:
      text = str(exc) or "Stopped by the user."
      where = f"\nThe previous values are in {undo}" if undo else ""
      raise ToolError(f"{text} Some parameters may already be written.{where}") from None
    return WriteReport(
      "done" if outcome.ok else "incomplete",
      outcome.written,
      backup,
      undo,
      outcome.stopped or "",
      outcome.result,
    )
