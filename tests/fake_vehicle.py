"""ArduPilot simulator: speaks real MAVLink through an in-memory queue."""

import struct
from collections import deque

from pixparam.mav import mavutil

mavlink = mavutil.mavlink
INT32, REAL32 = mavlink.MAV_PARAM_TYPE_INT32, mavlink.MAV_PARAM_TYPE_REAL32


class FakeVehicle:
  """Object with the mavfile interface: .mav, recv_match(), close().

  gated: {condition: {name: value}} - parameters visible once enabled.
  The condition is (parameter, needs_reboot).
  """

  def __init__(self, params, gated=None, *, drop=(), armed=False, autopilot=None, sysid=1):
    self.params = dict(params)
    self.gated = gated or {}
    self.visible = set(params)
    self.drop = set(drop)  # indexes lost from the full list stream
    self.dead = set()  # indexes the board never answers
    self.lose_sets = 0
    self.read_only = set()
    self.revert_on_boot = {}
    self.armed = armed
    self.autopilot = mavlink.MAV_AUTOPILOT_ARDUPILOTMEGA if autopilot is None else autopilot
    self.sysid = sysid
    self.sent = []  # types of all messages received from the tool
    self.set_order = []
    self.after_list = None
    self.closed = 0
    self.queue = deque()
    self._out = mavlink.MAVLink(None, srcSystem=sysid, srcComponent=1)
    self._parse_gcs = mavlink.MAVLink(None)
    self._parse_vehicle = mavlink.MAVLink(None)
    self._parse_gcs.robust_parsing = self._parse_vehicle.robust_parsing = True
    self.mav = mavlink.MAVLink(self, srcSystem=255, srcComponent=0)
    self._reveal(boot=False)

  # --- tool side ---
  def write(self, buf):
    for msg in self._parse_gcs.parse_buffer(bytes(buf)) or []:
      self._handle(msg)

  def recv_match(self, type=None, blocking=False, timeout=None):
    if not self.queue:
      self.heartbeat()
      return None
    msg = self.queue.popleft()
    return msg if msg.get_type() in type else None

  def close(self):
    self.closed += 1

  # --- board side ---
  def _emit(self, msg, component=1):
    self._out.srcComponent = component
    self.queue.extend(self._parse_vehicle.parse_buffer(msg.pack(self._out)) or [])

  def heartbeat(self, component=1):
    mode = mavlink.MAV_MODE_FLAG_SAFETY_ARMED if self.armed else 0
    self._emit(mavlink.MAVLink_heartbeat_message(2, self.autopilot, mode, 0, 3, 3), component)

  def names(self):
    return sorted(self.visible)

  def _value(self, name, index=65535):
    value = self.params[name]
    kind = INT32 if float(value).is_integer() else REAL32
    self._emit(
      mavlink.MAVLink_param_value_message(name.encode(), value, kind, len(self.visible), index)
    )

  def _handle(self, msg):
    self.sent.append(msg.get_type())
    kind = msg.get_type()
    if kind == "PARAM_REQUEST_LIST":
      self.heartbeat(component=191)  # unrelated component on the same link
      for i, name in enumerate(self.names()):
        if i not in self.drop | self.dead:
          self._value(name, i)
      if self.after_list:
        self.after_list()
        self.after_list = None
    elif kind == "PARAM_REQUEST_READ":
      if msg.param_index >= 0:
        if msg.param_index not in self.dead:
          self._value(self.names()[msg.param_index], msg.param_index)
      elif msg.param_id in self.visible:
        self._value(msg.param_id)
    elif kind == "PARAM_SET":
      if self.lose_sets:
        self.lose_sets -= 1
        return
      name = msg.param_id
      if name not in self.visible:
        return
      self.set_order.append(name)
      if name not in self.read_only:
        self.params[name] = struct.unpack("<f", struct.pack("<f", msg.param_value))[0]
      self._reveal(boot=False)
      self._value(name)

  def _reveal(self, boot):
    for (switch, needs_boot), extra in self.gated.items():
      if self.params.get(switch) and (boot or not needs_boot):
        for name, value in extra.items():
          self.params.setdefault(name, value)
          self.visible.add(name)

  def reboot(self):
    self.queue.clear()
    self.params.update(self.revert_on_boot)
    self._reveal(boot=True)
