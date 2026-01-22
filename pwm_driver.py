from machine import Pin, PWM

class PwmOutput:
    def __init__(self, pin, freq=25000, invert=False):
        self._pwm = PWM(Pin(pin))
        self._pwm.freq(freq)
        self._invert = invert
        self._duty_u16 = 0
        self.set_duty_u16(0)

    def set_duty_u16(self, duty_u16):
        if duty_u16 < 0:
            duty_u16 = 0
        if duty_u16 > 65535:
            duty_u16 = 65535

        self._duty_u16 = int(duty_u16)
        duty_hw = self._duty_u16
        if self._invert:
            duty_hw = 65535 - duty_hw

        self._pwm.duty_u16(duty_hw)

    def set_duty_percent(self, percent):
        if percent < 0:
            percent = 0
        if percent > 100:
            percent = 100
        duty_u16 = int(percent * 65535 / 100)
        self.set_duty_u16(duty_u16)

    def duty_percent(self):
        return self._duty_u16 * 100.0 / 65535.0

    def duty_u16(self):
        return self._duty_u16

    def deinit(self):
        # Best-effort full-on before releasing PWM hardware.
        try:
            self.set_duty_u16(65535)
        except Exception:
            pass
        try:
            self._pwm.deinit()
        except Exception:
            pass
