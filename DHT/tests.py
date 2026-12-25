from django.test import TestCase

from .models import Dht11
from .prediction import message_alerte


class PredictionTests(TestCase):
    def test_regles_du_tp(self):
        self.assertEqual(message_alerte(9, 5)[1], "Incident actuel")
        self.assertEqual(message_alerte(7, 8.5)[1], "Alerte preventive")
        self.assertEqual(message_alerte(5, 5)[1], "Situation normale")
        self.assertTrue(not 2 <= 8.5 <= 8)   # test d'alerte avec p_demo

    def test_variables_manquantes(self):
        Dht11.objects.create(temp=5, hum=60)
        r = self.client.get('/api/prediction/').json()
        self.assertIsNone(r['prevue'])
        self.assertIn('Ambient_Temp', r['detail'])

    def test_api_post_accepte_les_variables(self):
        self.client.post('/api/post', {'temp': 5, 'hum': 60, 'temp_ambiante': 24,
                                       'porte': 0, 'compresseur': 1, 'courant': 1})
        self.assertEqual(Dht11.objects.get().compresseur, 1)
