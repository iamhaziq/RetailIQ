from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI

from .db import Base, engine
from .routes import assistant, auth, data, forecast, news, pricing
from .services.auth import current_user


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="RetailIQ", lifespan=lifespan)
app.include_router(auth.router)
# Everything else needs a signed-in user; changes need a suitable role as well.
for module in (data, forecast, pricing, news, assistant):
    app.include_router(module.router, dependencies=[Depends(current_user)])
