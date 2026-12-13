"""PLACEHOLDER corpus so the site runs before a real index is wired in. Not real articles."""

from contracts import Document

_DOCS = [
    ("Black hole thermodynamics",
     "Black hole thermodynamics is the area of study that seeks to reconcile the laws of "
     "thermodynamics with the existence of black hole event horizons."),
    ("Hawking radiation",
     "Hawking radiation is thermal radiation predicted to be emitted by a black hole due "
     "to quantum effects near the event horizon."),
    ("Treaty of Versailles",
     "The Treaty of Versailles was a peace treaty signed in 1919. It ended the state of war "
     "between Germany and most of the Allied Powers."),
    ("Monsoon",
     "A monsoon is a seasonal change in wind and precipitation. Agriculture across South Asia "
     "depends on the summer monsoon."),
]

DOCUMENTS = [
    Document(i, title.replace(" ", "_"), title, body,
             "https://en.wikipedia.org/wiki/" + title.replace(" ", "_"))
    for i, (title, body) in enumerate(_DOCS)
]
