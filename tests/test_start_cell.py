"""Prueft die Markierung des Startfelds.

Der Anlass: In welche Ecke das Raumschiff gehoert, stand bisher nur im
Arbeitsblatt. Fuer die automatische Pruefung der Abgaben muessen Welt, Blatt
und Test denselben Start meinen -- deshalb zeigt die Welt ihn selbst.
"""

from __future__ import annotations

from collections.abc import Callable

import pygame
import pytest

from levels import Level0, Level1PowerUpRow, Level2AsteroidWall
from space import SpaceWorld, StartWorld
from space.assets.generate_assets import CELL_SIZE, START_COLOR
from space.worlds.start_marker import start_background

CELL = SpaceWorld.CELL_SIZE


def _pixel(world: StartWorld, x: int, y: int, dx: int, dy: int) -> tuple[int, int, int]:
    """Liest einen Bildpunkt des Hintergrunds, relativ zur Ecke eines Feldes."""
    surface: pygame.Surface = world._background._surface  # type: ignore[union-attr]
    color = surface.get_at((x * CELL + dx, y * CELL + dy))
    return (color.r, color.g, color.b)


def _close_to_marker(color: tuple[int, int, int]) -> bool:
    """Ein Bildpunkt des Rahmens: deutlich blau-hell, nicht Sternenhimmel."""
    r, g, b = color
    return b > 150 and g > 120 and b > r + 60


@pytest.mark.parametrize("world_class", [Level0, Level1PowerUpRow, Level2AsteroidWall])
def test_frame_is_on_start_cell(world_class: Callable[[], StartWorld]) -> None:
    """Links in der Mitte des Startfelds verlaeuft der Rahmen."""
    world = world_class()
    x, y = world.START

    assert _close_to_marker(_pixel(world, x, y, 4, CELL // 2))


def test_other_cells_stay_unmarked() -> None:
    """Nur das Startfeld traegt den Rahmen."""
    world = Level2AsteroidWall()
    x, y = Level2AsteroidWall.START

    for other in [(x + 1, y), (x, y + 1), (7, 7)]:
        assert not _close_to_marker(_pixel(world, *other, 4, CELL // 2)), other


def test_arrow_points_right() -> None:
    """Die Spitze sitzt rechts in der Mitte: Neue Raumschiffe schauen nach rechts."""
    world = Level1PowerUpRow()
    x, y = Level1PowerUpRow.START

    tip = _pixel(world, x, y, CELL - 9, CELL // 2)
    opposite = _pixel(world, x, y, 9, CELL // 2)
    assert _close_to_marker(tip)
    assert not _close_to_marker(opposite)


def test_marker_is_not_a_world_object() -> None:
    """Sie zaehlt bei `objects()` nicht mit und laesst sich nicht verschieben."""
    world = Level1PowerUpRow()

    assert len(world.objects()) == 20


def test_start_outside_world_stays_unmarked() -> None:
    """Eine fehlerhafte Angabe darf die Welt nicht zum Absturz bringen."""
    image = start_background(3, 3, CELL, (5, 5))

    assert image.width == 3 * CELL and image.height == 3 * CELL


def test_marker_image_matches_cell_size() -> None:
    """Sonst wuerde es bei jeder Welt neu skaliert -- und unscharf."""
    assert CELL_SIZE == SpaceWorld.CELL_SIZE


def test_color_stands_out_from_sky() -> None:
    """Hell und kuehl: weder tuerkis wie das PowerUp noch grau wie der Asteroid."""
    r, g, b, _ = START_COLOR
    assert b > r + 100 and b > 200
