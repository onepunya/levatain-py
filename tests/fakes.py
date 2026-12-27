"""Pengganti tipe event neonize untuk test."""

from types import SimpleNamespace


def MessageSource(**kw):
    return SimpleNamespace(**kw)


def MessageInfo(**kw):
    return SimpleNamespace(**kw)


def MessageEv(**kw):
    return SimpleNamespace(**kw)
