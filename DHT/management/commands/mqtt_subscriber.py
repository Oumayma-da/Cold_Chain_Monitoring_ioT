"""
Reçoit les mesures de l'ESP8266 par MQTT (à laisser tourner à côté du site).

    python manage.py mqtt_subscriber

Message attendu : {"temperature": 5.2, "humidity": 45}
Réglages (broker, topic, mot de passe) : bloc MQTT de settings.py + fichier .env
"""
import json
import logging

import paho.mqtt.client as mqtt
from django.conf import settings
from django.core.management.base import BaseCommand

from DHT.incidents import traiter_mesure
from DHT.serializers import DHT11serialize

logger = logging.getLogger(__name__)

# Nom dans le message de l'ESP -> champ de la base
CHAMPS = {'temperature': 'temp', 'humidity': 'hum'}
# Variables de la prédiction : facultatives, même nom dans le message et dans la base
FACULTATIFS = ['temp_ambiante', 'porte', 'compresseur', 'courant']


def enregistrer_message(texte):
    """Vérifie le message, enregistre la mesure, puis gère l'incident. Renvoie la mesure."""
    # parse_constant : refuse NaN (le DHT11 l'envoie quand la lecture échoue)
    def refuser(valeur):
        raise ValueError(f"valeur {valeur} refusée")

    data = json.loads(texte, parse_constant=refuser)
    if not isinstance(data, dict):
        raise ValueError("le message doit être un objet JSON")

    valeurs = {champ: float(data[nom]) for nom, champ in CHAMPS.items()}
    valeurs.update({nom: data[nom] for nom in FACULTATIFS if nom in data})

    serializer = DHT11serialize(data=valeurs)
    serializer.is_valid(raise_exception=True)
    mesure = serializer.save()

    # Même traitement que /api/post : incident, compteur, escalade, alertes
    # (si ça plante, la mesure reste enregistrée)
    try:
        traiter_mesure(mesure)
    except Exception:
        logger.exception("Erreur pendant le traitement de l'incident")
    return mesure


class Command(BaseCommand):
    help = "Reçoit les mesures du capteur DHT11 via MQTT"

    def handle(self, *args, **options):
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="django_subscriber")
        if settings.MQTT_USER:
            client.username_pw_set(settings.MQTT_USER, settings.MQTT_PASSWORD)

        client.on_connect = self.on_connect
        client.on_disconnect = self.on_disconnect
        client.on_message = self.on_message

        self.stdout.write(f"Connexion au broker {settings.MQTT_BROKER}:{settings.MQTT_PORT}...")
        client.connect_async(settings.MQTT_BROKER, settings.MQTT_PORT, 60)
        try:
            # Se reconnecte tout seul si le broker est arrêté ou redémarre
            client.loop_forever(retry_first_connection=True)
        except KeyboardInterrupt:
            self.stdout.write("Arrêt.")

    def on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            self.stdout.write(self.style.ERROR(f"Connexion refusée : {reason_code}"))
            return
        client.subscribe(settings.MQTT_TOPIC, qos=1)
        self.stdout.write(self.style.SUCCESS(f"Connecté. En attente de mesures sur {settings.MQTT_TOPIC}"))

    def on_disconnect(self, client, userdata, flags, reason_code, properties):
        self.stdout.write(self.style.WARNING(f"Déconnecté du broker : {reason_code}"))

    def on_message(self, client, userdata, message):
        if message.retain:   # vieux message gardé par le broker : déjà enregistré
            return
        try:
            mesure = enregistrer_message(message.payload)
            self.stdout.write(self.style.SUCCESS(f"Mesure enregistrée : {mesure.temp} °C | {mesure.hum} %"))
        except Exception as erreur:   # un mauvais message ne doit pas arrêter l'écoute
            self.stdout.write(self.style.ERROR(f"Message ignoré : {erreur!r}"))
