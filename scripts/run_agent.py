"""Single independent worker; no uvicorn reload or Streamlit rerun duplication."""
import os
import time
from dotenv import load_dotenv
load_dotenv()
from sqlalchemy import text, update
from sqlalchemy.orm import Session
from backend.database import engine
from backend.models.agent import AgentJob, now
from backend.utils.agent_service import tick, get_control
from backend.utils.closure_service import closure_tick
from backend.utils.correction_service import correction_tick
from backend.utils.completion_notice import completion_tick

# PostgreSQL session-level lock. All worker instances use this same lock.
LOCK = 7315900716

def main():
    interval = max(3, min(60, int(os.getenv("AGENT_POLL_SECONDS", "5"))))
    with engine.connect() as lock_connection:
        taken = lock_connection.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key":LOCK})
        lock_connection.commit()
        if not taken:
            print("Another agent worker is active; exiting.")
            return
        try:
            with Session(engine) as db:
                # A previous crash may have occurred after an external action.
                db.execute(update(AgentJob).where(AgentJob.state == "Running").values(
                    state="Needs review",detail="Worker interrupted; inspect logs. Never replay blindly.",updated_at=now()))
                get_control(db)
                db.commit()
            print(f"Agent worker started. Polling every {interval} seconds. Use dashboard to start/pause.")
            while True:
                # Confirm the dedicated lock connection remains alive before new work.
                lock_connection.execute(text("SELECT 1"))
                lock_connection.commit()
                with Session(engine) as db:
                    try:
                        tick(db)
                        closure_tick(db)
                        correction_tick(db)
                        completion_tick(db)
                    except Exception as exc:
                        db.rollback()
                        print("Agent tick failed:", type(exc).__name__, "(check backend/database configuration)")
                time.sleep(interval)
        except KeyboardInterrupt:
            print("Worker stopped. Running tasks, if any, require inspection on restart.")
        finally:
            lock_connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key":LOCK})
            lock_connection.commit()

if __name__ == "__main__":
    main()
# PHASE10_INTEGRATION
# PHASE11_INTEGRATION
# PHASE18_INTEGRATION
