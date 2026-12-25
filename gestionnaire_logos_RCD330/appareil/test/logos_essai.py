"""Logos et liste de stations d'essai, pour que les tests ne dépendent pas d'une vraie liste.

Usage : python3 test/logos_essai.py <dossier>
Écrit 15 images et stations.txt. RMC est à 104.3 MHz et RTL2 à 96.4 MHz ; rien à 101.1, 102.2
et 103.9 MHz : l'autotest (autotest.sh) s'en sert.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw

STATIONS = [
    ("RMC", "104.3", "RMC"), ("France Inter", "95.9", "INTER, FRINTER"), ("Chérie FM", "92.7", ""),
    ("RTL2", "96.4", ""), ("Nostalgie", "91.4", "NOSTALGI"), ("France Culture", "89.2", ""),
    ("Rire et Chansons", "106.1", ""), ("Jazz Radio", "88.7", ""), ("RCFM", "88.2", "ICI*"),
    ("France Info", "105.5", ""), ("NRJ", "100.8", ""), ("Skyrock", "89.7", ""), ("RFM", "98.5", ""),
    ("Fun Radio", "99.4", ""), ("France Musique", "93.9", ""),
]


def main() -> None:
    dossier = Path(sys.argv[1])
    dossier.mkdir(parents=True, exist_ok=True)
    blocs = []
    for i, (nom, freq, rds) in enumerate(STATIONS, 1):
        img = Image.new("RGBA", (320, 200), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        teinte = (40 + 13 * i, 220 - 11 * i, (90 * i) % 256, 255)
        d.rounded_rectangle((4, 4, 316, 196), 30, fill=teinte, outline="white", width=5)
        d.ellipse((20 + 5 * i, 40, 140 + 5 * i, 160), fill=(255, 255, 255, 160))
        d.text((60, 90), nom, fill="black")
        img.save(dossier / f"logo{i:02d}.png")
        blocs.append(
            f"Tuile {i}\nNom de la radio : {nom}\nNom du fichier : logo{i:02d}.png\n"
            f"Fréquence de la station : {freq} MHz\n" + (f"Nom RDS : {rds}\n" if rds else "")
        )
    (dossier / "stations.txt").write_text("\n".join(blocs), encoding="utf-8")


if __name__ == "__main__":
    main()
