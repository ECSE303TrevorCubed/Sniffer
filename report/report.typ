#show link: set text(fill: blue)
#show title: set text(size: 17pt)
#show title: set align(center)
#show raw.where(block: true): block.with(
  fill: luma(240),
  inset: 10pt,
  radius: 4pt,
  width: 100%,
)

#title[
  ECSE303 Lab Assignment 7 \
  BME 688 Sniffer
]
#align(center)[Trevor Swan, Justin Fossum, Trevor Nichols]

#set heading(numbering: "1.")

= Narrative

For this assignment, we took a somewhat unconventional route as we were not impressed by the Bosch BME688 library that would crash on malformed sensor reads. As a result, we wrote our own Python bindings to complete this assignment and save the three of us a major headache.

== Experience with the Assignment

Our experience was initially very negative with the assignment, particularly because of Bosch's poor C software that was originally recommended to be used with the Python code. In short, the provided Bosch C code *does not* handle failed reads from the sensor gracefully.

This fact can be confirmed by observing some of our expert `printf` debugging in our initial attempts at completing this lab:

```txt
[47.75627517700195, 3400.7587890625, 2965.8212890625, 2584.0537109375, 222.6759033203125, 205.89425659179688, 190.5817413330078, 37.49850845336914, 41.98934555053711, 44.56919479370117] EnvReading(temp=0.0, humidity=0.0, pressure=0.0)
Sweep #11/20 [air] | Step0(320C): 47.76k -> Step1(100C): 3400.76k -> Step9(320C): 44.57k
getting data
[{'sample_nr': 0, 'timestamp': 689353, 'temperature': 29.913898468017578, 'pressure': 997.1907958984375, 'humidity': 16.547761917114258, 'gas_resistance': 45.88148498535156, 'gas_index': 0, 'status': 176}, {'sample_nr': 0, 'timestamp': 678926, 'temperature': 29.422225952148438, 'pressure': 997.2700805664062, 'humidity': 16.446273803710938, 'gas_resistance': 3407.2197265625, 'gas_index': 1, 'status': 176}, {'sample_nr': 0, 'timestamp': 680415, 'temperature': 28.51705551147461, 'pressure': 997.1804809570312, 'humidity': 16.339059829711914, 'gas_resistance': 2972.375732421875, 'gas_index': 2, 'status': 176}, <NULL>, {'sample_nr': 0, 'timestamp': 685182, 'temperature': 28.89021873474121, 'pressure': 997.171875, 'humidity': 16.61061668395996, 'gas_resistance': 223.4284210205078, 'gas_index': 4, 'status': 176}, {'sample_nr': 0, 'timestamp': 685926, 'temperature': 29.076801300048828, 'pressure': 997.1814575195312, 'humidity': 16.64058494567871, 'gas_resistance': 205.00047302246094, 'gas_index': 5, 'status': 176}, {'sample_nr': 0, 'timestamp': 686671, 'temperature': 29.15496253967285, 'pressure': 997.21923828125, 'humidity': 16.63961410522461, 'gas_resistance': 191.3539581298828, 'gas_index': 6, 'status': 176}, {'sample_nr': 0, 'timestamp': 687267, 'temperature': 29.59115982055664, 'pressure': 997.280029296875, 'humidity': 16.66248893737793, 'gas_resistance': 37.39850997924805, 'gas_index': 7, 'status': 176}, {'sample_nr': 0, 'timestamp': 688012, 'temperature': 29.770177841186523, 'pressure': 997.220703125, 'humidity': 16.636442184448242, 'gas_resistance': 41.947479248046875, 'gas_index': 8, 'status': 176}, {'sample_nr': 0, 'timestamp': 688757, 'temperature': 29.85842514038086, 'pressure': 997.21728515625, 'humidity': 16.600555419921875, 'gas_resistance': 44.33437728881836, 'gas_index': 9, 'status': 176}]
here7
here8
45.88148498535156 0
here9
here10
here11
here12
here7
here8
3407.2197265625 1
here9
here10
here11
here12
here7
here8
2972.375732421875 2
here9
here10
here11
here12
zsh: segmentation fault  PYTHONUNBUFFERED=1 python -m sniffer collect air
```

_Note: the underlying C code could also be inspected to find the root cause at the source code level, but this part of the investigation would not end up being helpful to complete this assignment_

The puzzling thing about our crashes was that they would never occur at typical program points, suggesting that there was a thread running in the C process that was collecting data. Upon further inspection, we noticed a sneaky `<NULL>` that sits in the printed data, which we found out is actually well-defined behavior as Python's `print` function is null safe! Whenever this data is inevitably accessed, however, the program attempts to dereference a null pointer, leading to a segmentation fault. This was _not_ our Python code's fault, and it was _not_ the fault of the hardware. While the hardware is certainly cheap and our wired connection to the Pi was less than ideal, the underlying software _should_ be able to handle the edge case of a malformed read.

There are ultimately two reasonable solutions to this problem, with one requiring less effort and the other actually addressing the root cause:
1. Write a bash script, like the one provided, that is resilient to crashes as the child processes that cause the segfault are just reaped by the parent process and another one spawns in its wake.
2. Rewrite the library in a memory safe manner (or language) such that this class of bugs is fundamentally impossible.

We opted to go for option 2: writing Python bindings for a Rust implementation of the library. We found an #link("https://github.com/carlosgj94/bosch-bme68x-rust")[existing Rust-based bme688 data collection library on github], and all that was needed to do from there was to create Python bindings. The functional bindings can be found on GitHub #link("https://github.com/ECSE303TrevorCubed/bme68x-rs")[here]. This library ships Python bindings for the pre-existing (and safe) #link("https://github.com/carlosgj94/bosch-bme68x-rust")[bosch-bme68x-rust] crate (Rust package).

To build our #link("https://github.com/ECSE303TrevorCubed/bme68x-rs")[bme68x-rs] library from source, you can use #link("https://nixos.org/download/#nix")[`nix`] and run the command ```bash nix build```. This will build a wheel that can then be used in your Python project. Alternatively, use #link("https://docs.astral.sh/uv/")[`uv`] and run ```bash uv add "bme68x-rs @ git+https://github.com/ECSE303TrevorCubed/bme68x-rs.git@v0.1.0"``` to build from source or pull from a GitHub release asset with ```bash uv add "bme68x-rs @ https://github.com/ECSE303TrevorCubed/bme68x-rs/releases/download/v1.0.0/bme68x_rs-1.0.0-cp310-abi3-manylinux_2_28_aarch64.whl"```. Once installed, using the library is incredibly simple:

```py
import bme68x_rs

sensor = bme68x_rs.BME68X(bme68x_rs.BME68X_I2C_ADDR_HIGH)

# 10-step parallel heater profile; durs are milliseconds.
temps = [320, 100, 180, 240, 300, 360, 320, 260, 200, 140]
durs = [150] * 10
shared_ms = 99

sensor.set_heatr_conf(
    bme68x_rs.BME68X_ENABLE,
    temps,
    durs,
    bme68x_rs.BME68X_PARALLEL_MODE,
    shared_ms,
)

sweep = sensor.read_sweep(timeout_ms=15_000)
for field in sweep:
    print(field["gas_index"], field["gas_resistance"], "kOhm")
```

Once we were able to use this library and its bindings for the code, our experience was generally good. This is because of a critical detail where ```py read_sweep()``` gracefully handles malformed readings, returning exactly one entry per heater step only when possible. If a step is missing, has invalid gas data, or (by default) reports an unstable heater, it raises ```py IncompleteSweepError``` with the missing/invalid masks and driver counters. If using this library, pass ```py require_heater_stable=False``` if your high-temperature steps regularly clear the heater-stability flag.

Through using this library in the submitted code, we found that the most common cause of missed reads was from the internal header in the sensor being unstable. This is addressed by handling the error, as mentioned above, and then retrying after a delay that increases upon subsequent failures.

The hardcoded constants in the example above are strictly for the sake of the example, and they can instead be read from a file for more flexibility. In the submitted code, `sniff collect` and `sniff predict` read a JSON heater profile. The default path is `./data/heater_profile.json`, relative to the current working directory, but this can be configured with the `--config` flag to use a different file. The json format we used is as follows:

```json
{
  "id": "heater_354",
  "time_base_ms": 140,
  "temperatures_c": [320, 100, 100, 100, 200, 200, 200, 320, 320, 320],
  "gas_wait_multipliers": [5, 2, 10, 30, 5, 5, 5, 5, 5, 5]
}
```

`gas_wait_multipliers` are the Bosch parallel-mode `GAS_WAIT` repetition values. You can
use `"durations_ms"` instead; they are converted using `time_base_ms`.
`shared_duration_ms` is optional and defaults to the value derived from the sensor's
measurement timing.

Using this fixed library in combination with a Python CLI/driver, we were then able to collect all of the data needed to complete this assignment and give a demonstration of the trained model. We did notice that the sensor takes a few seconds to re-acclimate itself to changing scents in the area, but it was able to identify the air, tea, and coffee accurately *every time* once settled. We weren't able to test the sensor's capabilities through a medium like paper, and we are doubtful of the performance under the circumstances as we found ourselves having to shield the sensor from outside scents when predicting coffee or tea. With newer coffee or a fresher tea bag, however, detection capabilities may skyrocket as we did observe prediction accuracy increasing after refreshing our samples. The produced graphs from our experimentation can be found in @deliverables.

== Suggestions

Our single resounding suggestion is do ditch the C code that was initially used for the provided Python bindings. By using either our library or rewriting the Bosch code in a correct manner, the experience of this lab would dramatically improve. Using a bash script to get around a supposedly inevitable segfault in the C program made for a frustrating experience, especially for a group with heavily software-oriented people who knew it could be done properly.

The overall content of the lab was fairly straightforward, though having the real wires to connect the sensor to the Pi would've been very helpful since we ended up having to solder the header to the sensor in order to get a solid connection.

= Results <deliverables>

#figure(
  image("confusion_matrix.png", width: 85%),
  caption: [Random Forest Confusion Matrix],
)

#figure(
  image("confusion_matrix_nn.png", width: 85%),
  caption: [Neural Network Confusion Matrix],
)

#figure(
  image("nn_loss_curve.png", width: 85%),
  caption: [Neural Network Loss Curve],
)

#figure(
  image("odor_fingerprints.png", width: 85%),
  caption: [Sensor Odor Fingerprints],
)

= Notes
- GPIO pin layout:
```txt
+-----+-----+---------+------+---+---Pi 3B--+---+------+---------+-----+-----+
| BCM | wPi |   Name  | Mode | V | Physical | V | Mode | Name    | wPi | BCM |
+-----+-----+---------+------+---+----++----+---+------+---------+-----+-----+
|     |     |    3.3v |      |   |  1 || 2  |   |      | 5v      |     |     |
|   2 |   8 |   SDA.1 | ALT0 | 1 |  3 || 4  |   |      | 5v      |     |     |
|   3 |   9 |   SCL.1 | ALT0 | 1 |  5 || 6  |   |      | 0v      |     |     |
|   4 |   7 | GPIO. 7 |   IN | 0 |  7 || 8  | 1 | ALT5 | TxD     | 15  | 14  |
|     |     |      0v |      |   |  9 || 10 | 1 | ALT5 | RxD     | 16  | 15  |
|  17 |   0 | GPIO. 0 |   IN | 0 | 11 || 12 | 0 | IN   | GPIO. 1 | 1   | 18  |
|  27 |   2 | GPIO. 2 |   IN | 0 | 13 || 14 |   |      | 0v      |     |     |
|  22 |   3 | GPIO. 3 |   IN | 0 | 15 || 16 | 0 | IN   | GPIO. 4 | 4   | 23  |
|     |     |    3.3v |      |   | 17 || 18 | 0 | IN   | GPIO. 5 | 5   | 24  |
|  10 |  12 |    MOSI | ALT0 | 0 | 19 || 20 |   |      | 0v      |     |     |
|   9 |  13 |    MISO | ALT0 | 0 | 21 || 22 | 0 | IN   | GPIO. 6 | 6   | 25  |
|  11 |  14 |    SCLK | ALT0 | 0 | 23 || 24 | 1 | OUT  | CE0     | 10  | 8   |
|     |     |      0v |      |   | 25 || 26 | 1 | OUT  | CE1     | 11  | 7   |
|   0 |  30 |   SDA.0 |   IN | 1 | 27 || 28 | 1 | IN   | SCL.0   | 31  | 1   |
|   5 |  21 | GPIO.21 |   IN | 1 | 29 || 30 |   |      | 0v      |     |     |
|   6 |  22 | GPIO.22 |   IN | 1 | 31 || 32 | 0 | IN   | GPIO.26 | 26  | 12  |
|  13 |  23 | GPIO.23 |   IN | 0 | 33 || 34 |   |      | 0v      |     |     |
|  19 |  24 | GPIO.24 |   IN | 0 | 35 || 36 | 0 | IN   | GPIO.27 | 27  | 16  |
|  26 |  25 | GPIO.25 |   IN | 1 | 37 || 38 | 0 | IN   | GPIO.28 | 28  | 20  |
|     |     |      0v |      |   | 39 || 40 | 0 | IN   | GPIO.29 | 29  | 21  |
+-----+-----+---------+------+---+----++----+---+------+---------+-----+-----+
| BCM | wPi |   Name  | Mode | V | Physical | V | Mode | Name    | wPi | BCM |
+-----+-----+---------+------+---+---Pi 3B--+---+------+---------+-----+-----+
```

- The wire colors described in the lab instructions were connected to the sensor as
  follows:
  - Red to 3V (3.3V pin on Pi)
  - Black to GND (GND pin on Pi)
  - Yellow to SCK (SCL pin on Pi)
  - Blue to SDI (SDA pin on Pi)
