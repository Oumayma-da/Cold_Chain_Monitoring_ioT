"""
Montre la prédiction avec 16 minutes de données SIMULÉES (extraites du CSV du TP).

    python manage.py demo_prediction                (alerte préventive : va dépasser 8 °C)
    python manage.py demo_prediction --normal       (situation normale)

La valeur reste affichée jusqu'à la prochaine vraie mesure du capteur.
Pour tout supprimer : python manage.py remplir_demo --effacer
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from DHT.models import Dht11
from DHT.prediction import CHAMPS, FICHIER_MODELE, predire

# Moment du CSV choisi pour la démo (dans la partie "test", jamais vue par le modèle) :
# 6,9 °C à cet instant, et 9,7 °C réellement atteints 15 minutes plus tard
MOMENT_ALERTE = '2026-01-27 14:45:00'


class Command(BaseCommand):
    help = "Démonstration de la prédiction avec des données simulées"

    def add_arguments(self, parser):
        parser.add_argument('--normal', action='store_true', help="Montre une situation normale")

    def handle(self, *args, **options):
        import pandas as pd

        df = pd.read_csv(FICHIER_MODELE.parent / 'cold_chain.csv')
        fin = len(df) - 1 if options['normal'] else df.index[df.Timestamp == MOMENT_ALERTE][0]
        lignes = df.iloc[fin - 15:fin + 1].to_dict('records')

        maintenant = timezone.now()
        for i, ligne in enumerate(lignes):
            m = Dht11.objects.create(simulee=True, **{champ: ligne[col] for col, champ in CHAMPS.items()})
            Dht11.objects.filter(pk=m.pk).update(dt=maintenant - timedelta(minutes=15 - i))

        r = predire()
        self.stdout.write(self.style.SUCCESS(
            f"Maintenant : {r['actuelle']} °C | Dans 15 min : {r['prevue']} °C | {r['message']} {r['detail']}"))
