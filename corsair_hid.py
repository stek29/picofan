from micropython import const
import machine
import micropython
import time
import usb.device
from usb.device.hid import HIDInterface

_VID_CORSAIR = const(0x1B1C)
_PID_COMMANDER_PRO = const(0x0C10)

_OUT_REPORT_LEN = const(63)
_IN_REPORT_LEN = const(16)

_STATUS_OK = const(0x00)
_STATUS_INVALID_CMD = const(0x01)
_STATUS_INVALID_ARGS = const(0x10)
_STATUS_TEMP_DISCONNECTED = const(0x11)
_STATUS_FAN_NOT_PWM = const(0x12)

_CTL_GET_FW_VER = const(0x02)
_CTL_GET_BL_VER = const(0x06)
_CTL_GET_TMP_CNCT = const(0x10)
_CTL_GET_TMP = const(0x11)
_CTL_GET_VOLT = const(0x12)
_CTL_GET_FAN_CNCT = const(0x20)
_CTL_GET_FAN_RPM = const(0x21)
_CTL_GET_FAN_PWM = const(0x22)
_CTL_SET_FAN_FPWM = const(0x23)
_CTL_SET_FAN_TARGET = const(0x24)

_NUM_FANS = const(6)
_NUM_TEMPS = const(4)

_EP_IN_FLAG = const(1 << 7)
_INTERFACE_CLASS = const(0x03)
_INTERFACE_SUBCLASS_NONE = const(0x00)
_INTERFACE_PROTOCOL_NONE = const(0x00)

_REPORT_DESC = (
    b"\x06\x00\xFF"  # Usage Page (Vendor Defined 0xFF00)
    b"\x09\x01"  # Usage (0x01)
    b"\xA1\x01"  # Collection (Application)
    b"\x09\x02"  # Usage (0x02)
    b"\x15\x00"  # Logical Minimum (0)
    b"\x26\xFF\x00"  # Logical Maximum (255)
    b"\x75\x08"  # Report Size (8)
    b"\x95\x3F"  # Report Count (63)
    b"\x91\x02"  # Output (Data,Var,Abs)
    b"\x09\x03"  # Usage (0x03)
    b"\x75\x08"  # Report Size (8)
    b"\x95\x10"  # Report Count (16)
    b"\x81\x02"  # Input (Data,Var,Abs)
    b"\xC0"  # End Collection
)


def _clamp(value, lo, hi):
    if value < lo:
        return lo
    if value > hi:
        return hi
    return value


def _fan_mode(fan):
    if hasattr(fan, "mode"):
        return fan.mode()
    return "manual"


class CorsairCommanderProDevice:
    def __init__(self, fans, temp_sensors=None):
        self._fans = fans or []
        self._temps = temp_sensors or []
        self._fw_ver = (1, 2, 3)
        self._bl_ver = (1, 0)
        self._handlers = {
            _CTL_GET_FW_VER: self._cmd_get_fw_ver,
            _CTL_GET_BL_VER: self._cmd_get_bl_ver,
            _CTL_GET_TMP_CNCT: self._cmd_get_tmp_cnct,
            _CTL_GET_TMP: self._cmd_get_tmp,
            _CTL_GET_VOLT: self._cmd_get_volt,
            _CTL_GET_FAN_CNCT: self._cmd_get_fan_cnct,
            _CTL_GET_FAN_RPM: self._cmd_get_fan_rpm,
            _CTL_GET_FAN_PWM: self._cmd_get_fan_pwm,
            _CTL_SET_FAN_FPWM: self._cmd_set_fan_fpwm,
            _CTL_SET_FAN_TARGET: self._cmd_set_fan_target,
        }

    def handle_report(self, report_bytes):
        if not report_bytes:
            return None
        command = report_bytes[0]
        if command not in self._handlers and len(report_bytes) > 1:
            candidate = report_bytes[1]
            if candidate in self._handlers:
                report_bytes = report_bytes[1:]
                command = report_bytes[0]
        arg1 = report_bytes[1] if len(report_bytes) > 1 else 0
        arg2 = report_bytes[2] if len(report_bytes) > 2 else 0
        arg3 = report_bytes[3] if len(report_bytes) > 3 else 0

        resp = bytearray(_IN_REPORT_LEN)
        handler = self._handlers.get(command)
        if not handler:
            resp[0] = _STATUS_INVALID_CMD
            return resp

        status = handler(resp, arg1, arg2, arg3)

        resp[0] = status
        return resp

    def _cmd_get_fw_ver(self, resp, _arg1, _arg2, _arg3):
        resp[1] = self._fw_ver[0]
        resp[2] = self._fw_ver[1]
        resp[3] = self._fw_ver[2]
        return _STATUS_OK

    def _cmd_get_bl_ver(self, resp, _arg1, _arg2, _arg3):
        resp[1] = self._bl_ver[0]
        resp[2] = self._bl_ver[1]
        return _STATUS_OK

    def _cmd_get_tmp_cnct(self, resp, _arg1, _arg2, _arg3):
        for i in range(_NUM_TEMPS):
            sensor = self._temps[i] if i < len(self._temps) else None
            resp[1 + i] = 1 if sensor and sensor.available() else 0
        return _STATUS_OK

    def _cmd_get_tmp(self, resp, arg1, _arg2, _arg3):
        channel = arg1
        if channel >= _NUM_TEMPS:
            return _STATUS_INVALID_ARGS
        sensor = self._temps[channel] if channel < len(self._temps) else None
        if not sensor or not sensor.available():
            return _STATUS_TEMP_DISCONNECTED
        temp_c = sensor.read_celsius()
        if temp_c is None:
            return _STATUS_TEMP_DISCONNECTED
        temp_cd = int(temp_c * 100)
        temp_cd = _clamp(temp_cd, -32768, 32767)
        temp_u16 = temp_cd & 0xFFFF
        resp[1] = (temp_u16 >> 8) & 0xFF
        resp[2] = temp_u16 & 0xFF
        return _STATUS_OK

    def _cmd_get_volt(self, resp, arg1, _arg2, _arg3):
        rail = arg1
        if rail > 2:
            return _STATUS_INVALID_ARGS
        resp[1] = 0
        resp[2] = 0
        return _STATUS_OK

    def _cmd_get_fan_cnct(self, resp, _arg1, _arg2, _arg3):
        for i in range(_NUM_FANS):
            fan = self._fans[i] if i < len(self._fans) else None
            resp[1 + i] = 2 if fan else 0
        return _STATUS_OK

    def _cmd_get_fan_rpm(self, resp, arg1, _arg2, _arg3):
        channel = arg1
        if channel >= _NUM_FANS:
            return _STATUS_INVALID_CMD
        fan = self._fans[channel] if channel < len(self._fans) else None
        rpm = int(fan.rpm()) if fan else 0
        rpm = _clamp(rpm, 0, 65535)
        resp[1] = (rpm >> 8) & 0xFF
        resp[2] = rpm & 0xFF
        return _STATUS_OK

    def _cmd_get_fan_pwm(self, resp, arg1, _arg2, _arg3):
        channel = arg1
        if channel >= _NUM_FANS:
            return _STATUS_INVALID_CMD
        fan = self._fans[channel] if channel < len(self._fans) else None
        if fan and _fan_mode(fan) == "target_rpm":
            return _STATUS_FAN_NOT_PWM
        duty = int(fan.duty_percent()) if fan else 0
        duty = _clamp(duty, 0, 100)
        resp[1] = duty
        return _STATUS_OK

    def _cmd_set_fan_fpwm(self, _resp, arg1, arg2, _arg3):
        channel = arg1
        duty = _clamp(arg2, 0, 100)
        print("corsair hid: set fan pwm channel=%d duty=%d" % (channel, duty))
        if channel >= _NUM_FANS:
            return _STATUS_INVALID_CMD
        fan = self._fans[channel] if channel < len(self._fans) else None
        if fan:
            fan.set_duty_percent(duty)
        return _STATUS_OK

    def _cmd_set_fan_target(self, _resp, arg1, arg2, arg3):
        channel = arg1
        target = (arg2 << 8) | arg3
        print("corsair hid: set fan target channel=%d target=%d" % (channel, target))
        if channel >= _NUM_FANS:
            return _STATUS_INVALID_CMD
        fan = self._fans[channel] if channel < len(self._fans) else None
        if fan and hasattr(fan, "set_target_rpm"):
            fan.set_target_rpm(target)
            return _STATUS_OK
        if fan:
            return _STATUS_INVALID_CMD
        return _STATUS_OK


class CorsairCommanderProInterface(HIDInterface):
    def __init__(self, handler, interface_str="Corsair Commander Pro"):
        super().__init__(
            _REPORT_DESC,
            set_report_buf=bytearray(_OUT_REPORT_LEN),
            protocol=_INTERFACE_PROTOCOL_NONE,
            interface_str=interface_str,
        )
        self._handler = handler
        self._int_ep = None
        self._out_ep = None
        self._out_buf = bytearray(64)
        self._pending = []

    def num_eps(self):
        return 2

    def desc_cfg(self, desc, itf_num, ep_num, strs):
        desc.interface(
            itf_num,
            2,
            _INTERFACE_CLASS,
            _INTERFACE_SUBCLASS_NONE,
            _INTERFACE_PROTOCOL_NONE,
            len(strs) if self.interface_str else 0,
        )

        if self.interface_str:
            strs.append(self.interface_str)

        self.get_hid_descriptor(desc)

        self._int_ep = ep_num | _EP_IN_FLAG
        self._out_ep = ep_num + 1
        desc.endpoint(self._int_ep, "interrupt", _IN_REPORT_LEN, 8)
        desc.endpoint(self._out_ep, "interrupt", 64, 8)

        self.idle_rate = 0
        self.protocol = 1

    def on_open(self):
        super().on_open()
        self._queue_out()

    def on_reset(self):
        super().on_reset()
        self._pending = []

    def on_set_report(self, report_data, _report_id, _report_type):
        if report_data:
            state = machine.disable_irq()
            self._pending.append(bytes(report_data))
            machine.enable_irq(state)
        return True

    def _queue_out(self):
        if not self.is_open():
            return
        try:
            self.submit_xfer(self._out_ep, self._out_buf, self._on_out_done)
        except Exception:
            pass

    def _on_out_done(self, _ep_addr, _result, xferred_bytes):
        if xferred_bytes:
            state = machine.disable_irq()
            self._pending.append(bytes(self._out_buf[:xferred_bytes]))
            machine.enable_irq(state)
        self._queue_out()

    def pop_report(self):
        report = None
        state = machine.disable_irq()
        if self._pending:
            report = self._pending.pop(0)
        machine.enable_irq(state)
        return report

    def handle_pending(self):
        report = self.pop_report()
        if report is None:
            return False
        resp = self._handler.handle_report(report)
        if resp:
            self.send_report(resp)
        return True


def run_corsair_hid(
    fans,
    temp_sensors=None,
    poll_ms=10,
    manufacturer_str="Picofan",
    product_str="Commander Pico",
    builtin_driver=True,
):
    handler = CorsairCommanderProDevice(fans, temp_sensors)
    itf = CorsairCommanderProInterface(handler)
    usb.device.get().init(
        itf,
        builtin_driver=builtin_driver,
        id_vendor=_VID_CORSAIR,
        id_product=_PID_COMMANDER_PRO,
        manufacturer_str=manufacturer_str,
        product_str=product_str,
    )

    while True:
        if not itf.handle_pending():
            time.sleep_ms(poll_ms)
