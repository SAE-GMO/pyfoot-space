"""Das Raumschiff fuer die Uebungen zu logischen Verknuepfungen.

Diese Datei gehoert dir. Fuer Aufgabe 2 des Blattes AB05c nimmst du bei
**einem** Abschnitt die Kommentarzeichen weg, laesst ihn laufen und
vergleichst das Ergebnis mit deiner Vermutung.

Zwei der Abschnitte brauchen `is_asteroid_left()` und `is_asteroid_right()`.
`is_asteroid_left()` steht schon unten (Aufgabe 2a erklaert sie),
`is_asteroid_right()` schreibst du selbst (Aufgabe 2b).
"""

from __future__ import annotations

from space import SensorSpaceship

__all__ = ["LogicSpaceship"]


class LogicSpaceship(SensorSpaceship):
    """Prueft Vermutungen ueber logische Verknuepfungen."""

    __slots__ = ()  # darum kümmern wir uns später

    def init(self) -> None:
        """Hier steht der Abschnitt, den du gerade untersuchst."""
        # a)
        # while (self.is_power_up_here()
        #        or (self.is_asteroid_left() and self.is_asteroid_right())):
        #     self.move()

        # b)
        # while ((self.is_power_up_here() or self.is_asteroid_left())
        #        and self.is_asteroid_right()):
        #     self.move()

        # c)
        # while (((not self.is_power_up_here()) or self.is_asteroid_left())
        #        and self.can_move()):
        #     self.move()

    def is_asteroid_left(self) -> bool:
        self.turn_left()
        if self.can_move():
            self.turn_right()
            return False
        else:
            self.turn_right()
            return True

    def turn_right(self) -> None:
        self.turn_left()
        self.turn_left()
        self.turn_left()
