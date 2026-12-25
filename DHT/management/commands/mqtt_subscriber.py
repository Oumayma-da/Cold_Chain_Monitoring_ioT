
import json
import paho.mqtt.client as mqtt

from django.core.management.base import BaseCommand
from DHT.models import Dht11


BROKER = "127.0.0.1"
PORT = 1883
TOPIC = "sensors/esp8266-001/dht11"


class Command(BaseCommand):
    help = "Recevoir les mesures du capteur DHT11 via MQTT"

    def handle(self, *args, **options):

        client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id="django_subscriber"
        )

        def on_connect(client, userdata, flags, reason_code, properties):
            if reason_code == 0:
                self.stdout.write(
                    self.style.SUCCESS("MQTT connecté avec succès !")
                )
                client.subscribe(TOPIC)
                self.stdout.write(f"Abonné au topic : {TOPIC}")
            else:
                self.stdout.write(
                    self.style.ERROR(f"Connexion échouée : {reason_code}")
                )

        def on_message(client, userdata, message):
            try:
                data = json.loads(message.payload.decode("utf-8"))

                temperature = float(data["temperature"])
                humidity = float(data["humidity"])

                mesure = Dht11.objects.create(
                    temp=temperature,
                    hum=humidity
                )

                self.stdout.write(
                    self.style.SUCCESS(
                        f"Mesure enregistrée : "
                        f"{mesure.temp} °C | {mesure.hum} %"
                    )
                )

            except (ValueError, KeyError, json.JSONDecodeError) as e:
                self.stdout.write(
                    self.style.ERROR(f"Message invalide : {e}")
                )

        client.on_connect = on_connect
        client.on_message = on_message

        self.stdout.write("Connexion au broker MQTT...")

        client.connect(BROKER, PORT, 60)
        client.loop_forever()
