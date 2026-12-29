"""One-console launcher for the localhost fictional BGV demonstration.

Starts only this process's children; does not start PostgreSQL, alter .env, enable
automation, change database records or stop unrelated processes.
"""
import argparse
import importlib.util
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time
import http.client
import webbrowser
from dataclasses import dataclass

ROOT=Path(__file__).resolve().parents[1]

@dataclass(frozen=True)
class Service:
    name:str
    module:str
    args:tuple=()
    port:int|None=None

PORTALS=(
    ("recruiter","frontend/app.py",8501),
    ("candidate","frontend/candidate_app.py",8502),
    ("review","frontend/review_app.py",8503),
    ("vendor","frontend/vendor_app.py",8504),
    ("correction","frontend/correction_app.py",8505),
)

def services(with_worker=False):
    result=[Service("backend","uvicorn",("backend.main:app","--host","127.0.0.1","--port","8000"),8000)]
    for name,path,port in PORTALS:
        result.append(Service(name,"streamlit",("run",path,"--server.address","127.0.0.1",
              "--server.port",str(port),"--server.headless","true"),port))
    if with_worker:result.append(Service("worker","scripts.run_agent"))
    return result

def safe_command(service,python=None):
    return [python or sys.executable,"-m",service.module,*service.args]

def ensure_ports_free(items):
    busy=[]
    for service in items:
        if service.port is None:continue
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as sock:
            if os.name=="nt" and hasattr(socket,"SO_EXCLUSIVEADDRUSE"):
                sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            try:sock.bind(("127.0.0.1",service.port))
            except OSError:busy.append(f"{service.name}: {service.port}")
    if busy:raise RuntimeError("Port(s) unavailable: "+", ".join(busy)+". Stop the existing services yourself; no process was stopped.")

def preflight(root,items):
    needed=["backend/main.py","backend/database.py","scripts/run_agent.py",*[x[1] for x in PORTALS]]
    missing=[p for p in needed if not (root/p).is_file()]
    if missing:raise RuntimeError("Missing project files: "+", ".join(missing))
    if not (root/".env").is_file():raise RuntimeError("Existing .env not found. Preserve your previous private configuration.")
    modules=("fastapi","uvicorn","streamlit","sqlalchemy","dotenv","langgraph","requests")
    absent=[m for m in modules if importlib.util.find_spec(m) is None]
    if absent:raise RuntimeError("Packages missing from this Python environment: "+", ".join(absent)+". Activate your existing environment.")
    ensure_ports_free(items)

def tcp_ready(port):
    try:
        with socket.create_connection(("127.0.0.1",port),timeout=.5):return True
    except OSError:return False

def backend_ready():
    # A direct HTTP connection: no proxy or redirect outside localhost.
    connection=http.client.HTTPConnection("127.0.0.1",8000,timeout=1.5)
    try:
        connection.request("GET","/health")
        result=connection.getresponse()
        result.read(4096)
        return result.status==200
    except (OSError,http.client.HTTPException):return False
    finally:connection.close()

class Demo:
    def __init__(self,root,log_dir):
        self.root=Path(root);self.log_dir=Path(log_dir);self.children=[]
    def start(self,service):
        path=self.log_dir/(service.name+".log")
        log=open(path,"wb")
        env=os.environ.copy()
        env["PYTHONUNBUFFERED"]="1"
        options={"creationflags":subprocess.CREATE_NEW_PROCESS_GROUP} if os.name=="nt" else {"start_new_session":True}
        try:
            proc=subprocess.Popen(safe_command(service),cwd=self.root,env=env,
                     stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,**options)
        except BaseException:
            log.close();raise
        self.children.append((service,proc,log,path))
        print(f"Starting {service.name} (PID {proc.pid}) ...",flush=True)
        return proc,path

    def assert_running(self):
        for service,proc,_,path in self.children:
            code=proc.poll()
            if code is not None:
                raise RuntimeError(f"{service.name} exited (code {code}). Inspect local log: {path}")

    def wait_ready(self,service,proc,path,timeout):
        if service.port is None:
            # The worker also acquires the existing PostgreSQL advisory lock.
            # An already-running worker is not killed here; this child will exit.
            deadline=time.monotonic()+3
            while time.monotonic()<deadline:
                self.assert_running();time.sleep(.25)
            print("Worker running; check the sidebar heartbeat. Resume once if automation was previously paused.",flush=True)
            return
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            self.assert_running()
            ok=backend_ready() if service.name=="backend" else tcp_ready(service.port)
            if ok:
                self.assert_running()
                print(f"  {service.name} ready: http://127.0.0.1:{service.port}",flush=True)
                return
            time.sleep(.5)
        raise RuntimeError(f"{service.name} readiness timed out. Inspect {path}")

    def stop(self):
        if not self.children:return
        print("\nStopping only services launched by this command ...",flush=True)
        # Worker first. Then frontends/backend. No PID files are reused after restart.
        living=[x for x in reversed(self.children) if x[1].poll() is None]
        for service,proc,_,_ in living:
            if proc.poll() is not None:continue
            try:
                if os.name=="nt":
                    proc.send_signal(signal.CTRL_BREAK_EVENT)
                else:
                    os.killpg(proc.pid,signal.SIGTERM)
            except (OSError,ValueError):
                try:proc.terminate()
                except OSError:pass
        deadline=time.monotonic()+10
        while time.monotonic()<deadline and any(proc.poll() is None for _,proc,_,_ in living):
            time.sleep(.2)
        for service,proc,_,_ in living:
            if proc.poll() is None:
                try:proc.kill()
                except OSError:pass
            try:proc.wait(timeout=3)
            except (OSError,subprocess.TimeoutExpired):pass
        for _,_,log,_ in self.children:
            log.close()
        print("Launcher shutdown complete. Existing unrelated processes were not targeted.",flush=True)

def main(argv=None):
    parser=argparse.ArgumentParser(description="Start the existing fictional BGV services on localhost.")
    parser.add_argument("--with-worker",action="store_true",help="Start background agent as well as the portals.")
    parser.add_argument("--confirm-fictional",action="store_true",help="Confirm all enrolled cases and configured email inboxes are test-only.")
    parser.add_argument("--open-recruiter",action="store_true",help="Open the local recruiter page in your browser after readiness checks.")
    parser.add_argument("--timeout",type=int,default=90,help="Readiness timeout for each service in seconds (default 90).")
    args=parser.parse_args(argv)
    if args.with_worker and not args.confirm_fictional:
        parser.error("--with-worker requires --confirm-fictional. An enabled agent can send approved test emails.")
    if not 5<=args.timeout<=300:parser.error("--timeout must be 5–300 seconds.")
    items=services(args.with_worker)
    try:preflight(ROOT,items)
    except RuntimeError as exc:print("Startup blocked:",exc,file=sys.stderr);return 1
    # Outside the project repository. Logs may contain private local information.
    logs=Path(tempfile.mkdtemp(prefix="pwc_bgv_demo_"))
    print("Private local logs:",logs,flush=True)
    print("PostgreSQL must already be running. This launcher does not change automation settings.",flush=True)
    if args.with_worker:
        print("Fictional test worker requested. Previously enabled enrolled cases may resume approved test email.",flush=True)
    demo=Demo(ROOT,logs)
    code=0
    try:
        for service in items:
            proc,path=demo.start(service)
            demo.wait_ready(service,proc,path,args.timeout)
        print("\nDemo services launched.",flush=True)
        for service in items:
            if service.port:print(f"{service.name.title():12s} http://127.0.0.1:{service.port}",flush=True)
        if not args.with_worker:
            print("Worker not started. Use explicit --with-worker --confirm-fictional for autonomous testing.",flush=True)
        print("Readiness checks do not prove each app workflow works. Verify staff login, case data and worker heartbeat.",flush=True)
        print("Pause automation and wait for active work before pressing Ctrl+C to stop.",flush=True)
        if args.open_recruiter:
            try:webbrowser.open("http://127.0.0.1:8501",new=2)
            except Exception:print("Open http://127.0.0.1:8501 manually.")
        while True:
            demo.assert_running();time.sleep(.5)
    except KeyboardInterrupt:
        print("\nStop requested. If any send was interrupted, inspect persistent logs before further processing.",flush=True)
    except (RuntimeError,OSError) as exc:
        print("Demo stopped:",exc,file=sys.stderr);code=1
    finally:
        demo.stop()
        print("Logs retained at:",logs,flush=True)
    return code

if __name__=="__main__":raise SystemExit(main())
