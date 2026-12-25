"""TP Cold Chain : prédiction à +15 minutes avec le Random Forest (étape 9)."""
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from .models import Dht11

FICHIER_MODELE = Path(__file__).resolve().parent / 'ml' / 'modele_tp.joblib'

features = ["Temperature", "Humidity", "Ambient_Temp",
            "Door_Status", "Compressor", "Power_Status",
            "Temp_5min", "Temp_10min", "Temp_15min"]

# Colonne du TP -> champ de la base
CHAMPS = {"Temperature": "temp", "Humidity": "hum", "Ambient_Temp": "temp_ambiante",
          "Door_Status": "porte", "Compressor": "compresseur", "Power_Status": "courant"}

# Noms affichés sur le tableau de bord quand une variable manque
NOMS = {"Temperature": "température", "Humidity": "humidité",
        "Ambient_Temp": "température ambiante", "Door_Status": "porte",
        "Compressor": "compresseur", "Power_Status": "courant"}


def texte_manquantes(manquantes):
    """Phrase claire : ce que le capteur ne mesure pas + l'historique absent."""
    phrases = []
    capteurs = [NOMS[nom] for nom in manquantes if nom in NOMS]
    if capteurs:
        phrases.append("Non mesuré par le capteur : " + ", ".join(capteurs) + ".")
    if len(capteurs) < len(manquantes):
        phrases.append("Il faut aussi une mesure par minute pendant 15 minutes.")
    return " ".join(phrases)


def message_alerte(t, p):
    """Règle d'alerte du TP (limites 2 et 8 °C)."""
    if not 2 <= t <= 8:
        return 'incident', "Incident actuel"
    if p is None:
        return 'indisponible', "Prédiction indisponible"
    if not 2 <= p <= 8:
        return 'preventive', "Alerte preventive"
    return 'normal', "Situation normale"


def temperature_passee(instant):
    """Mesure la plus proche de l'instant demandé (à 30 secondes près)."""
    marge = timedelta(seconds=30)
    proches = Dht11.objects.filter(
        temp__isnull=False, dt__range=(instant - marge, instant + marge))
    if not proches:
        return None
    return min(proches, key=lambda m: abs(m.dt - instant)).temp


def predire():
    mesure = (Dht11.objects.filter(temp__isnull=False, dt__isnull=False)
              .order_by('-dt', '-id').first())
    r = {'actuelle': None, 'prevue': None, 'etat': 'indisponible',
         'message': "Prédiction indisponible", 'detail': ''}

    if mesure is None:
        r['detail'] = 'Aucune mesure.'
        return r
    if (timezone.now() - mesure.dt).total_seconds() > settings.CAPTEUR_HORS_LIGNE_SECONDES:
        r['detail'] = 'Capteur hors ligne.'
        return r

    t = r['actuelle'] = mesure.temp
    valeurs = {colonne: getattr(mesure, champ) for colonne, champ in CHAMPS.items()}
    for k in [5, 10, 15]:
        valeurs[f"Temp_{k}min"] = temperature_passee(mesure.dt - timedelta(minutes=k))

    manquantes = [nom for nom in features if valeurs[nom] is None]
    p = None
    if manquantes:
        r['detail'] = texte_manquantes(manquantes)
    elif not FICHIER_MODELE.exists():
        r['detail'] = 'Modèle non entraîné (python manage.py entrainer_modele).'
    else:
        try:
            import joblib
            import pandas as pd

            rf = joblib.load(FICHIER_MODELE)
            p = float(rf.predict(pd.DataFrame([valeurs])[features])[0])
        except Exception as erreur:   # l'alerte sur la mesure réelle doit continuer
            r['detail'] = f'Erreur du modèle : {type(erreur).__name__}'

    r['prevue'] = None if p is None else round(p, 2)
    r['etat'], r['message'] = message_alerte(t, p)
    return r
