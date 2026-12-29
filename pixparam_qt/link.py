"""Board link that can also reset parameters and reboot.

pixparam.mav.ParamLink sends no commands on purpose. This subclass adds exactly
three: request the firmware version, reset the parameters, reboot.
"""

from __future__ import annotations

import time

from pixparam.errors import ToolError
from pixparam.mav import AUTOPILOT_COMPONENT, ParamLink, mavutil

mavlink = mavutil.mavlink

RESET_PARAMETERS = (mavlink.MAV_CMD_PREFLIGHT_STORAGE, 2)
REBOOT = (mavlink.MAV_CMD_PREFLIGHT_REBOOT_SHUTDOWN, 1)
REQUEST_VERSION = (mavlink.MAV_CMD_REQUEST_MESSAGE, mavlink.MAVLINK_MSG_ID_AUTOPILOT_VERSION)


class BoardLink(ParamLink):
  command_timeout = 5.0

  def _send_command(self, command: tuple[int, int]) -> None:
    try:
      self._conn.mav.command_long_send(
        self.sysid, AUTOPILOT_COMPONENT, command[0], 0, command[1], 0, 0, 0, 0, 0, 0
      )
    except (OSError, ValueError) as exc:
      raise ToolError(f"Connection to the board lost: {exc}") from None

  def _wait(self, kind: str, accept):
    deadline = time.monotonic() + self.command_timeout
    while (left := deadline - time.monotonic()) > 0:
      try:
        msg = self._conn.recv_match(type=[kind], blocking=True, timeout=left)
      except (OSError, TypeError, ValueError) as exc:
        raise ToolError(f"Connection to the board lost: {exc}") from None
      if msg is None or msg.get_srcComponent() != AUTOPILOT_COMPONENT:
        continue
      if msg.get_srcSystem() == self.sysid and accept(msg):
        return msg
    return None

  def _command(self, command: tuple[int, int], what: str) -> None:
    for _ in range(3):
      self._send_command(command)
      ack = self._wait("COMMAND_ACK", lambda m: m.command == command[0])
      if ack is None:
        continue
      if ack.result != mavlink.MAV_RESULT_ACCEPTED:
        raise ToolError(f"The board refused to {what} (MAV_RESULT={ack.result})")
      return
    raise ToolError(f"The board did not confirm the command to {what}")

  def firmware_hash(self) -> str:
    """Git hash of the running firmware, 8 characters."""
    for _ in range(3):
      self._send_command(REQUEST_VERSION)
      msg = self._wait("AUTOPILOT_VERSION", lambda m: True)
      if msg is not None:
        return bytes(msg.flight_custom_version).rstrip(b"\0").decode("ascii", "replace")
    raise ToolError("The board did not report its firmware version")

  def _require_disarmed(self) -> None:
    # ArduPilot does not check this itself before erasing the parameters.
    self.wait_vehicle(self.command_timeout)
    if self.armed:
      raise ToolError("The vehicle is armed. Disarm it and try again.")

  def reset_parameters(self) -> None:
    self._require_disarmed()
    self._command(RESET_PARAMETERS, "reset the parameters")

  def reboot(self) -> None:
    self._require_disarmed()
    self._command(REBOOT, "reboot")
