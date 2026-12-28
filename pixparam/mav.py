"""Parameter exchange over MAVLink.

Safety: messages are sent only through ParamLink._send, which allows nothing but
parameter requests and, if the link was opened for writing, PARAM_SET.
The tool never sends commands (COMMAND_LONG, RC_OVERRIDE, SET_MODE and others).
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from typing import Any

os.environ.setdefault("MAVLINK20", "1")

from pymavlink import mavutil  # noqa: E402

from .errors import ToolError  # noqa: E402
from .params import FORBIDDEN, NAME_RE, format_value, to_f32  # noqa: E402

READ_MESSAGES = frozenset({"param_request_list", "param_request_read"})
WRITE_MESSAGES = frozenset({"param_set"})

NO_INDEX = 65535  # marks a PARAM_VALUE sent outside the full list
ARMED = mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED
ARDUPILOT = mavutil.mavlink.MAV_AUTOPILOT_ARDUPILOTMEGA
AUTOPILOT_COMPONENT = mavutil.mavlink.MAV_COMP_ID_AUTOPILOT1

BATCH = 20  # how many lost parameters to request at once


def open_connection(port: str, baud: int) -> Any:
  try:
    return mavutil.mavlink_connection(port, baud=baud, source_system=255)
  except Exception as exc:  # pyserial and pymavlink raise different types
    raise ToolError(
      f"Could not open {port}: {exc}. Check the port name and close Mission Planner/QGroundControl."
    ) from None


class ParamLink:
  def __init__(
    self,
    conn: Any,
    *,
    writable: bool = False,
    sysid: int | None = None,
    idle: float = 1.5,
    reply_timeout: float = 1.0,
    retries: int = 5,
    progress: Callable[[int, int], None] | None = None,
  ):
    self._conn = conn
    self._allowed = READ_MESSAGES | (WRITE_MESSAGES if writable else frozenset())
    self.sysid = sysid
    self.vehicle_type: int | None = None
    self.armed = False
    self.idle = idle
    self.reply_timeout = reply_timeout
    self.retries = retries
    self.progress = progress
    self.types: dict[str, int] = {}

  def close(self) -> None:
    self._conn.close()

  # --- low level ------------------------------------------------------

  def _send(self, message: str, *args: Any) -> None:
    if message not in self._allowed:
      raise RuntimeError(f"Sending {message} is not allowed")
    try:
      getattr(self._conn.mav, f"{message}_send")(self.sysid, AUTOPILOT_COMPONENT, *args)
    except (OSError, ValueError) as exc:  # SerialException is a subclass of OSError
      raise ToolError(f"Connection to the board lost: {exc}") from None

  def _recv(self, timeout: float) -> Any | None:
    """Next HEARTBEAT or PARAM_VALUE from the autopilot."""
    deadline = time.monotonic() + timeout
    while (left := deadline - time.monotonic()) > 0:
      try:
        msg = self._conn.recv_match(type=["HEARTBEAT", "PARAM_VALUE"], blocking=True, timeout=left)
      except (OSError, TypeError, ValueError) as exc:
        raise ToolError(f"Connection to the board lost: {exc}") from None
      if msg is None:
        continue
      if msg.get_srcComponent() != AUTOPILOT_COMPONENT:
        continue
      if self.sysid is not None and msg.get_srcSystem() != self.sysid:
        continue
      if msg.get_type() == "HEARTBEAT":
        self.armed = bool(msg.base_mode & ARMED)
      return msg
    return None

  def _param(self, msg: Any) -> tuple[str, float]:
    name, value = msg.param_id, to_f32(msg.param_value)
    if isinstance(name, bytes):
      name = name.decode("ascii", "replace")
    name = name.rstrip("\0")
    if not NAME_RE.fullmatch(name):
      raise ToolError(f"The board sent an invalid parameter name: {name!r}")
    try:
      format_value(value)
    except ToolError:
      raise ToolError(f"The board sent an invalid value {name}={value}") from None
    self.types[name] = msg.param_type
    return name, value

  # --- operations -----------------------------------------------------

  def wait_vehicle(self, timeout: float = 15.0) -> None:
    deadline = time.monotonic() + timeout
    while (left := deadline - time.monotonic()) > 0:
      msg = self._recv(left)
      if msg is None or msg.get_type() != "HEARTBEAT":
        continue
      if msg.autopilot != ARDUPILOT:
        raise ToolError(f"The autopilot is not ArduPilot (MAV_AUTOPILOT={msg.autopilot})")
      self.sysid = msg.get_srcSystem()
      self.vehicle_type = msg.type
      return
    raise ToolError(
      f"No HEARTBEAT from the autopilot within {timeout:g} s. Check the port, baud rate and power."
    )

  @property
  def vehicle_name(self) -> str:
    entry = mavutil.mavlink.enums["MAV_TYPE"].get(self.vehicle_type)
    return entry.name if entry else str(self.vehicle_type)

  def fetch_all(self) -> dict[str, float]:
    """Read all parameters. An incomplete list is an error."""
    for _ in range(3):
      result = self._fetch_once()
      if result is not None:
        return result
    raise ToolError(
      "The number of parameters on the board keeps changing during the read; try again later"
    )

  def _fetch_once(self) -> dict[str, float] | None:
    by_index: dict[int, str] = {}
    values: dict[str, float] = {}
    count: int | None = None
    changed = False

    def collect(done: Callable[[], bool]) -> None:
      nonlocal count, changed
      quiet_since = time.monotonic()
      while not changed and not done():
        left = self.idle - (time.monotonic() - quiet_since)
        if left <= 0:
          return
        msg = self._recv(left)
        if msg is None or msg.get_type() != "PARAM_VALUE":
          continue
        quiet_since = time.monotonic()
        name, value = self._param(msg)
        if msg.param_index == NO_INDEX:
          if name in values:
            values[name] = value
          continue
        if count is None:
          count = msg.param_count
        elif msg.param_count != count:
          changed = True
          return
        if by_index.get(msg.param_index, name) != name:
          changed = True
          return
        by_index[msg.param_index] = name
        values[name] = value
        if self.progress:
          self.progress(len(by_index), count)

    def complete() -> bool:
      return count is not None and len(by_index) >= count

    for _ in range(self.retries):
      self._send("param_request_list")
      collect(complete)
      if by_index or changed:
        break
    if changed:
      return None
    if count is None:
      raise ToolError("The board did not respond to the parameter list request")

    failures = 0
    while missing := [i for i in range(count) if i not in by_index]:
      batch = missing[:BATCH]
      for index in batch:
        self._send("param_request_read", b"", index)
      collect(lambda: all(i in by_index for i in batch))
      if changed:
        return None
      if any(i in by_index for i in batch):
        failures = 0
        continue
      failures += 1
      if failures >= self.retries:
        raise ToolError(
          f"Received {len(by_index)} of {count} parameters; "
          f"no response for indexes {batch}. The incomplete file was not saved."
        )

    if len(by_index) != count or len(values) != count:
      raise ToolError(
        f"Inconsistent parameter list: {count} declared, "
        f"{len(by_index)} indexes, {len(values)} unique names"
      )
    return values

  def _wait_param(self, name: str) -> float | None:
    deadline = time.monotonic() + self.reply_timeout
    while (left := deadline - time.monotonic()) > 0:
      msg = self._recv(left)
      if msg is not None and msg.get_type() == "PARAM_VALUE":
        got, value = self._param(msg)
        if got == name:
          return value
    return None

  def read_param(self, name: str) -> float | None:
    for _ in range(self.retries):
      self._send("param_request_read", name.encode("ascii"), -1)
      value = self._wait_param(name)
      if value is not None:
        return value
    return None

  def write_param(self, name: str, value: float) -> float | None:
    """Write a parameter and read it back with a separate request."""
    if name in FORBIDDEN:
      raise ToolError(f"{name} must not be written: it may reset the parameters")
    for _ in range(self.retries):
      if self.armed:
        raise ToolError("The vehicle is armed. Writing stopped.")
      self._send("param_set", name.encode("ascii"), value, self.types[name])
      if self._wait_param(name) is not None:
        break
    return self.read_param(name)
