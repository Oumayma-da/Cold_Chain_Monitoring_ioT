from datetime import timedelta
from io import StringIO
from unittest.mock import patch

import requests
from django.core.management import call_command
from django.db.models import F
from django.test import TestCase, override_settings

from .management.commands.mqtt_subscriber import enregistrer_message
from .models import Dht11, Evenement, Incident, Operateur
from .prediction import message_alerte
from .sonnerie import relancer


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


@override_settings(NOTIFICATIONS_ACTIVES=True, CANAUX_NOTIFICATION=['mobile'])
@patch('DHT.sonnerie.requests')
class SonnerieTests(TestCase):
    """ntfy est remplacé par un faux : aucun vrai message n'est envoyé."""

    def setUp(self):
        call_command('creer_operateurs', stdout=StringIO())
        Operateur.objects.filter(niveau=1).update(sujet_ntfy='sujet-secret-operateur-1')

    def preparer(self, faux):
        faux.RequestException = requests.RequestException
        enregistrer_message('{"temperature": 11, "humidity": 50}')
        self.op = Operateur.objects.get(niveau=1)
        self.incident = Incident.objects.get()

    def avancer(self, minutes):
        """Fait comme si `minutes` minutes étaient passées."""
        recul = timedelta(minutes=minutes)
        Evenement.objects.update(date=F('date') - recul)
        Operateur.objects.filter(derniere_sonnerie__isnull=False).update(
            derniere_sonnerie=F('derniere_sonnerie') - recul)

    def test_scenario_complet(self, faux):
        self.preparer(faux)
        self.assertEqual(faux.post.call_count, 1)          # 1re alerte
        contenu = faux.post.call_args.kwargs['json']
        self.assertEqual(contenu['priority'], 5)

        self.assertEqual(relancer(), [])                   # trop tôt
        self.avancer(1)
        self.assertEqual(len(relancer()), 1)               # relance
        self.assertEqual(relancer(), [])                   # lancée deux fois : pas de doublon

        lien = '/alerte' + contenu['actions'][0]['url'].split('/alerte')[1]
        self.assertEqual(self.client.get(lien).status_code, 405)
        self.assertEqual(self.client.post(lien).status_code, 200)
        self.client.post(lien)
        self.assertEqual(self.incident.evenements.filter(type=Evenement.ACCUSE).count(), 1)
        self.avancer(9)
        self.assertEqual(relancer(), [])                   # pause de 10 min
        enregistrer_message('{"temperature": 12, "humidity": 50}')
        self.assertEqual(faux.post.call_count, 2)          # même une nouvelle mesure ne sonne pas
        self.avancer(2)
        self.assertEqual(len(relancer()), 1)               # pas de commentaire : ça sonne à nouveau

        self.client.force_login(self.op.user)
        self.client.post(f'/incidents/{self.incident.pk}/', {'action': 'commenter', 'texte': 'Porte refermée'})
        self.assertIn('/clear', faux.put.call_args.args[0])
        self.avancer(60)
        self.assertEqual(relancer(), [])                   # il a agi : terminé
        self.assertEqual(self.incident.evenements.filter(type=Evenement.ALERTE).count(), 2)  # relances pas au journal

    def test_retour_a_la_normale_arrete_tout(self, faux):
        self.preparer(faux)
        enregistrer_message('{"temperature": 5, "humidity": 50}')
        self.assertTrue(faux.put.called)
        self.assertEqual(faux.post.call_args.kwargs['json']['priority'], 3)
        self.avancer(5)
        self.assertEqual(relancer(), [])

    def test_ralentit_apres_30_minutes(self, faux):
        self.preparer(faux)
        self.avancer(31)
        self.assertEqual(len(relancer()), 1)
        self.avancer(5)
        self.assertEqual(relancer(), [])
        self.avancer(5)
        self.assertEqual(len(relancer()), 1)

    def test_simule_ne_sonne_jamais_et_faux_lien_refuse(self, faux):
        self.preparer(faux)
        self.avancer(5)
        Incident.objects.update(simule=True)
        self.assertEqual(relancer(), [])
        self.assertEqual(self.client.post('/alerte/vue/nimporte:quoi/').status_code, 403)
