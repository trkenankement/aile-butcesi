"""Bugünün tarihi tek yerden okunur; testler burayı değiştirerek ileri tarihleri dener."""

from __future__ import annotations

from datetime import date


def today() -> date:
    return date.today()
