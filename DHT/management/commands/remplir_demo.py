"""
Remplit la base pour la démo : 14 jours de mesures SIMULÉES + 4 incidents terminés.

    python manage.py remplir_demo             (recommence à zéro si c'est déjà rempli)
    python manage.py remplir_demo --effacer   (supprime toutes les données simulées)

Les vraies mesures du capteur ne sont jamais modifiées, et aucune alerte n'est envoyée.
"""
import math
import random
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from DHT.models import Dht11, Evenement, Incident, Operateur, Seuil

JOURS = 14
PAS = timedelta(minutes=20)   # comme le vrai capteur

# Les incidents : il y a combien de jours, températures hors limites, commentaire, raison de clôture
INCIDENTS = [
    (12.3, [9.1, 10.4],
     "Porte du frigo mal fermée, je l'ai refermée.", "Porte refermée, catalyseurs vérifiés."),
    (8.6, [8.7, 9.8, 10.9, 11.6, 10.2],
     "Le joint de la porte est usé, je préviens le responsable.", "Joint de la porte remplacé."),
    (5.1, [8.9, 10.3, 11.8, 12.7, 13.1, 12.9, 11.4, 9.6],
     "Panne du compresseur, catalyseurs déplacés dans le frigo de secours.", "Compresseur réparé et testé."),
    (1.7, [1.4, 0.8, 1.6],
     "Thermostat réglé trop bas, je l'ai remonté.", None),   # None = résolu mais pas encore clôturé
]


class Command(BaseCommand):
    help = "Remplit la base avec des données simulées pour la démo"

    def add_arguments(self, parser):
        parser.add_argument('--effacer', action='store_true', help="Supprime les données simulées")

    @transaction.atomic
    def handle(self, *args, **options):
        nb_incidents = Incident.objects.filter(simule=True).count()
        nb_mesures = Dht11.objects.filter(simulee=True).count()
        Incident.objects.filter(simule=True).delete()
        Dht11.objects.filter(simulee=True).delete()
        if nb_mesures or nb_incidents:
            self.stdout.write(f"Supprimé : {nb_mesures} mesures et {nb_incidents} incidents simulés.")
        if options['effacer']:
            return

        self.operateurs = {op.niveau: op for op in Operateur.objects.select_related('user')}
        if not self.operateurs:
            raise CommandError("Aucun opérateur. Lance d'abord : python manage.py creer_operateurs")
        self.admin = User.objects.filter(is_superuser=True).first()
        self.seuil = Seuil.obtenir('temp')
        self.hasard = random.Random(42)   # toujours les mêmes données

        # On s'arrête avant la 1re vraie mesure récente, pour ne pas mélanger les courbes
        fin = timezone.now()
        debut = fin - timedelta(days=JOURS)
        premiere = Dht11.objects.filter(dt__gte=debut).order_by('dt').first()
        if premiere:
            fin = premiere.dt

        # Numéro de mesure -> température de l'incident
        nombre = int((fin - debut) / PAS)
        hors_limites, departs = {}, []
        for jours, temps, *_ in INCIDENTS:
            depart = int(timedelta(days=JOURS - jours) / PAS)
            departs.append(depart)
            hors_limites.update({depart + i: t for i, t in enumerate(temps)})

        for n in range(nombre):
            self.creer_mesure(debut + n * PAS, hors_limites.get(n, self.temperature_normale(n)))

        crees = 0
        for depart, incident in zip(departs, INCIDENTS):
            if depart + len(incident[1]) < nombre:
                self.creer_incident(debut + depart * PAS, *incident[1:])
                crees += 1
        self.stdout.write(self.style.SUCCESS(f"Créé : {nombre} mesures et {crees} incidents simulés."))

    def temperature_normale(self, n):
        """Autour de 5 °C, avec une petite variation jour / nuit."""
        return round(5 + 0.7 * math.sin(2 * math.pi * n / 72) + self.hasard.uniform(-0.5, 0.5), 1)

    def creer_mesure(self, date, temp):
        hum = round(50 + self.hasard.uniform(-6, 6))
        mesure = Dht11.objects.create(temp=temp, hum=hum, simulee=True)
        Dht11.objects.filter(pk=mesure.pk).update(dt=date)   # dt est rempli tout seul à la création

    def creer_incident(self, debut, temps, commentaire, raison):
        """Même journal qu'un vrai incident (voir incidents.py), sans envoyer d'alerte."""
        fin = debut + len(temps) * PAS
        niveau_max = max(n for n, seuil in settings.ESCALADE.items() if len(temps) >= seuil)
        incident = Incident.objects.create(
            simule=True, debut=debut, fin=fin, compteur=len(temps), niveau_atteint=niveau_max,
            statut=Incident.CLOTURE if raison else Incident.RESOLU,
            cloture_le=fin + timedelta(hours=2) if raison else None,
            temp_max=max(temps), temp_min=min(temps),
            seuil_min=self.seuil.valeur_min, seuil_max=self.seuil.valeur_max,
        )

        def noter(date, type, message, **infos):
            Evenement.objects.create(incident=incident, date=date, type=type, message=message, **infos)

        plage = f"{self.seuil.valeur_min} à {self.seuil.valeur_max} °C"
        noter(debut, Evenement.OUVERTURE, f"Incident ouvert : {temps[0]} °C (plage autorisée {plage})",
              valeur=temps[0])

        for i, temp in enumerate(temps, start=1):
            date = debut + (i - 1) * PAS
            noter(date, Evenement.MESURE, f"Mesure hors limites n°{i} : {temp} °C", valeur=temp)
            for niveau, a_partir_de in settings.ESCALADE.items():
                operateur = self.operateurs.get(niveau)
                if niveau > 1 and i == a_partir_de:
                    noter(date, Evenement.ESCALADE,
                          f"Escalade : l'Opérateur {niveau} est maintenant alerté ({i} mesures hors limites de suite)")
                if operateur and i >= a_partir_de:
                    noter(date, Evenement.ALERTE, f"Alerte pour {operateur} : simulée, non envoyée",
                          operateur=operateur)
                # Chaque opérateur accuse réception 6 à 12 min après sa 1re alerte
                if operateur and i == a_partir_de:
                    vu = date + timedelta(minutes=self.hasard.randint(6, 12))
                    noter(vu, Evenement.ACCUSE, f"{operateur} a accusé réception de l'incident",
                          auteur=operateur.user, operateur=operateur)
                    if niveau == niveau_max:
                        noter(vu + timedelta(minutes=4), Evenement.COMMENTAIRE, commentaire,
                              auteur=operateur.user, operateur=operateur)

        noter(fin, Evenement.RESOLUTION,
              f"Température revenue dans la plage {plage}. Incident résolu après {incident.duree_texte}.")
        if raison:
            auteur = self.admin.username if self.admin else "admin"
            noter(incident.cloture_le, Evenement.CLOTURE, f"Incident clôturé par {auteur} : {raison}",
                  auteur=self.admin)
