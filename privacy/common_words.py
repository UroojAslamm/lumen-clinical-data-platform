"""Ordinary words that are also first or last names, and that web files and reports need.

"Mark", "Grant" or "White" in a page is no evidence of a leak, so the scanner does not search for
these names on their own. It still finds them with their digits ("Mark123") and in full names
("Mark White"). Keep this list short: every word on it is a blind spot.
"""

COMMON_WORDS = frozenset(
    """
    an any april art asian ask august bar base best bins black block blue bond book box branch
    bright brown bush case cash chance chart chase chi christian clay close cook corner cross
    crystal dark dash dawn day december del dot down drop else england english fair faith
    february female field fields first fisher flow ford forest frame france free french frost
    gene german given glass golden grace grant gray green hall hand hands head hill hills
    hispanic holiday hope irish january july june key king lane lang last law least little long
    love low major male man many march mark marks married max may melody mill mills min more
    moss my native norm notice november ocean october other page pearl pool post power price
    rain read rich ring river rock root rose run sage scottish scroll season see september sharp
    short single sky small so son spring star stone storm strong summer sun the time tiny trace
    true un union val van ward wave way weeks west white will wing winter wise wood woods worth
    young
    """.split()
)
