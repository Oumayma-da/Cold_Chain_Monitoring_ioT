"""
Alerte qui SONNE sur le téléphone de l'opérateur (application gratuite ntfy).

    Rien                          -> ça sonne, relance chaque minute
    « J'ai vu »                   -> pause de 10 min, le temps de vérifier le frigo
    Toujours pas de commentaire   -> ça sonne à nouveau
    Commentaire                   -> arrêt définitif pour cet opérateur, sur cet incident
    Température normale / clôture -> arrêt pour tout le monde

Durées : bloc SONNERIE de settings.py.
Relances : python manage.py relancer_alertes (tourne en continu, à côté du site).
"""
from datetime import timedelta

import requests
from django.conf import settings
from django.core import signing
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from .models import Evenement, Incident, Operateur


# ---------------------------------------------------------
# Règle : faut-il faire sonner cet opérateur ?
# ---------------------------------------------------------
def doit_sonner(incident, operateur):
    if incident.simule or incident.statut != Incident.OUVERT:
        return False
    evenements = incident.evenements.filter(operateur=operateur)
    alerte = evenements.filter(type=Evenement.ALERTE).first()
    if alerte is None:
        return True   # c'est sa toute première alerte
    if evenements.filter(type=Evenement.COMMENTAIRE, date__gte=alerte.date).exists():
        return False  # il a agi
    accuse = evenements.filter(type=Evenement.ACCUSE).last()
    pause = timedelta(minutes=settings.SONNERIE_PAUSE_MINUTES)
    return accuse is None or timezone.now() >= accuse.date + pause


# ---------------------------------------------------------
# Envois à ntfy
# ---------------------------------------------------------
def numero_sonnerie(incident):
    """Même numéro à chaque relance : la notification est remplacée, pas empilée."""
    return f"incident-{incident.pk}"


def publier(operateur, **contenu):
    reponse = requests.post(settings.NTFY_SERVEUR, json={'topic': operateur.sujet_ntfy, **contenu}, timeout=5)
    reponse.raise_for_status()


def faire_sonner(operateur, titre, incident):
    """Envoie l'alerte la plus forte. Toucher la notification ouvre l'incident."""
    site = settings.SITE_URL.rstrip('/')
    contenu = {
        'title': titre,
        'priority': 5,   # 5 = priorité maximale, la seule qui sonne en continu
        'tags': ['rotating_light'],
        'click': site + reverse('incident_detail', args=[incident.pk]),
        'sequence_id': numero_sonnerie(incident),
    }
    if incident.evenements.filter(operateur=operateur, type=Evenement.ACCUSE).exists():
        contenu['message'] = "Tu as vu l'alerte, mais rien n'est écrit. Touche ici et note ce que tu as fait."
    else:
        contenu['message'] = ("Vérifie le frigo. « J'ai vu » = pause de "
                              f"{settings.SONNERIE_PAUSE_MINUTES} min. Ensuite, touche ici et écris un commentaire.")
        contenu['actions'] = [{
            'action': 'http', 'label': "J'ai vu", 'method': 'POST', 'clear': True,
            'url': site + reverse('alerte_vue', args=[creer_jeton(incident, operateur)]),
        }]
    publier(operateur, **contenu)
    Operateur.objects.filter(pk=operateur.pk).update(derniere_sonnerie=timezone.now())


def arreter_sonnerie(incident, operateurs=None):
    """Coupe la sonnerie en cours sur le téléphone (de ces opérateurs, ou de tous)."""
    if not sonnerie_active():
        return
    if operateurs is None:
        operateurs = Operateur.objects.exclude(sujet_ntfy='')
    for operateur in operateurs:
        if operateur.sujet_ntfy:
            url = f"{settings.NTFY_SERVEUR}/{operateur.sujet_ntfy}/{numero_sonnerie(incident)}/clear"
            try:
                requests.put(url, timeout=5)
            except requests.RequestException:
                pass   # pas grave : il n'y aura plus de relance de toute façon


def sonnerie_active():
    return settings.NOTIFICATIONS_ACTIVES and 'mobile' in settings.CANAUX_NOTIFICATION


# ---------------------------------------------------------
# Bouton « J'ai vu » : lien signé, valable pour UN opérateur et UN incident
# ---------------------------------------------------------
def creer_jeton(incident, operateur):
    return signing.dumps([incident.pk, operateur.pk], salt='alerte-vue')


def lire_jeton(jeton):
    """Renvoie (incident_id, operateur_id), ou lève signing.BadSignature si le lien est faux ou trop vieux."""
    return signing.loads(jeton, salt='alerte-vue', max_age=timedelta(days=2))


def enregistrer_accuse(incident, operateur):
    """Un seul accusé par opérateur et par incident (site ou bouton du téléphone)."""
    if incident.evenements.filter(type=Evenement.ACCUSE, operateur=operateur).exists():
        return False
    Evenement.objects.create(
        incident=incident, type=Evenement.ACCUSE, auteur=operateur.user, operateur=operateur,
        message=f"{operateur} a accusé réception de l'incident",
    )
    return True


# ---------------------------------------------------------
# Relances (appelé toutes les 10 secondes par relancer_alertes)
# ---------------------------------------------------------
def relancer():
    """Fait re-sonner les opérateurs déjà alertés qui n'ont pas réagi. Renvoie les lignes à afficher."""
    incident = Incident.objects.filter(statut=Incident.OUVERT, simule=False).order_by('-debut').first()
    if incident is None or not sonnerie_active():
        return []

    mesure = incident.evenements.filter(type=Evenement.MESURE).last()
    titre = f"[ALERTE] Incident #{incident.pk} — {mesure.valeur} °C" if mesure else f"[ALERTE] Incident #{incident.pk}"
    maintenant = timezone.now()
    lignes = []
    for operateur in Operateur.objects.exclude(sujet_ntfy='').select_related('user'):
        alerte = incident.evenements.filter(type=Evenement.ALERTE, operateur=operateur).first()
        if alerte is None or not doit_sonner(incident, operateur):
            continue

        # Chaque minute au début, puis moins souvent (ntfy gratuit : 250 messages par jour)
        debut = timedelta(minutes=settings.SONNERIE_RAPIDE_MINUTES)
        delai = (settings.SONNERIE_RELANCE_MINUTES if maintenant - alerte.date < debut
                 else settings.SONNERIE_RELANCE_LENTE_MINUTES)

        # Réservation en une seule requête : pas de doublon si la commande tourne deux fois
        reserve = Operateur.objects.filter(
            Q(derniere_sonnerie=None) | Q(derniere_sonnerie__lte=maintenant - timedelta(minutes=delai)),
            pk=operateur.pk,
        ).update(derniere_sonnerie=maintenant)
        if not reserve:
            continue
        try:
            faire_sonner(operateur, titre, incident)
            lignes.append(f"Relance envoyée à {operateur} (incident #{incident.pk})")
        except requests.RequestException as erreur:
            lignes.append(f"Relance ÉCHOUÉE pour {operateur} : {erreur.__class__.__name__}")
    return lignes
