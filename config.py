try:
    import ujson as json
except ImportError:
    import json


class ConfigError(Exception):
    pass


_ALLOWED_MODES = ("repl", "corsair_hid")
_ALLOWED_TACH_TYPES = ("irq", "pwm_counter")
_ALLOWED_TACH_COUNTER_MODES = ("edge_rising", "edge_falling", "level_high")


def _type_name(value):
    if value is None:
        return "null"
    return type(value).__name__


def _is_bool(value):
    return type(value) is bool


def _is_int(value):
    return isinstance(value, int) and not _is_bool(value)


def _expect_dict(value, path):
    if not isinstance(value, dict):
        raise ConfigError("%s must be an object, got %s" % (path, _type_name(value)))
    return value


def _expect_list(value, path):
    if not isinstance(value, list):
        raise ConfigError("%s must be an array, got %s" % (path, _type_name(value)))
    return value


def _expect_str(value, path, allowed=None):
    if not isinstance(value, str):
        raise ConfigError("%s must be a string, got %s" % (path, _type_name(value)))
    if allowed and value not in allowed:
        raise ConfigError("%s must be one of %s" % (path, allowed))
    return value


def _expect_bool(value, path):
    if not _is_bool(value):
        raise ConfigError("%s must be a bool, got %s" % (path, _type_name(value)))
    return value


def _expect_int(value, path, min_value=None, max_value=None):
    if not _is_int(value):
        raise ConfigError("%s must be an int, got %s" % (path, _type_name(value)))
    if min_value is not None and value < min_value:
        raise ConfigError("%s must be >= %d" % (path, min_value))
    if max_value is not None and value > max_value:
        raise ConfigError("%s must be <= %d" % (path, max_value))
    return value


def _check_keys(obj, required, optional, path):
    for key in required:
        if key not in obj:
            raise ConfigError("%s missing required key '%s'" % (path, key))
    allowed = set(required) | set(optional)
    for key in obj:
        if key not in allowed:
            raise ConfigError("%s has unknown key '%s'" % (path, key))


def _validate_fan_entry(entry, path):
    entry = _expect_dict(entry, path)
    _check_keys(entry, ("pwm", "tach"), ("defaults",), path)

    pwm = _expect_dict(entry["pwm"], path + ".pwm")
    _check_keys(pwm, ("pin", "freq", "invert"), (), path + ".pwm")
    _expect_int(pwm["pin"], path + ".pwm.pin", min_value=0)
    _expect_int(pwm["freq"], path + ".pwm.freq", min_value=1)
    _expect_bool(pwm["invert"], path + ".pwm.invert")

    tach = _expect_dict(entry["tach"], path + ".tach")
    _check_keys(
        tach,
        ("pin", "pulses_per_rev", "pull_up"),
        ("type", "counter_mode"),
        path + ".tach",
    )
    tach_type = tach.get("type", "irq")
    _expect_str(tach_type, path + ".tach.type", allowed=_ALLOWED_TACH_TYPES)
    _expect_int(tach["pin"], path + ".tach.pin", min_value=0)
    _expect_int(tach["pulses_per_rev"], path + ".tach.pulses_per_rev", min_value=1)
    _expect_bool(tach["pull_up"], path + ".tach.pull_up")
    if tach_type == "pwm_counter":
        if tach["pin"] % 2 == 0:
            raise ConfigError("%s.tach.pin must be odd for pwm_counter" % path)
        if "counter_mode" in tach:
            _expect_str(
                tach["counter_mode"],
                path + ".tach.counter_mode",
                allowed=_ALLOWED_TACH_COUNTER_MODES,
            )
    else:
        if "counter_mode" in tach:
            _expect_str(
                tach["counter_mode"],
                path + ".tach.counter_mode",
                allowed=("edge_rising", "edge_falling"),
            )

    defaults = entry.get("defaults", None)
    default_duty = 0
    default_target = 0
    if defaults is not None:
        defaults = _expect_dict(defaults, path + ".defaults")
        _check_keys(defaults, (), ("duty_percent", "target_rpm"), path + ".defaults")
        default_duty = defaults.get("duty_percent", 0)
        default_target = defaults.get("target_rpm", 0)
    if default_duty != 0:
        _expect_int(
            default_duty,
            path + ".defaults.duty_percent",
            min_value=1,
            max_value=100,
        )
    if default_target != 0:
        _expect_int(default_target, path + ".defaults.target_rpm", min_value=1)
    if default_duty != 0 and default_target != 0:
        raise ConfigError("%s.defaults are mutually exclusive" % path)

    return entry


def _validate_temp_entry(entry, path):
    entry = _expect_dict(entry, path)
    _check_keys(entry, ("type",), (), path)
    _expect_str(entry["type"], path + ".type", allowed=("builtin",))
    return entry


def _validate_config(data):
    data = _expect_dict(data, "config")
    _check_keys(data, ("mode", "timing", "fans", "temps", "corsair_hid"), (), "config")

    _expect_str(data["mode"], "config.mode", allowed=_ALLOWED_MODES)

    timing = _expect_dict(data["timing"], "config.timing")
    _check_keys(timing, ("update_ms",), (), "config.timing")
    _expect_int(timing["update_ms"], "config.timing.update_ms", min_value=1)

    fans = _expect_list(data["fans"], "config.fans")
    for i in range(len(fans)):
        _validate_fan_entry(fans[i], "config.fans[%d]" % i)

    temps = _expect_list(data["temps"], "config.temps")
    for i in range(len(temps)):
        _validate_temp_entry(temps[i], "config.temps[%d]" % i)

    corsair = _expect_dict(data["corsair_hid"], "config.corsair_hid")
    _check_keys(corsair, ("builtin_driver",), (), "config.corsair_hid")
    _expect_bool(corsair["builtin_driver"], "config.corsair_hid.builtin_driver")

    return data


def load_config(path="config.json"):
    try:
        with open(path, "r") as handle:
            raw = handle.read()
    except OSError:
        raise ConfigError("unable to read %s" % path)

    try:
        data = json.loads(raw)
    except Exception as exc:
        raise ConfigError("invalid JSON in %s: %s" % (path, exc))

    return _validate_config(data)
