"""Install a deny-by-default policy on the existing FastAPI application."""
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse
from backend.routes import auth
from backend.utils.security_policy import policy,bearer
from backend.utils.security_service import authenticate,audit

def response_error(status,detail):
    return JSONResponse({"detail":detail},status_code=status,
        headers={"WWW-Authenticate":"Bearer"} if status==401 else {})

class StaffGuard(BaseHTTPMiddleware):
    async def dispatch(self,request:Request,call_next):
        roles,action=policy(request.method,request.url.path)
        actor=None
        def headers(response):
            response.headers["Cache-Control"]="no-store"
            response.headers["X-Content-Type-Options"]="nosniff"
            response.headers["Referrer-Policy"]="no-referrer"
            response.headers["X-Frame-Options"]="DENY"
            return response
        # Local demonstration only, even if the API is accidentally bound more broadly.
        host=request.headers.get("host","").lower()
        if (not request.client or request.client.host not in ("127.0.0.1","::1")
                or host not in ("127.0.0.1","127.0.0.1:8000","localhost","localhost:8000")):
            return headers(response_error(403,"This prototype accepts local requests only."))
        async def log(outcome,status):
            await run_in_threadpool(audit,action,outcome,status,actor)
        try:
            if roles is None:
                await log("denied",403)
                return headers(response_error(403,"Route not allowed by local security policy."))
            if roles=="public":
                # Login route has specialized transactional audit and throttle.
                return headers(await call_next(request))
            if roles in ("candidate","vendor","correction"):
                token=bearer(request.headers.get("authorization",""))
                if (not token or token.startswith("staff_")
                        or (roles=="vendor" and not token.startswith("vendor_"))
                        or (roles=="correction" and not token.startswith("correction_"))
                        or (roles=="candidate" and token.startswith(("vendor_","correction_")))):
                    await log("denied",401)
                    return headers(response_error(401,"A valid private access link is required."))
                # Phase 2 endpoints perform the actual candidate token/case/expiry checks.
            else:
                actor=await run_in_threadpool(authenticate,bearer(request.headers.get("authorization","")))
                if actor is None:
                    await log("denied",401)
                    return headers(response_error(401,"Staff login required or session expired."))
                if actor["role"] not in roles:
                    await log("denied",403)
                    return headers(response_error(403,"Your staff role cannot perform this action."))
                request.state.staff=actor
            # Record authorized staff requests and candidate attempts (anonymous, never token).
            await log("started",0)
        except Exception:
            return headers(response_error(503,"Security service unavailable. No protected action started."))
        try:
            result=await call_next(request)
        except Exception:
            try:await log("error",500)
            except Exception:pass
            return headers(response_error(500,"Request failed. Inspect local service logs."))
        try:
            await log("finished",result.status_code)
        except Exception:
            # Never replace an already-executed action with an invitation to repeat it.
            result.headers["X-BGV-Audit-Warning"]="result-not-recorded"
        return headers(result)

async def safe_validation(request,exc):
    # Default error objects may include supplied input, including passwords.
    return JSONResponse({"detail":"Invalid or missing request fields."},status_code=422)

def install_security(app):
    if getattr(app.state,"staff_security_installed",False):
        return
    app.include_router(auth.router)
    app.add_exception_handler(RequestValidationError,safe_validation)
    app.add_middleware(StaffGuard)
    app.state.staff_security_installed=True
# PHASE10_INTEGRATION
# PHASE11_INTEGRATION
