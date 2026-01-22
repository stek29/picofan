"""
This is completely untested and unverified, please don't use it,
just some hallucinated stuff, I was too lazy to do this properly
"""

class ControlledFan:
    MODE_MANUAL = "manual"
    MODE_TARGET = "target_rpm"

    STATE_RUN = "run"
    STATE_SPINUP = "spinup"
    STATE_SETTLE = "settle"

    def __init__(
        self,
        fan,
        kp=15.0,
        ki=2.0,
        deadband_rpm=50.0,
        stop_thresh_rpm=200.0,
        stable_band_rpm=150.0,
        stall_ticks=2,
        stable_ticks=3,
        duty_eps_u16=200,
        spinup_duty_u16=50000,
        spinup_ms=500,
        settle_ticks=2,
        min_duty_u16=0,
        max_duty_u16=65535,
        rpm_filter_alpha=0.5,
    ):
        self._fan = fan

        self._kp = kp
        self._ki = ki
        self._deadband_rpm = deadband_rpm
        self._stop_thresh_rpm = stop_thresh_rpm
        self._stable_band_rpm = stable_band_rpm
        self._stall_ticks = stall_ticks
        self._stable_ticks = stable_ticks
        self._duty_eps_u16 = duty_eps_u16
        self._spinup_duty_u16 = spinup_duty_u16
        self._spinup_ms = spinup_ms
        self._settle_ticks = settle_ticks
        self._min_duty_u16 = min_duty_u16
        self._max_duty_u16 = max_duty_u16
        self._rpm_filter_alpha = rpm_filter_alpha

        self._mode = ControlledFan.MODE_MANUAL
        self._target_rpm = 0.0
        self._integral = 0.0
        self._rpm_f = 0.0
        self._rpm_f_valid = False
        self._zero_rpm_ticks = 0
        self._spinning_ticks = 0
        self._min_spin_duty_u16 = 0
        self._last_duty_u16 = self._fan.duty_u16()
        self._state = ControlledFan.STATE_RUN
        self._spinup_remaining_ms = 0
        self._settle_ticks_remaining = 0
        self._last_duty_for_learning = self._last_duty_u16
        self._low_duty_ticks = 0

    def set_duty_percent(self, percent):
        self._mode = ControlledFan.MODE_MANUAL
        self._fan.set_duty_percent(percent)
        self._last_duty_u16 = self._fan.duty_u16()

    def set_duty_u16(self, duty_u16):
        self._mode = ControlledFan.MODE_MANUAL
        self._fan.set_duty_u16(duty_u16)
        self._last_duty_u16 = self._fan.duty_u16()

    def set_target_rpm(self, rpm):
        self._mode = ControlledFan.MODE_TARGET
        self._target_rpm = float(rpm)
        self._integral = 0.0
        self._zero_rpm_ticks = 0
        self._spinning_ticks = 0
        self._state = ControlledFan.STATE_RUN
        self._spinup_remaining_ms = 0
        self._settle_ticks_remaining = 0
        self._low_duty_ticks = 0
        self._last_duty_for_learning = self._last_duty_u16

    def mode(self):
        return self._mode

    def target_rpm(self):
        return self._target_rpm

    def min_spin_duty_u16(self):
        return self._min_spin_duty_u16

    def duty_percent(self):
        return self._fan.duty_percent()

    def duty_u16(self):
        return self._fan.duty_u16()

    def rpm(self):
        if self._rpm_f_valid:
            return self._rpm_f
        return self._fan.rpm()

    def deinit(self):
        try:
            self._fan.deinit()
        except Exception:
            pass

    def _update_rpm_filter(self, rpm_raw):
        if not self._rpm_f_valid:
            self._rpm_f = rpm_raw
            self._rpm_f_valid = True
        else:
            a = self._rpm_filter_alpha
            self._rpm_f = self._rpm_f + a * (rpm_raw - self._rpm_f)

    def _enter_spinup(self):
        self._state = ControlledFan.STATE_SPINUP
        self._spinup_remaining_ms = self._spinup_ms
        self._integral *= 0.5
        self._fan.set_duty_u16(self._spinup_duty_u16)
        self._last_duty_u16 = self._fan.duty_u16()

    def _start_settle(self):
        self._state = ControlledFan.STATE_SETTLE
        self._settle_ticks_remaining = self._settle_ticks

    def _control_update(self, dt_ms):
        if self._mode != ControlledFan.MODE_TARGET:
            return

        rpm_raw = self._fan.rpm()
        self._update_rpm_filter(rpm_raw)
        rpm_f = self._rpm_f

        if self._target_rpm == 0:
            self._fan.set_duty_u16(0)
            self._last_duty_u16 = self._fan.duty_u16()
            self._integral = 0.0
            self._zero_rpm_ticks = 0
            self._spinning_ticks = 0
            self._state = ControlledFan.STATE_RUN
            self._spinup_remaining_ms = 0
            self._settle_ticks_remaining = 0
            self._low_duty_ticks = 0
            return

        if rpm_f < self._stop_thresh_rpm:
            self._zero_rpm_ticks += 1
            self._spinning_ticks = 0
        else:
            self._zero_rpm_ticks = 0
            self._spinning_ticks += 1

        if self._state == ControlledFan.STATE_SPINUP:
            self._spinup_remaining_ms -= dt_ms
            if self._spinup_remaining_ms <= 0:
                self._spinup_remaining_ms = 0
                self._start_settle()
            return

        if self._zero_rpm_ticks >= self._stall_ticks:
            if self._min_spin_duty_u16 > 0 and self._last_duty_u16 >= self._min_spin_duty_u16:
                bump = int(0.02 * 65535)
                self._min_spin_duty_u16 = min(self._min_spin_duty_u16 + bump, self._max_duty_u16)
            self._enter_spinup()
            self._zero_rpm_ticks = 0
            return

        error = self._target_rpm - rpm_f
        if abs(error) < self._deadband_rpm:
            error = 0.0

        dt_s = dt_ms / 1000.0
        p_term = self._kp * error
        i_candidate = self._integral
        if self._state != ControlledFan.STATE_SETTLE:
            i_candidate = self._integral + (self._ki * error * dt_s)
        u = p_term + i_candidate

        min_limit = self._min_duty_u16
        if self._target_rpm > 0 and self._min_spin_duty_u16 > 0:
            min_limit = max(min_limit, self._min_spin_duty_u16)
        u_sat = u
        if u_sat < min_limit:
            u_sat = min_limit
        if u_sat > self._max_duty_u16:
            u_sat = self._max_duty_u16

        if u == u_sat:
            self._integral = i_candidate
        else:
            if not ((error > 0 and u > u_sat) or (error < 0 and u < u_sat)):
                self._integral = i_candidate

        if self._state == ControlledFan.STATE_SETTLE and self._settle_ticks_remaining > 0:
            step = int((self._spinup_duty_u16 - min_limit) / max(self._settle_ticks, 1))
            if step < 0:
                step = 0
            duty_cmd = max(min_limit, self._last_duty_u16 - step)
            self._settle_ticks_remaining -= 1
            if self._settle_ticks_remaining <= 0:
                self._state = ControlledFan.STATE_RUN
        else:
            duty_cmd = u_sat

        duty_cmd = int(duty_cmd)
        if duty_cmd < self._min_duty_u16:
            duty_cmd = self._min_duty_u16
        if duty_cmd > self._max_duty_u16:
            duty_cmd = self._max_duty_u16

        self._fan.set_duty_u16(duty_cmd)
        self._last_duty_u16 = self._fan.duty_u16()

        if abs(self._last_duty_u16 - self._last_duty_for_learning) <= self._duty_eps_u16:
            self._low_duty_ticks += 1
        else:
            self._low_duty_ticks = 0
            self._last_duty_for_learning = self._last_duty_u16

        if (
            self._spinning_ticks >= self._stable_ticks
            and rpm_f > self._stop_thresh_rpm
            and abs(error) < self._stable_band_rpm
            and self._low_duty_ticks >= self._stable_ticks
        ):
            if (
                self._min_spin_duty_u16 == 0
                or self._last_duty_u16 < (self._min_spin_duty_u16 - self._duty_eps_u16)
            ):
                self._min_spin_duty_u16 = self._last_duty_u16
