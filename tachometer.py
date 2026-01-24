import machine
from machine import Pin, Timer
import micropython
import time
from PWMCounter import PWMCounter

class TachometerManager:
    def __init__(self, update_ms=1000):
        self._update_ms = update_ms
        self._timer = Timer(-1)
        self._instances = []
        self._last_update_ms = time.ticks_ms()
        self._update_pending = False
        self._timer.init(period=update_ms, mode=Timer.PERIODIC, callback=self._update_cb)

    def register(self, tach):
        self._instances.append(tach)

    def unregister(self, tach):
        try:
            self._instances.remove(tach)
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
            for tach in self._instances:
                tach._update_from_manager(now, dt_ms)
            self._last_update_ms = now
        state = machine.disable_irq()
        self._update_pending = False
        machine.enable_irq(state)

    def deinit(self):
        self._timer.deinit()

class Tachometer:
    MODE_EDGE_RISING = "edge_rising"
    MODE_EDGE_FALLING = "edge_falling"

    _IRQ_TRIGGER = {
        MODE_EDGE_RISING: Pin.IRQ_RISING,
        MODE_EDGE_FALLING: Pin.IRQ_FALLING,
    }

    def __init__(
        self,
        pin,
        manager,
        pulses_per_rev=2,
        pull_up=False,
        counter_mode=MODE_EDGE_RISING,
    ):
        if pull_up:
            self._pin = Pin(pin, Pin.IN, pull=Pin.PULL_UP)
        else:
            self._pin = Pin(pin, Pin.IN)
        self._pulses_per_rev = pulses_per_rev
        self._pulse_count = 0
        self._last_pulse_count = 0
        self._rpm = 0.0
        trigger = self._IRQ_TRIGGER.get(counter_mode)
        if trigger is None:
            raise ValueError("unsupported counter_mode for irq tachometer")
        self._pin.irq(trigger=trigger, handler=self._tach_irq)
        self._manager = manager
        self._manager.register(self)

    def _tach_irq(self, _pin):
        self._pulse_count += 1

    def _update_from_manager(self, _now, dt_ms):
        state = machine.disable_irq()
        pulses = self._pulse_count
        machine.enable_irq(state)
        dp = pulses - self._last_pulse_count
        self._last_pulse_count = pulses

        self._rpm = (dp * 1000.0 * 60.0) / (dt_ms * self._pulses_per_rev)

    def rpm(self):
        return self._rpm

    def deinit(self):
        if self._manager:
            self._manager.unregister(self)
            self._manager = None
        self._pin.irq(handler=None)

class PWMCounterTachometer:
    MODE_EDGE_RISING = "edge_rising"
    MODE_EDGE_FALLING = "edge_falling"
    MODE_LEVEL_HIGH = "level_high"

    _MODE_MAP = {
        MODE_EDGE_RISING: PWMCounter.EDGE_RISING,
        MODE_EDGE_FALLING: PWMCounter.EDGE_FALLING,
        MODE_LEVEL_HIGH: PWMCounter.LEVEL_HIGH,
    }

    def __init__(
        self,
        pin,
        manager,
        pulses_per_rev=2,
        pull_up=False,
        counter_mode=MODE_EDGE_RISING,
        div_int=1,
        div_frac=0,
    ):
        if pull_up:
            self._pin_cfg = Pin(pin, Pin.IN, pull=Pin.PULL_UP)
        else:
            self._pin_cfg = Pin(pin, Pin.IN)
        self._pulses_per_rev = pulses_per_rev
        self._rpm = 0.0
        self._manager = manager
        self._manager.register(self)
        mode = self._MODE_MAP.get(counter_mode, PWMCounter.EDGE_RISING)
        self._counter = PWMCounter(pin, mode)
        self._counter.set_div(div_int, div_frac)
        self._counter.reset()
        self._counter.start()

    def _update_from_manager(self, _now, dt_ms):
        if dt_ms <= 0:
            return
        pulses = self._counter.read_and_reset()
        self._rpm = (pulses * 1000.0 * 60.0) / (dt_ms * self._pulses_per_rev)

    def rpm(self):
        return self._rpm

    def deinit(self):
        if self._manager:
            self._manager.unregister(self)
            self._manager = None
        try:
            self._counter.stop()
        except Exception:
            pass
