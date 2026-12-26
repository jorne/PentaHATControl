"""Stand-ins for the hardware libraries."""

from types import SimpleNamespace
from typing import ClassVar


class FakeLgpio:
    SET_PULL_UP = 32

    class error(Exception):  # noqa: N801, N818 - mirrors the lgpio name
        pass

    def __init__(self, labels=("pinctrl-rp1",)):
        self.labels = labels
        self.levels = {}
        self.pwm = {}
        self.calls = []

    def gpiochip_open(self, number):
        if number >= len(self.labels):
            raise self.error("no such chip")
        return number

    def gpio_get_chip_info(self, handle):
        return [0, 54, f"gpiochip{handle}", self.labels[handle]]

    def gpiochip_close(self, handle):
        self.calls.append(("close", handle))

    def gpio_claim_output(self, handle, pin, level):
        self.levels[pin] = level

    def gpio_claim_input(self, handle, pin, flags):
        self.levels.setdefault(pin, 1)

    def gpio_read(self, handle, pin):
        return self.levels[pin]

    def gpio_write(self, handle, pin, level):
        self.levels[pin] = level
        self.calls.append(("write", pin, level))

    def tx_pwm(self, handle, pin, frequency, duty):
        self.pwm[pin] = (frequency, duty)
        self.calls.append(("pwm", pin, frequency, duty))


class FakeUInput:
    instances: ClassVar[list["FakeUInput"]] = []

    def __init__(self, capabilities, name):
        self.capabilities = capabilities
        self.events = []
        self.closed = False
        FakeUInput.instances.append(self)

    def write(self, event_type, code, value):
        self.events.append((code, value))

    def syn(self):
        pass

    def close(self):
        self.closed = True


FAKE_EVDEV = SimpleNamespace(ecodes=SimpleNamespace(EV_KEY=1, KEY_POWER=116), UInput=FakeUInput)
