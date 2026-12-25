from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings

from .management.commands.mqtt_subscriber import enregistrer_message
from .models import Dht11, Incident
from .prediction import message_alerte


class PredictionTests(TestCase):
    def test_regles_du_tp(self):
        self.assertEqual(message_alerte(9, 5)[1], "Incident actuel")
        self.assertEqual(message_alerte(7, 8.5)[1], "Alerte préventive")
        self.assertEqual(message_alerte(5, 5)[1], "Situation normale")
        self.assertTrue(not 2 <= 8.5 <= 8)   # test d'alerte avec p_demo

    def test_variables_manquantes(self):
        Dht11.objects.create(temp=5, hum=60)
        r = self.client.get('/api/prediction/').json()
        self.assertIsNone(r['prevue'])
        self.assertIn('température ambiante', r['detail'])

    def test_api_post_accepte_les_variables(self):
        self.client.post('/api/post', {'temp': 5, 'hum': 60, 'temp_ambiante': 24,
                                       'porte': 0, 'compresseur': 1, 'courant': 1})
        self.assertEqual(Dht11.objects.get().compresseur, 1)


class MqttTests(TestCase):
    """Le message de l'ESP est enregistré ET ouvre / ferme l'incident."""

    @override_settings(NOTIFICATIONS_ACTIVES=False)
    def test_mesure_mqtt_ouvre_puis_ferme_un_incident(self):
        enregistrer_message('{"temperature": 11, "humidity": 50}')
        self.assertEqual(Incident.objects.get().statut, Incident.OUVERT)
        enregistrer_message('{"temperature": 5, "humidity": 50}')
        self.assertEqual(Incident.objects.get().statut, Incident.RESOLU)
        self.assertEqual(Dht11.objects.count(), 2)

    def test_messages_invalides_refuses(self):
        for texte in ('bonjour', '[1]', '{"temperature": 5}', '{"temperature": NaN, "humidity": 50}'):
            with self.assertRaises(Exception):
                enregistrer_message(texte)
        self.assertEqual(Dht11.objects.count(), 0)


class DemoTests(TestCase):
    def test_remplir_puis_effacer_garde_les_vraies_mesures(self):
        call_command('creer_operateurs', stdout=StringIO())
        reelle = Dht11.objects.create(temp=17, hum=44)
        call_command('remplir_demo', stdout=StringIO())
        call_command('remplir_demo', stdout=StringIO())   # relancer ne crée pas de doublons
        self.assertEqual(Incident.objects.filter(simule=True).count(), 4)
        self.assertGreater(Dht11.objects.filter(simulee=True).count(), 900)
        self.assertEqual(Dht11.objects.latest('dt'), reelle)
        call_command('remplir_demo', '--effacer', stdout=StringIO())
        self.assertEqual(list(Dht11.objects.all()), [reelle])
        self.assertFalse(Incident.objects.exists())
