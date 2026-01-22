import machine
from machine import Timer
import micropython
import time

class FanManager:
    def __init__(self, update_ms=3000):
        self._update_ms = update_ms
        self._timer = Timer(-1)
        self._instances = []
        self._last_update_ms = time.ticks_ms()
        self._update_pending = False
        self._timer.init(period=update_ms, mode=Timer.PERIODIC, callback=self._update_cb)

    def register(self, fan):
        self._instances.append(fan)

    def unregister(self, fan):
        try:
            self._instances.remove(fan)
        except ValueError:
            pass

    def _update_cb(self, _timer):
        if self._update_pending:
            return
        self._update_pending = True
        micropython.schedule(self._run_update, 0)

    def _run_update(self, _arg):
        now = time.ticks_ms()
        dt_ms = time.ticks_diff(now, self._last_update_ms)
        if dt_ms > 0:
            for fan in self._instances:
                fan._control_update(dt_ms)
            self._last_update_ms = now
        state = machine.disable_irq()
        self._update_pending = False
        machine.enable_irq(state)

    def deinit(self):
        self._timer.deinit()
