"""
Fait re-sonner les opérateurs tant qu'ils n'ont pas réagi (à laisser tourner à côté du site).

    python manage.py relancer_alertes

Les règles sont dans DHT/sonnerie.py.
"""
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from DHT.sonnerie import relancer


class Command(BaseCommand):
    help = "Relance les alertes mobiles tant que l'opérateur n'a pas réagi"

    def handle(self, *args, **options):
        self.stdout.write("Relances démarrées (Ctrl + C pour arrêter).")
        try:
            while True:
                try:
                    for ligne in relancer():
                        self.stdout.write(ligne)
                except Exception as erreur:   # une erreur passagère ne doit pas arrêter les alertes
                    self.stdout.write(self.style.ERROR(f"Erreur : {erreur!r}"))
                close_old_connections()
                time.sleep(10)
        except KeyboardInterrupt:
            self.stdout.write("Arrêt.")
