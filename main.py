import time
from fan import Fan
from controlled_fan import ControlledFan
from fan_manager import FanManager
from pwm_driver import PwmOutput
from tachometer import Tachometer, TachometerManager, PWMCounterTachometer
from temp_sensor import BuiltInTemperatureSensor
from ui_repl import run_repl
from corsair_hid import run_corsair_hid
from config import load_config, ConfigError

def _build_fans(fan_cfgs, update_ms, control_ms):
    tach_manager = TachometerManager(update_ms=update_ms)
    fan_manager = FanManager(update_ms=control_ms)
    fans = []
    for cfg in fan_cfgs:
        pwm_cfg = cfg["pwm"]
        tach_cfg = cfg["tach"]
        pwm = PwmOutput(pwm_cfg["pin"], freq=pwm_cfg["freq"], invert=pwm_cfg["invert"])
        tach_type = tach_cfg.get("type", "irq")
        if tach_type == "pwm_counter":
            tach = PWMCounterTachometer(
                tach_cfg["pin"],
                tach_manager,
                pulses_per_rev=tach_cfg["pulses_per_rev"],
                pull_up=tach_cfg["pull_up"],
                counter_mode=tach_cfg.get("counter_mode", PWMCounterTachometer.MODE_EDGE_RISING),
            )
        else:
            tach = Tachometer(
                tach_cfg["pin"],
                tach_manager,
                pulses_per_rev=tach_cfg["pulses_per_rev"],
                pull_up=tach_cfg["pull_up"],
                counter_mode=tach_cfg.get("counter_mode", Tachometer.MODE_EDGE_RISING),
            )
        base_fan = Fan(pwm=pwm, tach=tach)
        fan = ControlledFan(fan=base_fan)
        defaults = cfg.get("defaults", {})
        default_target = defaults.get("target_rpm", 0)
        default_duty = defaults.get("duty_percent", 0)
        if default_target:
            fan.set_target_rpm(default_target)
        elif default_duty:
            fan.set_duty_percent(default_duty)
        fan_manager.register(fan)
        fans.append(fan)
    return fans, fan_manager, tach_manager


def _build_temps(temp_cfgs):
    sensors = []
    for cfg in temp_cfgs:
        if cfg["type"] == "builtin":
            sensors.append(BuiltInTemperatureSensor())
    return sensors

def _safe_deinit(items):
    for item in items:
        if item is None:
            continue
        try:
            item.deinit()
        except Exception:
            pass

def _shutdown(fans, temps, fan_manager, tach_manager):
    _safe_deinit(fans)
    _safe_deinit(temps)
    _safe_deinit([fan_manager, tach_manager])

def main():
    try:
        config = load_config()
    except ConfigError as exc:
        msg = "config error: %s" % exc
        print(msg)
        while True:
            print(msg)
            time.sleep_ms(10000)

    fans = None
    temps = None
    _fan_manager = None
    _tach_manager = None
    try:
        update_ms = config["timing"]["update_ms"]
        control_ms = update_ms * 3
        fans, _fan_manager, _tach_manager = _build_fans(config["fans"], update_ms, control_ms)
        temps = _build_temps(config["temps"])
        if config["mode"] == "corsair_hid":
            run_corsair_hid(
                fans,
                temps,
                builtin_driver=config["corsair_hid"]["builtin_driver"],
            )
        else:
            run_repl(fans, temps)
    finally:
        _shutdown(fans, temps, _fan_manager, _tach_manager)

if __name__ == "__main__":
    main()
