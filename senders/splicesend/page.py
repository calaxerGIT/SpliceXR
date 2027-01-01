"""Puts the phone page together: index.html, and the scripts that stand in for its two comments."""
PLAYER, HALO = "/* wrist-player */", "/* halo-modules */"
MODULES = ("halo-link.js", "halo-fx.js", "halo-pages.js", "halo-agent.js", "pad.js")


def files(room):
    """Everything the page is made of. A module that is not there is left out."""
    return [f for f in (room / n for n in ("index.html", "wrist.js", "player.js", *MODULES)) if f.exists()]


def assemble(room, player=False):
    """The page as text. wrist.js is needed once: by the wrist player if that is on, else by Halo alone."""
    def read(*names):
        return "\n".join((room / n).read_text(encoding="utf-8") for n in names if (room / n).exists())
    page = read("index.html")
    if player:
        page = page.replace(PLAYER, read("wrist.js", "player.js"), 1)
    return page.replace(HALO, read(*(() if player else ("wrist.js",)), *MODULES), 1)
