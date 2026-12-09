from datetime import date, timedelta
import time
from flask import Blueprint, jsonify, request
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

from database import get_db_cursor
from core.pharmacy_context import get_current_pharmacy

forecast_bp = Blueprint("forecast_bp", __name__)

# Cache mémoire isolé par base pharmacie (TTL = 5 minutes)
_FORECAST_CACHE: dict[str, dict] = {}
CACHE_TTL_SECONDS = 300


def get_sales_history():
    sql = """
        SELECT
            DATE(date_vente) AS jour,
            COALESCE(SUM(montant_total), 0) AS chiffre_affaires,
            COUNT(*) AS nb_ventes
        FROM ventes
        WHERE annule = '0'
        GROUP BY DATE(date_vente)
        ORDER BY jour;
    """

    with get_db_cursor() as (cursor, conn):
        cursor.execute(sql)
        rows = cursor.fetchall()

    return rows


def _build_features(dates: pd.Series, origin_date: pd.Timestamp) -> pd.DataFrame:
    """Features calendaires propres : tendance en jours réels, one-hot jour de semaine, sin/cos mois."""
    day_index = (dates - origin_date).dt.days.astype(float)
    dow = dates.dt.dayofweek
    month = dates.dt.month

    feats = pd.DataFrame({
        "day_index": day_index,
        "month_sin": np.sin(2 * np.pi * month / 12.0),
        "month_cos": np.cos(2 * np.pi * month / 12.0),
    })
    for d in range(7):
        feats[f"dow_{d}"] = (dow == d).astype(float)
    return feats


@forecast_bp.route("/sales", methods=["GET"])
def forecast_sales():
    try:
        ph = get_current_pharmacy()
        cache_key = (ph.get("database_name") if ph else None) or "default"
        cached = _FORECAST_CACHE.get(cache_key)
        force_refresh = request.args.get("refresh") in ("1", "true", "yes")
        now_ts = time.time()
        if (
            not force_refresh
            and cached is not None
            and cached.get("payload") is not None
            and (now_ts - cached.get("ts", 0.0)) < CACHE_TTL_SECONDS
        ):
            return jsonify(cached["payload"])

        rows = get_sales_history()

        if len(rows) < 14:
            return jsonify({
                "success": False,
                "error": "Pas assez de données pour faire une prévision fiable (minimum 14 jours de ventes)."
            }), 400

        df = pd.DataFrame(rows)
        df["jour"] = pd.to_datetime(df["jour"])
        df["chiffre_affaires"] = df["chiffre_affaires"].astype(float)
        df["nb_ventes"] = df["nb_ventes"].astype(float)

        # Réindexation sur un calendrier continu (les jours sans vente = 0)
        first_day = df["jour"].min()
        last_day = df["jour"].max()
        full_range = pd.date_range(start=first_day, end=last_day, freq="D")
        df = (
            df.set_index("jour")
            .reindex(full_range, fill_value=0.0)
            .rename_axis("jour")
            .reset_index()
        )

        # Limiter la fenêtre d'entraînement aux 365 derniers jours si historique très long
        if len(df) > 365:
            df = df.iloc[-365:].reset_index(drop=True)
            first_day = df["jour"].min()

        X = _build_features(df["jour"], first_day)
        y_ca = df["chiffre_affaires"]
        y_nb = df["nb_ventes"]

        model_ca = Ridge(alpha=1.0)
        model_nb = Ridge(alpha=1.0)
        model_ca.fit(X, y_ca)
        model_nb.fit(X, y_nb)

        # Ancrage sur aujourd'hui (ou last_day si la base contient des dates futures en test)
        anchor_day = max(pd.Timestamp(date.today()), last_day)
        future_dates = pd.Series([anchor_day + timedelta(days=i) for i in range(1, 31)])
        X_future = _build_features(future_dates, first_day)

        future_df = pd.DataFrame({"date": future_dates})
        future_df["ca_prevu"] = np.clip(model_ca.predict(X_future), 0, None).round(2)
        future_df["ventes_prevues"] = np.clip(model_nb.predict(X_future), 0, None).round(0)

        demain = future_df.iloc[0]
        semaine = future_df.iloc[:7]
        mois = future_df.iloc[:30]

        payload = {
            "success": True,
            "last_history_date": str(last_day.date()),
            "anchor_date": str(anchor_day.date()),
            "demain": {
                "date": str(demain["date"].date()),
                "ca_prevu": float(demain["ca_prevu"]),
                "ventes_prevues": int(demain["ventes_prevues"])
            },
            "semaine_prochaine": {
                "date_debut": str(semaine.iloc[0]["date"].date()),
                "date_fin": str(semaine.iloc[-1]["date"].date()),
                "ca_prevu": round(float(semaine["ca_prevu"].sum()), 2),
                "ventes_prevues": int(semaine["ventes_prevues"].sum())
            },
            "mois_prochain": {
                "date_debut": str(mois.iloc[0]["date"].date()),
                "date_fin": str(mois.iloc[-1]["date"].date()),
                "ca_prevu": round(float(mois["ca_prevu"].sum()), 2),
                "ventes_prevues": int(mois["ventes_prevues"].sum())
            },
            "daily_forecast": [
                {
                    "date": str(row["date"].date()),
                    "ca_prevu": float(row["ca_prevu"]),
                    "ventes_prevues": int(row["ventes_prevues"])
                }
                for _, row in future_df.iterrows()
            ]
        }

        _FORECAST_CACHE[cache_key] = {"ts": now_ts, "payload": payload}
        return jsonify(payload)

    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500