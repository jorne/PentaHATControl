import threading

from fakes import FAKE_EVDEV, FakeUInput

from pentahatcontrol.button import ButtonEvent, ButtonMonitor, ButtonStateMachine, PowerKey
from pentahatcontrol.config import ButtonConfig
from pentahatcontrol.gpio import GpioChip


def events(machine, samples):
    """Feed (time, pressed) samples and return the events that come out."""
    return [event for now, pressed in samples if (event := machine.sample(pressed, now))]


def level(start, end, pressed):
    """Samples every 10 ms with the button in one position."""
    return [(tick / 100, pressed) for tick in range(int(start * 100), int(end * 100))]


def test_short_press():
    samples = level(0, 1, False) + level(1, 1.5, True) + level(1.5, 2, False)
    assert events(ButtonStateMachine(8), samples) == [ButtonEvent.PRESS, ButtonEvent.RELEASE]


def test_contact_bounce_is_ignored():
    samples = [(0, False), (0.02, True), (0.04, False), (0.06, True), (0.08, False), (0.2, False)]
    assert events(ButtonStateMachine(8), samples) == []


def test_long_hold_forces_off_once():
    samples = level(0, 1, False) + level(1, 15, True) + level(15, 16, False)
    assert events(ButtonStateMachine(8), samples) == [
        ButtonEvent.PRESS,
        ButtonEvent.FORCE_OFF,
        ButtonEvent.RELEASE,
    ]


def test_release_just_before_the_limit_does_not_force_off():
    samples = level(0, 1, False) + level(1, 8.9, True) + level(8.9, 10, False)
    assert ButtonEvent.FORCE_OFF not in events(ButtonStateMachine(8), samples)


def test_force_off_can_be_disabled():
    samples = level(0, 1, False) + level(1, 30, True)
    assert events(ButtonStateMachine(0), samples) == [ButtonEvent.PRESS]


def test_button_down_at_start_is_ignored():
    """A stuck pin must never shut the machine down."""
    assert events(ButtonStateMachine(8), level(0, 30, True)) == []


def test_monitor_forwards_power_key(lgpio):
    forced = []
    monitor = ButtonMonitor(
        GpioChip(lgpio), ButtonConfig(), PowerKey(FAKE_EVDEV), lambda: forced.append(True)
    )
    for now, pin_level in [(0, 1), (1, 0), (1.1, 0), (10, 0), (11, 1), (11.1, 1)]:
        lgpio.levels[17] = pin_level
        monitor.poll(now)
    assert FakeUInput.instances[-1].events == [(116, 1), (116, 0)]
    assert forced == [True]


def test_run_keeps_watching_a_held_button_after_stop(lgpio, monkeypatch):
    clock = iter(tick * 0.5 for tick in range(3, 100))
    monkeypatch.setattr("time.monotonic", lambda: next(clock))
    monkeypatch.setattr("time.sleep", lambda _: None)
    stop = threading.Event()
    forced = []

    def force_off():
        forced.append(True)
        lgpio.levels[17] = 1  # let go so that run() can return

    monitor = ButtonMonitor(GpioChip(lgpio), ButtonConfig(), PowerKey(FAKE_EVDEV), force_off)
    monitor.poll(0)
    lgpio.levels[17] = 0
    monitor.poll(0.5)
    monitor.poll(1)
    stop.set()
    monitor.run(stop)
    assert forced == [True]
