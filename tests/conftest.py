"""Shared dirty fixtures: mixed dates, broken e-mails, extra spaces, dupes."""

import pandas as pd
import pytest


@pytest.fixture
def dirty_df() -> pd.DataFrame:
    return pd.DataFrame([
        {" ID ": " 1 ", " Nombre ": "  jUAN   perez ", "Correo": " Juan.Perez@Example.COM ", "Fecha Registro": "31/01/2026", "Pais": " Colombia "},
        {" ID ": "2", " Nombre ": "MARIA GOMEZ", "Correo": "maria.gomez@example.com", "Fecha Registro": "2026-02-01", "Pais": "Mexico"},
        {" ID ": "3", " Nombre ": "pedro ruiz", "Correo": "pedro@@example.com", "Fecha Registro": "02/15/2026", "Pais": "Peru"},
        # Exact duplicate of row 1 *after cleaning* (different raw spacing/casing):
        {" ID ": "1", " Nombre ": "juan perez", "Correo": "juan.perez@example.com", "Fecha Registro": "31/01/2026", "Pais": "Colombia"},
        {" ID ": "4", " Nombre ": " ana   maria torres", "Correo": "ana@example", "Fecha Registro": "15-02-2026", "Pais": "Colombia"},
        {" ID ": "5", " Nombre ": "LUIS TORRES", "Correo": "luis.torres@example.com", "Fecha Registro": "February 20, 2026", "Pais": "Chile"},
    ])


@pytest.fixture
def second_csv(tmp_path) -> str:
    path = tmp_path / "dirty_customers_b.csv"
    pd.DataFrame([
        {"ID": "5", "Nombre": "Luis Torres", "Correo": "luis.torres@example.com", "Fecha Registro": "2026-02-20", "Pais": "Chile"},
        {"ID": "6", "Nombre": "sofia   diaz", "Correo": " SOFIA.DIAZ@EXAMPLE.COM", "Fecha Registro": "20/02/2026", "Pais": "Argentina"},
        {"ID": "7", "Nombre": "jorge mendez", "Correo": "jorge.mendez at example.com", "Fecha Registro": "2026/02/21", "Pais": "Colombia"},
        {"ID": "8", "Nombre": "carmen vega", "Correo": "carmen.vega@example.com", "Fecha Registro": "21.02.2026", "Pais": "Espana"},
    ]).to_csv(path, index=False)
    return str(path)


@pytest.fixture
def dirty_folder(tmp_path, dirty_df, second_csv):
    dirty_df.to_csv(tmp_path / "dirty_customers_a.csv", index=False)
    return tmp_path
