"""PowerUps -- die Objekte, die ein Raumschiff einsammeln und ablegen kann."""

from __future__ import annotations

import time
from collections import Counter

from pyfoot import Actor, Color, Image, World, random_number

__all__ = ["PowerUp", "RandomPowerUp", "power_ups_changed"]

#: Ab dieser Anzahl zeigt ein Feld die Zahl seiner PowerUps.
MIN_COUNT_SHOWN = 2

#: So lange (Sekunden) gilt die gezaehlte Verteilung hoechstens. Aenderungen
#: durch Raumschiffe melden sich sofort (`power_ups_changed`); nur was der
#: Editor entfernt, wird erst nach dieser Zeit bemerkt.
_COUNT_MAX_AGE = 0.05

#: Welt, Zeitpunkt und Anzahl je Feld der zuletzt gezaehlten Verteilung.
_counted: tuple[World | None, float, Counter[tuple[int, int]]] = (None, 0.0, Counter())


def power_ups_changed() -> None:
    """Meldet, dass PowerUps dazugekommen, verschwunden oder gewandert sind."""
    global _counted
    _counted = (None, 0.0, Counter())


def _count_at(world: World, x: int, y: int) -> int:
    """Anzahl der PowerUps auf dem Feld (x, y).

    Gezaehlt wird einmal fuer die ganze Welt und nicht fuer jedes PowerUp
    einzeln -- sonst wuchse der Aufwand je Bild mit dem Quadrat der Anzahl.
    """
    global _counted
    counted_world, counted_at, counts = _counted
    now: float = time.perf_counter()
    if (counted_world is not world) or (now - counted_at > _COUNT_MAX_AGE):
        counts = Counter((p.x, p.y) for p in world.objects(PowerUp))
        _counted = (world, now, counts)
    return counts[(x, y)]


def _badge(count: int, cell_size: int) -> Image:
    """Kleines Schild mit der Anzahl, fuer die rechte obere Ecke des Feldes."""
    text: Image = Image.from_text(str(count), max(12, cell_size // 4), Color(255, 255, 255))
    # `from_text` laesst 6 Bildpunkte Rand; das Schild schneidet ihn knapp ab.
    width, height = text.width - 6, text.height - 9
    badge: Image = Image.blank(width, height, Color(170, 255, 230))
    badge.draw_image(Image.blank(width - 2, height - 2, Color(20, 30, 60)), 1, 1)
    badge.draw_image(text, -3, -5)
    return badge


class PowerUp(Actor):
    """Ein PowerUp, das auf einem Feld liegt.

    Liegen mehrere PowerUps auf einem Feld, steht ihre Anzahl klein in der
    rechten oberen Ecke des Feldes.
    """

    __slots__ = ("_shown",)

    def __init__(self) -> None:
        super().__init__(image=Image.from_file("power_up.png"))
        #: Zuletzt gezeigtes Bild mit Anzahl: (Grundbild, Anzahl, Feldgroesse, Bild).
        self._shown: tuple[Image, int, int, Image] | None = None

    @property
    def image(self) -> Image:
        """Das Bild des PowerUps -- mit der Anzahl, wenn mehrere auf dem Feld liegen."""
        base: Image = self._image
        if not self.has_world:
            return base
        world: World = self.world
        count: int = _count_at(world, self.x, self.y)
        if count < MIN_COUNT_SHOWN:
            return base
        cell: int = world.cell_size
        if self._shown is not None:
            old_base, old_count, old_cell, picture = self._shown
            if (old_base is base) and (old_count == count) and (old_cell == cell):
                return picture
        picture = Image.blank(max(cell, base.width), max(cell, base.height))
        picture.draw_image(base, (picture.width - base.width) // 2,
                           (picture.height - base.height) // 2)
        badge: Image = _badge(count, cell)
        picture.draw_image(badge, picture.width - badge.width - 1, 1)
        self._shown = (base, count, cell, picture)
        return picture

    @image.setter
    def image(self, value: Image) -> None:
        self._image = value

    def on_added_to_world(self, world: World) -> None:
        """Die Anzahl auf dem Feld hat sich geaendert."""
        power_ups_changed()

    def set_location(self, x: int, y: int) -> None:
        """Beim Verschieben aendert sich die Anzahl auf zwei Feldern."""
        super().set_location(x, y)
        power_ups_changed()


class RandomPowerUp(PowerUp):
    """Ein PowerUp, das nur mit einer bestimmten Wahrscheinlichkeit erscheint.

    Sobald es einer Welt hinzugefuegt wird, entscheidet der Zufall, ob es
    bestehen bleibt.
    """

    __slots__ = ("_probability",)

    def __init__(self, probability: float = 0.5) -> None:
        """Erzeugt ein PowerUp mit zufaelligem Bestand.

        Args:
            probability: Wahrscheinlichkeit zwischen 0.0 und 1.0, mit der das
                PowerUp bestehen bleibt. 1.0 bedeutet: bleibt immer.
        """
        if not 0.0 <= probability <= 1.0:
            raise ValueError(
                f"Die Wahrscheinlichkeit muss zwischen 0.0 und 1.0 liegen, war {probability}."
            )
        super().__init__()
        self._probability = probability

    @property
    def probability(self) -> float:
        """Wahrscheinlichkeit, mit der das PowerUp bestehen bleibt."""
        return self._probability

    def construction_code(self) -> str:
        """Nennt die Wahrscheinlichkeit mit, damit sie beim Sichern bleibt."""
        return f"{type(self).__name__}({self._probability})"

    def on_added_to_world(self, world: World) -> None:
        """Entscheidet beim Einfuegen, ob das PowerUp bestehen bleibt."""
        super().on_added_to_world(world)
        if random_number(1000) >= self._probability * 1000:
            world.remove_object(self)
            power_ups_changed()
