import time

HELP_TEXT = """Commands:
  help                      Show this help.
  fans                      List available fans.
  fan <index>               Show duty and RPM for a fan.
  duty <index> <0-100>      Set PWM duty percent for a fan.
  target <index> <rpm>      Set target RPM for a fan (enables control mode).
  temp <index>              Read a temperature sensor once (if available).
  temps                     List available temperature sensors.
  stream [ms]               Stream RPM + duty + temps for all fans; Ctrl-C to stop (default 500 ms).
  quit                      Exit the REPL.
  q                         Alias for quit.
"""

def _get_fan(fans, index):
    if index < 0 or index >= len(fans):
        return None
    return fans[index]

def _format_temps(temp_sensors):
    if not temp_sensors:
        return []
    parts = []
    for i in range(len(temp_sensors)):
        sensor = temp_sensors[i]
        if sensor and sensor.available():
            temp_c = sensor.read_celsius()
            if temp_c is not None:
                parts.append("temp%d=%.1fC" % (i, temp_c))
    return parts

def _fan_mode(fan):
    if hasattr(fan, "mode"):
        return fan.mode()
    return "manual"

def _fan_target_rpm(fan):
    if hasattr(fan, "target_rpm"):
        return fan.target_rpm()
    return None

def _read_temp_c(temp_sensors, index):
    if not temp_sensors or index < 0 or index >= len(temp_sensors):
        return None
    sensor = temp_sensors[index]
    if not sensor or not sensor.available():
        return None
    return sensor.read_celsius()

def _stream_all(fans, temp_sensors, interval_ms):
    print("Streaming RPM + duty + temps... (Ctrl-C to stop)")
    try:
        while True:
            temp_parts = _format_temps(temp_sensors)
            parts = []
            for i in range(len(fans)):
                fan = fans[i]
                if _fan_mode(fan) == "target_rpm":
                    parts.append("fan%d_rpm=%d fan%d_duty=%.1f%% fan%d_target=%d" % (i, int(fan.rpm()), i, fan.duty_percent(), i, int(_fan_target_rpm(fan))))
                else:
                    parts.append("fan%d_rpm=%d fan%d_duty=%.1f%%" % (i, int(fan.rpm()), i, fan.duty_percent()))
            line_parts = parts + temp_parts
            print(" ".join(line_parts))
            time.sleep_ms(interval_ms)
    except KeyboardInterrupt:
        print("Stopped.")

def run_repl(fans, temp_sensors=None):
    if not fans:
        print("No fans configured.")
        return

    print("Fan REPL ready. Type 'help' for commands.")

    while True:
        try:
            line = input("picofan> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("Exiting.")
            return

        if not line:
            continue

        parts = line.split()
        cmd = parts[0].lower()

        if cmd in ("help", "?"):
            print(HELP_TEXT)
            continue

        if cmd in ("quit", "q"):
            print("Exiting.")
            return

        if cmd == "fans":
            for i in range(len(fans)):
                fan = fans[i]
                if _fan_mode(fan) == "target_rpm":
                    print("fan%d_duty=%.1f%% fan%d_rpm=%d target=%d" % (i, fan.duty_percent(), i, int(fan.rpm()), int(_fan_target_rpm(fan))))
                else:
                    print("fan%d_duty=%.1f%% fan%d_rpm=%d" % (i, fan.duty_percent(), i, int(fan.rpm())))
            continue

        if cmd == "temps":
            if not temp_sensors:
                print("Temperature sensor not available.")
                continue
            for i in range(len(temp_sensors)):
                temp_c = _read_temp_c(temp_sensors, i)
                if temp_c is None:
                    print("temp%d=unavailable" % i)
                else:
                    print("temp%d=%.1fC" % (i, temp_c))
            continue

        if cmd == "fan":
            if len(parts) != 2:
                print("Usage: fan <index>")
                continue
            try:
                idx = int(parts[1])
            except ValueError:
                print("Invalid index.")
                continue
            if _get_fan(fans, idx) is None:
                print("No fan at index %d." % idx)
                continue
            fan = fans[idx]
            if _fan_mode(fan) == "target_rpm":
                print("fan%d_duty=%.1f%% fan%d_rpm=%d target=%d" % (idx, fan.duty_percent(), idx, int(fan.rpm()), int(_fan_target_rpm(fan))))
            else:
                print("fan%d_duty=%.1f%% fan%d_rpm=%d" % (idx, fan.duty_percent(), idx, int(fan.rpm())))
            continue

        if cmd == "stream":
            interval_ms = 500
            if len(parts) == 2:
                try:
                    interval_ms = int(parts[1])
                except ValueError:
                    print("Invalid interval.")
                    continue
            if interval_ms <= 0:
                print("Interval must be > 0 ms.")
                continue
            _stream_all(fans, temp_sensors, interval_ms)
            continue

        if cmd == "duty":
            if len(parts) != 3:
                print("Usage: duty <index> <0-100>")
                continue
            try:
                idx = int(parts[1])
                percent = float(parts[2])
            except ValueError:
                print("Invalid index or duty percent.")
                continue
            fan = _get_fan(fans, idx)
            if fan is None:
                print("No fan at index %d." % idx)
                continue
            fan.set_duty_percent(percent)
            print("fan%d_duty=%.1f%%" % (idx, fan.duty_percent()))
            continue

        if cmd == "target":
            if len(parts) != 3:
                print("Usage: target <index> <rpm>")
                continue
            try:
                idx = int(parts[1])
                rpm = float(parts[2])
            except ValueError:
                print("Invalid index or RPM.")
                continue
            fan = _get_fan(fans, idx)
            if fan is None:
                print("No fan at index %d." % idx)
                continue
            if not hasattr(fan, "set_target_rpm"):
                print("Fan %d does not support target RPM." % idx)
                continue
            fan.set_target_rpm(rpm)
            print("fan%d_target=%d" % (idx, int(_fan_target_rpm(fan))))
            continue

        if cmd == "temp":
            if len(parts) != 2:
                print("Usage: temp <index>")
                continue
            try:
                idx = int(parts[1])
            except ValueError:
                print("Invalid index.")
                continue
            temp_c = _read_temp_c(temp_sensors, idx)
            if temp_c is None:
                print("Temperature sensor not available.")
                continue
            print("temp%d=%.1fC" % (idx, temp_c))
            continue

        print("Unknown command. Type 'help'.")
