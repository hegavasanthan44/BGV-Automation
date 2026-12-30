from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from backend.database import engine, Base
from backend.models import db_models, candidate_models
from backend.routes import recruiter, candidate
from backend.routes import review, hr_comparison
from backend.routes import workflow
from backend.routes import email as email_routes
from backend.routes import vendor
from backend.routes import agent
from backend.routes import monitoring

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    from backend.utils.company_policy_service import seed_profiles
    seed_profiles(engine)
    try:
        yield
    finally:
        engine.dispose()


app = FastAPI(
    title="Multi-Company BGV Automation Agent",
    description="AI-powered Employee Background Verification",
    version="2.0.0",
    lifespan=lifespan
)

app.include_router(recruiter.router)
app.include_router(candidate.router)
app.include_router(review.router)
app.include_router(hr_comparison.router)
app.include_router(workflow.router)
app.include_router(email_routes.router)
app.include_router(vendor.router)
app.include_router(agent.router)
app.include_router(monitoring.router)


@app.get("/")
def home():
    return {"project": "Multi-Company BGV Automation Agent",
            "vendor": "Assigned by company policy", "status": "Running"}


@app.get("/health")
def health_check():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"backend": "Healthy", "database": "Connected", "status": "Running"}
    except SQLAlchemyError:
        raise HTTPException(503, "Database connection failed")

# PHASE9_SECURITY_INSTALL
from backend.security_install import install_security
install_security(app)

from backend.routes import closure
app.include_router(closure.router)
# PHASE10_INTEGRATION

from backend.routes import correction
app.include_router(correction.router)
# PHASE11_INTEGRATION

from backend.routes import company
app.include_router(company.router)
# PHASE12_INTEGRATION

from backend.routes import case_workspace
app.include_router(case_workspace.router)
# PHASE19_INTEGRATION

from backend.routes import original_vendor
app.include_router(original_vendor.router)
