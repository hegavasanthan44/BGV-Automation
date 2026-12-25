"""Run against local backend with fictional accounts. No real case actions."""
import argparse
import getpass
import requests

BASE="http://127.0.0.1:8000"
def check(method,path,expected,token=None,body=None):
    headers={"Authorization":"Bearer "+token} if token else {}
    r=requests.request(method,BASE+path,headers=headers,json=body,timeout=30,allow_redirects=False)
    if r.status_code not in expected:raise SystemExit(f"FAIL {method} {path}: HTTP {r.status_code}, expected {expected}")
    print("PASS",method,path,r.status_code)
    return r

def main():
    p=argparse.ArgumentParser();p.add_argument("--role",choices=["admin","recruiter","reviewer"],required=True);args=p.parse_args()
    check("GET","/health",{200})
    for path in ("/recruiter/cases","/agent/status","/monitoring/overview","/auth/audit"):
        check("GET",path,{401})
    check("GET","/candidate/portal",{401})
    check("GET","/openapi.json",{403})
    login=check("POST","/auth/login",{200},body={"username":input("Staff username: ").strip(),"password":getpass.getpass("Password: ")})
    data=login.json();token=data["access_token"]
    if data["role"]!=args.role:raise SystemExit("Signed in with a different role.")
    check("GET","/auth/me",{200},token)
    check("GET","/recruiter/cases",{200},token)
    check("GET","/candidate/portal",{401},token)
    check("GET","/auth/audit",{200} if args.role=="admin" else {403},token)
    check("GET","/agent/status",{403} if args.role=="reviewer" else {200},token)
    if args.role=="reviewer":
        check("POST","/recruiter/create-case",{403},token,{})
        check("POST","/agent/control",{403},token,{"enabled":False})
    elif args.role=="recruiter":
        check("POST","/workflow/cases/SECURITY-NONEXISTENT/run",{403},token,{"synthetic_only":False})
    check("POST","/auth/logout",{200},token)
    check("GET","/auth/me",{401},token)
    print("Security smoke checks passed. No candidate changes or emails were requested.")
if __name__=="__main__":main()
