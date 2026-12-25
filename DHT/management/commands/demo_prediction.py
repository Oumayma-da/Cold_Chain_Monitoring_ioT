from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from DHT.models import Dht11
from DHT.prediction import CHAMPS, FICHIER_MODELE, predire


class Command(BaseCommand):
    help = "Démonstration : insère les 16 dernières mesures du CSV à l'heure actuelle."

    def handle(self, *args, **options):
        import pandas as pd

        lignes = pd.read_csv(FICHIER_MODELE.parent / 'cold_chain.csv').tail(16)
        maintenant = timezone.now()
        ids = []
        for i, ligne in enumerate(lignes.to_dict('records')):
            m = Dht11.objects.create(**{champ: ligne[col] for col, champ in CHAMPS.items()})
            Dht11.objects.filter(pk=m.pk).update(dt=maintenant - timedelta(minutes=15 - i))
            ids.append(m.pk)
        self.stdout.write(f"Mesures de démonstration : id {ids[0]} à {ids[-1]} (à supprimer dans l'admin).")
        self.stdout.write(str(predire()))
