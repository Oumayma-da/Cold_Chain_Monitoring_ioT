# Cold Chain Monitoring IoT

Surveillance de la température et de l'humidité avec un capteur DHT11 et Django.

## Fonctionnalités
- Tableau de bord temps réel (cartes Température / Humidité, état du capteur, bandeau incident en cours)
- Graphiques avec filtres (1h, 24h, 7j, 30j, tout, dates personnalisées), statistiques et **export CSV**
- Admin : insertion de mesures de test
- Admin : seuils min / max modifiables (frigo catalyseurs : 2 à 8 °C)
- **Incidents** : ouverture automatique hors limites, compteur, escalade Opérateur 1 → 2 → 3,
  accusé de réception, discussion, journal chronologique, résolution automatique, clôture et **fiche PDF** (admin)
- Notifications Gmail + Telegram envoyées à chaque opérateur selon l'escalade (contacts dans Admin > Opérateurs, secrets dans `.env`)

## Installation
```bash
python -m venv venv
venv\Scripts\activate          # Windows
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py creer_operateurs      # op1, op2, op3 (mot de passe : operateur123)
python manage.py tester_notifications  # vérifie Gmail + Telegram
python manage.py entrainer_modele      # crée le modèle de prédiction
python manage.py runserver 0.0.0.0:8000
```
Gestion des incidents : escalade automatique vers les opérateurs 1, 2 et 3.
## Pages
| URL | Rôle |
|---|---|
| `/dashboard/` | Tableau de bord |
| `/graphique/temp/` et `/graphique/hum/` | Graphiques |
| `/test/inserer/` | Insérer une mesure de test (admin) |
| `/parametres/seuils/` | Modifier les seuils (admin) |
| `/incidents/` | Liste des incidents (connexion requise) |
| `/incidents/<id>/` | Détail : accusés, discussion, journal, clôture |
| `/connexion/` | Connexion opérateurs / admin |
| `/export/mesures.csv` | Export CSV des mesures |
| `/api/post` | Réception des mesures de l'ESP |

## Prédiction du TP Cold Chain (+15 min)
```bash
python manage.py migrate
python manage.py entrainer_modele
python manage.py test DHT
python manage.py demo_prediction    # facultatif : 16 mesures simulées
```
- Random Forest du TP, 9 entrées, limites 2 et 8 °C.
- `/api/post` et le message MQTT acceptent en plus : `temp_ambiante`, `porte`, `compresseur`, `courant`.
- Une mesure par minute est nécessaire (retards de 5, 10 et 15 minutes).
- La prédiction ne remplace jamais la surveillance des mesures réelles.
- Sans ces 4 variables (un DHT11 seul ne les mesure pas), le tableau de bord affiche « Indisponible » avec la raison.

## Capteur en MQTT
```
DHT11 → ESP8266 → Mosquitto (topic sensors/esp8266-001/dht11) → mqtt_subscriber → base + incidents → site
```
```bash
python manage.py mqtt_subscriber              # terminal 2 : à laisser tourner à côté du site
```
Message : `{"temperature": 5.2, "humidity": 45}`. Programme de la carte : `esp8266/capteur_mqtt/`.

## Alerte qui sonne (application ntfy)
| L'opérateur... | Le téléphone... |
|---|---|
| ne fait rien | sonne, avec une relance chaque minute (toutes les 10 min après 30 min) |
| appuie sur « J'ai vu » | s'arrête 10 min, puis sonne à nouveau |
| écrit un commentaire | s'arrête pour cet incident |

Installation : application ntfy, un sujet secret par opérateur (Admin > Opérateurs), puis
```bash
python manage.py tester_notifications    # envoie un test à chaque opérateur
python manage.py relancer_alertes        # à laisser tourner à côté du site
```

## Démo (données simulées)
```bash
python manage.py remplir_demo             # 14 jours de mesures + 4 incidents, sans envoyer d'alerte
python manage.py demo_prediction          # alerte préventive (--normal : situation normale)
python manage.py remplir_demo --effacer   # supprime tout ce qui est simulé, garde les vraies mesures
```

## Où modifier quoi ?
| Je veux changer… | Je vais dans… |
|---|---|
| Les tables de la base | `DHT/models.py`, puis `makemigrations` et `migrate` |
| Les adresses (URL) | `DHT/urls.py` |
| Le contenu d'une page (données) | `DHT/views.py` |
| L'apparence d'une page | `DHT/templates/DHT/` (`base.html` = menu et couleurs) |
| Les données JSON, l'export CSV | `DHT/api.py` |
| Les seuils min / max | Page **Seuils** du site (valeurs par défaut : `SEUILS` dans `projet/settings.py`) |
| Quand Op1, Op2, Op3 sont alertés | `ESCALADE` dans `projet/settings.py` |
| Les règles d'incident, le texte des alertes | `DHT/incidents.py` |
| L'envoi Gmail / Telegram | `DHT/notifications.py` |
| La fiche PDF | `DHT/pdf.py` |
| Les formulaires | `DHT/forms.py` |
| L'interface admin | `DHT/admin.py` |
| La réception MQTT | `DHT/management/commands/mqtt_subscriber.py` |
| Le broker, le topic | Bloc MQTT de `projet/settings.py` + `.env` |
| La prédiction (calcul, messages) | `DHT/prediction.py` |
| L'entraînement du modèle | `DHT/management/commands/entrainer_modele.py` + `DHT/ml/cold_chain.csv` |
| La broche, le Wi-Fi, l'intervalle d'envoi | `esp8266/capteur_mqtt/` |
| Les mots de passe | `.env` (jamais sur GitHub) |
| Les données de la démo | `DHT/management/commands/remplir_demo.py` |
| La sonnerie (règles) | `DHT/sonnerie.py`, durées dans `projet/settings.py` |
