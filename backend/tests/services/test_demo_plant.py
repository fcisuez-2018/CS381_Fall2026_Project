# demo plant tests

import numpy as np

from scpp.services.demo_plant import demo_conditions
from scpp.telemetry import SimulatedSensor
from scpp.telemetry.protocol import validate_reading


def test_the_invented_plant_stays_believable_and_moves():
    states = [demo_conditions(1_700_000_000 + second) for second in range(0, 3_600, 7)]
    sun, power, rise = (np.array([s[name] for s in states]) for name in ("irradiance", "power_kw", "rise_k"))
    assert 100 < sun.min() < sun.max() < 1_100 and np.ptp(sun) > 200
    assert np.corrcoef(sun, power)[0, 1] > 0.99 and 5 < rise.min() < rise.max() < 45


def test_a_braked_turbine_makes_no_power():
    sensor = SimulatedSensor("turbine_hub", conditions=demo_conditions, seed=1)
    before = validate_reading(sensor.reading())
    sensor.brake_engaged = True
    after = [sensor.reading() for _ in range(15)][-1]
    assert before["power_kw"] > 10 and after["power_kw"] == 0 == after["turbine_rpm"]
