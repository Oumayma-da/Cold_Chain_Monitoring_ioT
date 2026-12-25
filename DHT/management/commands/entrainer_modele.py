from django.core.management.base import BaseCommand

from DHT.prediction import FICHIER_MODELE, features


class Command(BaseCommand):
    help = "Étapes 3 à 8 du TP : prépare les données, entraîne et évalue les modèles."

    def handle(self, *args, **options):
        import joblib
        import pandas as pd
        from sklearn.ensemble import RandomForestRegressor
        from sklearn.linear_model import LinearRegression
        from sklearn.metrics import mean_absolute_error

        df = pd.read_csv(FICHIER_MODELE.parent / 'cold_chain.csv')
        df["Timestamp"] = pd.to_datetime(df["Timestamp"])
        df = df.sort_values("Timestamp").reset_index(drop=True)
        assert df.shape == (43200, 7)
        assert not df.isna().any().any()
        assert df.Timestamp.diff().dropna().eq(pd.Timedelta(minutes=1)).all()

        data = df.copy()
        for k in [5, 10, 15]:
            data[f"Temp_{k}min"] = data.Temperature.shift(k)
        data["Target"] = data.Temperature.shift(-15)
        data = data.dropna().reset_index(drop=True)
        X = data[features]
        y = data["Target"]

        n = int(len(X) * 0.8)
        X_train, y_train = X.iloc[:n-15], y.iloc[:n-15]
        X_test, y_test = X.iloc[n:], y.iloc[n:]
        self.stdout.write(f"{X_train.shape} {X_test.shape}")

        lr = LinearRegression()
        lr.fit(X_train, y_train)
        rf = RandomForestRegressor(n_estimators=30, max_depth=12,
                                   random_state=42, n_jobs=-1)
        rf.fit(X_train, y_train)

        self.stdout.write(f"MAE reference     : {mean_absolute_error(y_test, X_test.Temperature):.3f}")
        self.stdout.write(f"MAE regression    : {mean_absolute_error(y_test, lr.predict(X_test)):.3f}")
        self.stdout.write(f"MAE Random Forest : {mean_absolute_error(y_test, rf.predict(X_test)):.3f}")

        joblib.dump(rf, FICHIER_MODELE)
        self.stdout.write(self.style.SUCCESS(f"Modèle enregistré : {FICHIER_MODELE}"))
