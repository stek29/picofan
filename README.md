# Picofan

Minimal MicroPython project to drive 4‑pin PWM fans with tachometer RPM feedback.

Can be driven via a simple interactive REPL or can emulate a Corsair Commander Pro HID for native mainline kernel support.

## Why
I've built an HDD bay from with fans I needed to drive from Linux based on HDD temperatures, and I wanted something which would be in upstream kernel hwmon.

## Wiring
_PSA: I'm not really an electrical engineer and I'm not sure on this part_

| FAN (4-pin)   | Shifter/Buffer | RP2040    |
|---------------|----------------|-----------|
| Pin 1 — GND   | GND            | GND       |
| Pin 2 — +12V  |                |           |
| Pin 3 — TACH  | IN0            |           |
|               | OUT0           | GPIO_TACH |
| Pin 4 — PWM   | OUT1           |           |
|               | IN1            | GPIO_PWM  |
|               | VCC            | 3V3       |

`GPIO_TACH` can be pulled up with a 4.7k..10k resistor to 3V3,
or set `tach.pull_up:true` in config to use RP2040's internal pull up.
TACH should go through the buffer; some fans read cleanly without it, others output garbage unless level-shifted.

### PWM drive
- Fan PWM pin should be driven via an open-drain / open-collector sink

Logic Shifter/Buffer options:
- 74LVC07A / 74HC07 / 74HCT07 (open-drain, non-inverting)
- 74LVC05A / 74HC05 (open-drain, inverting) -- set `pwm.invert:true` in config
- BSS138-based bidirectional logic level shifter should also work as an open-drain-ish buffer if powered on both sides (so wire pico's 5v to HV/5V side of the shifter)

## What it does
- Sets PWM duty cycle for a 4‑pin fan.
- Measures RPM using the tachometer pin.
- Provides temperature readouts (only the built-in RP2040 sensor is supported for now)
- REPL interface over serial
- Corsair Commander Pro HID mode for native Linux host integration

## Installation
1. Flash MicroPython onto the RP2040 board.
2. Create `config.json` from the example and edit it for your board.
3. Copy the project to the board like any normal MicroPython project, for example:
```sh
mpremote fs cp -r . :
```
4. Install dependencies:
```sh
mpremote mip install usb-device-hid
mpremote mip install github:phoreglad/pico-MP-modules/PWMCounter/PWMCounter.py
```
5. Reset the board. `main.py` will load `config.json` and start the REPL or Corsair HID mode.

## Configuration
`main.py` reads `config.json` (ujson) and validates types/keys strictly. If the config
is invalid or missing, it logs the error and waits forever, repeating the message
every 10 seconds.

see `config.example.json` for example.

## Editing config.json on a running board
You can edit the file in-place over USB using `mpremote` (add `connect <port>` if needed):
```sh
mpremote edit config.json
```

After saving, reset the board to reload the config:
```sh
mpremote reset
```

To verify what is on-device:
```sh
mpremote fs cat config.json
```

## REPL commands (summary)
- `help` / `?` show commands
- `fans` list all fans with duty/RPM
- `fan <index>` show duty/RPM for one fan
- `duty <index> <0-100>` set PWM duty percent for a fan
- `target <index> <rpm>` set target RPM for a fan (enables control mode)
- `temps` list all temperature sensors
- `temp <index>` read one temperature sensor
- `stream [ms]` stream RPM + duty for all fans as well as temps for all sensors
- `quit` / `q` leave the REPL

## Notes
- Set `mode` in `config.json` to `"corsair_hid"` to expose the Corsair HID interface.
- Tacho pulse count assumes 2 pulses per revolution by default; adjust in `config.json` under `tach.pulses_per_rev`.
- `tach.type` may be `"irq"` (default) or `"pwm_counter"` to use the hardware PWM counter (odd-numbered GPIOs only, there might be dragons, uses raw mem32 access and might overwrite some stuff, see [PWMCounter](https://github.com/phoreglad/pico-MP-modules/tree/main/PWMCounter))
- For `"pwm_counter"`, configure `tach.counter_mode` (`edge_rising`, `edge_falling`, `level_high`).

## TODO
- Extend `temp_sensor.py` with external sensors by subclassing `TemperatureSensor`.
- Fork and fix PWMCounter so it doesn't affect other ports.

## Project layout
- `main.py` bootstraps the system and launches the REPL.
- `config.json` defines pins, timing, mode, and sensors (create from the example).
- `config.example.json` example config to copy and customize.
- `pwm_driver.py` PWM output abstraction (ready for multiple fans).
- `tachometer.py` RPM measurement logic.
- `fan.py` combines PWM + tach into a single fan object.
- `controlled_fan.py` optional target-RPM control wrapper for a fan.
- `fan_manager.py` periodic control-loop scheduler for target-RPM fans.
- `temp_sensor.py` temperature sensor base class + built‑in implementation.
- `ui_repl.py` simple interactive console UI.
- `corsair_hid.py` Corsair Commander Pro HID emulation.
- `config.py` JSON config loader and validator.

## License
BSD 0-Clause License (0BSD)

## Development
Install external dependencies into `./lib` folder for code completion and go to definition support.

install with [`mpremote mip download` (not in upstream yet)](https://github.com/micropython/micropython/pull/18712):
```sh
mpremote mip download usb-device-hid
mpremote mip download github:phoreglad/pico-MP-modules/PWMCounter/PWMCounter.py
```

## LLM Disclaimer
This project's code is almost entirely "vibe-coded".
Most of the code was reviewed and fixed up semi-manually (except `controlled_fan.py`).
