"""Liegen mehrere PowerUps auf einem Feld, steht ihre Anzahl klein oben rechts.

Wunsch der Lehrkraft vom 01.12.2026: Gestapelte PowerUps sahen aus wie eines.
Die Zahl steht in der Ecke des **Feldes**, nicht des PowerUp-Bildes -- so
verdeckt sie auch ein Raumschiff auf demselben Feld nicht.
"""

from __future__ import annotations

from space import PowerUp, Spaceship, SpaceWorld
from space.actors.power_up import power_ups_changed


class ProbeShip(Spaceship):
    """Ein Raumschiff ohne eigene Anweisungen."""

    def init(self) -> None:
        pass


def _stack(world: SpaceWorld, count: int, x: int = 1, y: int = 1) -> list[PowerUp]:
    power_ups = [PowerUp() for _ in range(count)]
    for power_up in power_ups:
        world.add_object(power_up, x, y)
    return power_ups


def _with_count(power_up: PowerUp) -> bool:
    """Ein Bild mit Anzahl ist so gross wie das Feld; das Grundbild kleiner."""
    return power_up.image.width == power_up.world.cell_size


def test_single_power_up_stays_as_is() -> None:
    world = SpaceWorld(4, 4)
    (power_up,) = _stack(world, 1)

    assert power_up.image is power_up._image
    assert not _with_count(power_up)


def test_count_shown_from_two_power_ups() -> None:
    world = SpaceWorld(4, 4)
    power_ups = _stack(world, 2)

    assert all(_with_count(p) for p in power_ups)


def test_no_badge_outside_a_world() -> None:
    """Etwa in der Klassenleiste des Editors."""
    power_up = PowerUp()

    assert power_up.image is power_up._image


def test_collecting_updates_count_at_once() -> None:
    world = SpaceWorld(4, 4)
    ship = ProbeShip()
    world.add_object(ship, 1, 1)
    first, second = _stack(world, 2)
    assert _with_count(first)

    ship.collect_power_up()

    remaining = world.objects_at(1, 1, PowerUp)
    assert len(remaining) == 1
    assert not _with_count(remaining[0])


def test_dropping_updates_count_at_once() -> None:
    world = SpaceWorld(4, 4)
    ship = ProbeShip(power_ups=5)
    world.add_object(ship, 1, 1)

    ship.drop_power_up()
    (single,) = world.objects_at(1, 1, PowerUp)
    assert not _with_count(single)

    ship.drop_power_up()
    assert all(_with_count(p) for p in world.objects_at(1, 1, PowerUp))


def test_moving_changes_both_cells() -> None:
    """Im Editor kann man ein PowerUp auf ein anderes Feld ziehen."""
    world = SpaceWorld(4, 4)
    first, second = _stack(world, 2)

    second.set_location(2, 2)

    assert not _with_count(first)
    assert not _with_count(second)


def test_image_is_not_redrawn_every_time() -> None:
    """Gezeichnet wird viele Male in der Sekunde."""
    world = SpaceWorld(4, 4)
    power_up, _ = _stack(world, 2)

    assert power_up.image is power_up.image


def test_number_changes_image() -> None:
    world = SpaceWorld(4, 4)
    power_up, *_ = _stack(world, 2)
    with_two = power_up.image

    world.add_object(PowerUp(), 1, 1)

    assert power_up.image is not with_two


def test_removal_from_outside_is_reported() -> None:
    """Was ohne Raumschiff verschwindet (Editor), meldet `power_ups_changed`."""
    world = SpaceWorld(4, 4)
    first, second = _stack(world, 2)

    world.remove_object(second)
    power_ups_changed()

    assert not _with_count(first)
