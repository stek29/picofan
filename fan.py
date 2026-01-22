class Fan:
    def __init__(self, pwm, tach, start_duty_percent=100.0):
        self._pwm = pwm
        self._tach = tach
        self._pwm.set_duty_percent(start_duty_percent)

    def set_duty_percent(self, percent):
        self._pwm.set_duty_percent(percent)

    def set_duty_u16(self, duty_u16):
        self._pwm.set_duty_u16(duty_u16)

    def duty_percent(self):
        return self._pwm.duty_percent()

    def duty_u16(self):
        return self._pwm.duty_u16()

    def rpm(self):
        return self._tach.rpm()

    def deinit(self):
        try:
            self._tach.deinit()
        except Exception:
            pass
        try:
            self._pwm.deinit()
        except Exception:
            pass
