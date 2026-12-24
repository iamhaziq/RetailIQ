import csv

import numpy as np
import pytest
from fastapi.testclient import TestClient

import generate
from app.main import app
from app.services import importer


@pytest.fixture(scope="module")
def sample(tmp_path_factory):
    path = tmp_path_factory.mktemp("data") / "sample.csv"
    generate.generate(path)
    return path


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


def upload(client, content: bytes):
    return client.post("/api/import", files={"file": ("sales.csv", content, "text/csv")})


def test_import_then_read_back(client, sample):
    result = upload(client, sample.read_bytes())
    assert result.status_code == 200, result.text
    assert result.json() == {"rows": 73100, "products": 20, "warnings": []}

    assert client.get("/api/summary").json() == {
        "rows": 73100, "products": 20, "stores": 5,
        "first_date": "2022-01-01", "last_date": "2024-01-01",
    }
    assert len(client.get("/api/products").json()) == 20


def test_bad_files_are_rejected_and_keep_existing_data(client, sample):
    lines = sample.read_text().splitlines()
    upload(client, "\n".join(lines[:101]).encode())

    negative = lines[1].split(",")
    negative[9] = "-5"  # Price
    for bad in [
        b"Date,Price\n2022-01-01,5\n",                      # missing columns
        "\n".join([lines[0], ",".join(negative)]).encode(),  # negative price
        "\n".join([lines[0], lines[1], lines[1]]).encode(),  # duplicate row
        lines[0].encode(),                                   # no rows
    ]:
        assert upload(client, bad).status_code == 422
    assert client.get("/api/summary").json()["rows"] == 100


def test_known_elasticity_can_be_recovered(sample):
    """The point of the sample data: the price effect we put in comes back out."""
    rows = list(csv.DictReader(sample.open()))
    for category, (truth, _, _) in generate.CATEGORIES.items():
        picked = [
            r for r in rows
            if r["Category"] == category and r["Holiday/Promotion"] == "0"
            and 0 < int(r["Units Sold"]) < int(r["Inventory Level"])
        ]
        # log(units) on log(price), with one intercept per store and product.
        groups = sorted({(r["Store ID"], r["Product ID"]) for r in picked})
        index = np.array([groups.index((r["Store ID"], r["Product ID"])) for r in picked])
        x = np.log([float(r["Price"]) for r in picked])
        y = np.log([int(r["Units Sold"]) for r in picked])
        for g in range(len(groups)):
            x[index == g] -= x[index == g].mean()
            y[index == g] -= y[index == g].mean()
        assert (x @ y) / (x @ x) == pytest.approx(truth, abs=0.15), category


def test_unit_cost_is_used_when_given(client, sample):
    upload(client, sample.read_bytes())
    costs = {r["Product ID"]: float(r["Unit Cost"]) for r in csv.DictReader(sample.open())}
    for p in client.get("/api/products").json():
        assert p["unit_cost"] == pytest.approx(costs[p["product_id"]])


def test_non_utf8_file():
    with pytest.raises(importer.CSVError):
        importer.parse(b"\xff\xfe\x00")
