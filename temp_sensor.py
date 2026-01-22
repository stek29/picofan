from machine import ADC

class TemperatureSensor:
    def available(self):
        return False

    def read_celsius(self):
        return None

    def deinit(self):
        pass

class BuiltInTemperatureSensor(TemperatureSensor):
    def __init__(self):
        try:
            self._adc = ADC(4)  # RP2040 internal temperature sensor
        except Exception:
            self._adc = None
        self._conversion = 3.3 / 65535

    def available(self):
        return self._adc is not None

    def read_celsius(self):
        if self._adc is None:
            return None
        reading = self._adc.read_u16() * self._conversion
        return 27 - (reading - 0.706) / 0.001721

    def deinit(self):
        self._adc = None
