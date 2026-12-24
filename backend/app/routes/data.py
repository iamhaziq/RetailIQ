from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import Product, SalesRecord
from ..services import auth, importer

router = APIRouter(prefix="/api")
MAX_BYTES = 20 * 1024 * 1024


@router.post("/import", dependencies=[Depends(auth.require())])
def import_csv(file: UploadFile, session: Session = Depends(get_session)):
    content = file.file.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise HTTPException(413, "The file is larger than 20 MB.")
    try:
        rows = importer.parse(content)
    except importer.CSVError as error:
        raise HTTPException(422, error.errors)
    return importer.load(session, rows)


@router.get("/summary")
def summary(session: Session = Depends(get_session)):
    rows, first, last, stores = session.execute(
        select(
            func.count(SalesRecord.record_id),
            func.min(SalesRecord.sale_date),
            func.max(SalesRecord.sale_date),
            func.count(SalesRecord.store_id.distinct()),
        )
    ).one()
    products = session.scalar(select(func.count(Product.product_id)))
    return {"rows": rows, "products": products, "stores": stores, "first_date": first, "last_date": last}


@router.get("/products")
def products(session: Session = Depends(get_session)):
    found = session.scalars(select(Product).order_by(Product.product_id))
    return [
        {c.name: getattr(p, c.name) for c in Product.__table__.columns}
        for p in found
    ]
