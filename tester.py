#!/usr/bin/env python3
"""Un serveur Minecraft Java répond-il ? Sans compte, et sans lancer le jeu.

    python3 tester.py play.pokerayou.academy      une adresse (avec ou sans :port)
    python3 tester.py --liste                     toutes les adresses de serveurs.csv

Le programme pose la question de la liste multijoueur du jeu (« Server List Ping ») : personne ne se connecte.
Un silence ne prouve rien : un serveur redémarre, change de machine ou filtre. Réessaie plus tard avant de conclure.
Python 3.8 ou plus récent, rien à installer.
"""
import csv
import json
import pathlib
import socket
import struct
import sys
import time
import urllib.request

ATTENTE = 8  # secondes


def trouver(adresse):
    """Hôte et port, comme le fait le jeu : port écrit, sinon enregistrement SRV, sinon 25565."""
    hote, _, port = adresse.strip().partition(':')
    if port:
        return hote, int(port)
    question = f'https://dns.google/resolve?name=_minecraft._tcp.{hote}&type=SRV'
    try:
        with urllib.request.urlopen(question, timeout=ATTENTE) as reponse:
            for r in json.load(reponse).get('Answer', []):
                if r.get('type') == 33:
                    _, _, port, cible = r['data'].split()
                    return cible.rstrip('.'), int(port)
    except (OSError, ValueError):
        pass
    return hote, 25565


def varint(n):
    """Un entier au format du protocole de Minecraft."""
    sortie = b''
    while True:
        morceau, n = n & 0x7F, n >> 7
        sortie += bytes([morceau | (0x80 if n else 0)])
        if not n:
            return sortie


def lire_varint(lire):
    valeur = 0
    for i in range(5):
        octet = lire(1)[0]
        valeur |= (octet & 0x7F) << (7 * i)
        if not octet & 0x80:
            return valeur
    raise ValueError('réponse illisible')


def etat(adresse):
    """Version et nombre de joueurs annoncés par le serveur ; une erreur OSError s'il se tait."""
    hote, port = trouver(adresse)
    with socket.create_connection((hote, port), ATTENTE) as prise:
        prise.settimeout(ATTENTE)

        def lire(n):
            recu = b''
            while len(recu) < n:
                paquet = prise.recv(n - len(recu))
                if not paquet:
                    raise ConnectionError('connexion coupée')
                recu += paquet
            return recu

        nom = adresse.strip().partition(':')[0].encode()
        bonjour = b'\x00' + varint(767) + varint(len(nom)) + nom + struct.pack('>H', port) + varint(1)
        prise.sendall(varint(len(bonjour)) + bonjour + b'\x01\x00')
        lire_varint(lire)  # taille du paquet
        lire_varint(lire)  # numéro du paquet
        donnees = json.loads(lire(lire_varint(lire)).decode('utf-8', 'replace'))
    joueurs = donnees.get('players') or {}
    return {'version': (donnees.get('version') or {}).get('name', '?'), 'joueurs': joueurs.get('online'), 'places': joueurs.get('max')}


def dire(adresse):
    try:
        e = etat(adresse)
        print(f"{adresse} : répond, version {e['version']}, {e['joueurs']} joueurs sur {e['places']}")
        return True
    except (OSError, ValueError) as erreur:
        print(f'{adresse} : silence ({erreur or type(erreur).__name__})')
        return False


if __name__ == '__main__':
    if len(sys.argv) != 2 or sys.argv[1] in ('-h', '--help'):
        sys.exit(__doc__)
    if sys.argv[1] != '--liste':
        sys.exit(0 if dire(sys.argv[1]) else 1)
    with open(pathlib.Path(__file__).with_name('serveurs.csv'), encoding='utf-8-sig', newline='') as f:
        for ligne in csv.DictReader(f):
            dire(ligne['adresse'])
            time.sleep(1)
