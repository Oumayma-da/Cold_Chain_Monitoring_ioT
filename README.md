# Cold Chain Monitoring IoT

Surveillance de la température et de l'humidité avec un capteur DHT11 et Django.

## Fonctionnalités (étapes faites)
- Tableau de bord temps réel (cartes Température / Humidité, état du capteur)
- Graphiques avec filtres (1h, 24h, 7j, 30j, tout, dates personnalisées) et statistiques
- Admin : insertion de mesures de test
- Admin : seuils modifiables (normal / attention / critique)

## Installation
```bash
python -m venv venv
venv\Scripts\activate          # Windows
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver 0.0.0.0:8000
```

## Pages
| URL | Rôle |
|---|---|
| `/dashboard/` | Tableau de bord |
| `/graphique/temp/` et `/graphique/hum/` | Graphiques |
| `/test/inserer/` | Insérer une mesure de test (admin) |
| `/parametres/seuils/` | Modifier les seuils (admin) |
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
