"""Write parameters to the board, with readback and passes across reboots."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .diffing import VerifyResult, compare_expected
from .errors import ToolError
from .params import FORBIDDEN, format_value, values_equal

MAX_REBOOTS = 4

# Write switches first: dependent parameters appear after them.
SWITCH_RE = re.compile(r".*_(ENABLE|ENABLED|EN|TYPE|MONITOR)\d?")

RISKY = [
  (r"ARMING_.*", "motor arming rules"),
  (r"BRD_SAFETY.*", "safety switch"),
  (r"SERVO\d+_FUNCTION", "output assignment: actuators may move"),
  (r"(MOT|Q_M)_PWM_TYPE", "motor ESC protocol"),
  (r"SERIAL0_.*", "USB port: the connection may be lost"),
  (r"(SYSID_THISMAV|MAV_SYSID)", "vehicle ID: --sysid will change after writing"),
]


def risk(name: str) -> str | None:
  return next((why for pattern, why in RISKY if re.fullmatch(pattern, name)), None)


@dataclass
class Outcome:
  result: VerifyResult
  written: int
  stopped: str | None = None

  @property
  def ok(self) -> bool:
    return not (self.result.mismatched or self.result.missing or self.stopped)


def check_values(desired: dict[str, float]) -> None:
  forbidden = FORBIDDEN & desired.keys()
  if forbidden:
    raise ToolError(f"These parameters must not be written: {', '.join(sorted(forbidden))}")


def _write_pass(link: Any, desired: dict[str, float], current: dict[str, float], say) -> int:
  pending = [n for n, v in desired.items() if n in current and not values_equal(v, current[n])]
  pending.sort(key=lambda n: (not SWITCH_RE.fullmatch(n), n))
  for name in pending:
    got = link.write_param(name, desired[name])
    want = format_value(desired[name])
    if got is None:
      say(f"  {name}: no response from the board")
    elif values_equal(got, desired[name]):
      say(f"  {name} = {want}")
    else:
      say(f"  {name}: wrote {want}, read back {format_value(got)}")
  return len(pending)


def apply_params(
  link: Any,
  desired: dict[str, float],
  current: dict[str, float],
  reboot: Callable[[], Any | None],
  say: Callable[[str], None],
) -> Outcome:
  """Write desired values. reboot() asks the user to reboot the board and returns
  a new link, or None if the user declined.
  """
  check_values(desired)
  written = reboots = 0
  before_reboot: set[str] | None = None

  while True:
    # Parameters may appear right after a switch is set, so keep writing
    # while each pass reveals new names.
    while True:
      known = current.keys() & desired.keys()
      wrote = _write_pass(link, desired, current, say)
      written += wrote
      if wrote:
        current = link.fetch_all()
      if not (current.keys() & desired.keys()) - known:
        break

    result = compare_expected(desired, current)
    unresolved = result.mismatched.keys() | result.missing.keys()
    if not unresolved:
      return Outcome(result, written)
    if before_reboot is not None and not before_reboot - unresolved:
      return Outcome(result, written, "the reboot did not help")
    if reboots >= MAX_REBOOTS:
      return Outcome(result, written, "too many reboots")

    say(f"\nNot applied: {len(unresolved)}. A reboot may be needed:")
    for name in sorted(unresolved):
      say(f"  {name}" + (" (parameter not present yet)" if name in result.missing else ""))
    before_reboot = unresolved
    new_link = reboot()
    if new_link is None:
      return Outcome(result, written, "reboot cancelled")
    link = new_link
    reboots += 1
    current = link.fetch_all()
