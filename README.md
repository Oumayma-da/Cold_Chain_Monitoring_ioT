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
pip install -r requirements-ml.txt
python manage.py migrate
python manage.py entrainer_modele
python manage.py test DHT
python manage.py demo_prediction    # facultatif : écrit 16 mesures de test
```
- Random Forest du TP, 9 entrées, limites 2 et 8 °C.
- `/api/post` attend en plus : `temp_ambiante`, `porte`, `compresseur`, `courant`.
- Une mesure par minute est nécessaire (retards de 5, 10 et 15 minutes).
- La prédiction ne remplace jamais la surveillance des mesures réelles.
