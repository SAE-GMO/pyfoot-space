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


def _stapel(world: SpaceWorld, anzahl: int, x: int = 1, y: int = 1) -> list[PowerUp]:
    power_ups = [PowerUp() for _ in range(anzahl)]
    for power_up in power_ups:
        world.add_object(power_up, x, y)
    return power_ups


def _mit_anzahl(power_up: PowerUp) -> bool:
    """Ein Bild mit Anzahl ist so gross wie das Feld; das Grundbild kleiner."""
    return power_up.image.width == power_up.world.cell_size


def test_ein_einzelnes_powerup_bleibt_wie_es_ist() -> None:
    world = SpaceWorld(4, 4)
    (power_up,) = _stapel(world, 1)

    assert power_up.image is power_up._image
    assert not _mit_anzahl(power_up)


def test_ab_zwei_powerups_steht_die_anzahl_da() -> None:
    world = SpaceWorld(4, 4)
    power_ups = _stapel(world, 2)

    assert all(_mit_anzahl(p) for p in power_ups)


def test_ausserhalb_einer_welt_kein_schild() -> None:
    """Etwa in der Klassenleiste des Editors."""
    power_up = PowerUp()

    assert power_up.image is power_up._image


def test_einsammeln_aktualisiert_die_anzahl_sofort() -> None:
    world = SpaceWorld(4, 4)
    ship = ProbeShip()
    world.add_object(ship, 1, 1)
    erstes, zweites = _stapel(world, 2)
    assert _mit_anzahl(erstes)

    ship.collect_power_up()

    uebrig = world.objects_at(1, 1, PowerUp)
    assert len(uebrig) == 1
    assert not _mit_anzahl(uebrig[0])


def test_ablegen_aktualisiert_die_anzahl_sofort() -> None:
    world = SpaceWorld(4, 4)
    ship = ProbeShip(power_ups=5)
    world.add_object(ship, 1, 1)

    ship.drop_power_up()
    (einzeln,) = world.objects_at(1, 1, PowerUp)
    assert not _mit_anzahl(einzeln)

    ship.drop_power_up()
    assert all(_mit_anzahl(p) for p in world.objects_at(1, 1, PowerUp))


def test_verschieben_aendert_beide_felder() -> None:
    """Im Editor kann man ein PowerUp auf ein anderes Feld ziehen."""
    world = SpaceWorld(4, 4)
    erstes, zweites = _stapel(world, 2)

    zweites.set_location(2, 2)

    assert not _mit_anzahl(erstes)
    assert not _mit_anzahl(zweites)


def test_das_bild_wird_nicht_jedes_mal_neu_gezeichnet() -> None:
    """Gezeichnet wird viele Male in der Sekunde."""
    world = SpaceWorld(4, 4)
    power_up, _ = _stapel(world, 2)

    assert power_up.image is power_up.image


def test_die_zahl_aendert_das_bild() -> None:
    world = SpaceWorld(4, 4)
    power_up, *_ = _stapel(world, 2)
    bei_zwei = power_up.image

    world.add_object(PowerUp(), 1, 1)

    assert power_up.image is not bei_zwei


def test_entfernen_von_aussen_wird_gemeldet() -> None:
    """Was ohne Raumschiff verschwindet (Editor), meldet `power_ups_changed`."""
    world = SpaceWorld(4, 4)
    erstes, zweites = _stapel(world, 2)

    world.remove_object(zweites)
    power_ups_changed()

    assert not _mit_anzahl(erstes)
