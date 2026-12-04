# Lab Assignment 7 - BME 688 Sensor

Authors: Trevor Swan, Justin Fossume, Trevor Nichols

## Running the Sniffer

- Collect data with `./sniff collect <class>`
- Train the model with `./sniff train rf` or `./sniff train nn`
- Run the prediction with `./sniff predict <class>`

## Heater profile

`sniff collect` and `sniff predict` read a JSON heater profile. The default path is
`./data/heater_profile.json`, relative to the current working directory; pass
`--config` to use a different file. See [`heater_profile.example.json`](heater_profile.example.json) for an example.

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
