"""Distinct, responsive operational journey rail. All labels come from saved case state."""
from html import escape

STYLES = """
<style>
.bgv-journey{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:8px;margin:8px 0 18px}
.bgv-journey-step{min-width:0;border:1px solid #dce5ef;border-top:4px solid #d1dbe5;border-radius:9px;background:#fff;padding:12px 10px;color:#24425b}
.bgv-journey-step.reached{border-top-color:#168879;background:#f2fbf8}
.bgv-journey-step.current{border:1px solid #8dbce8;border-top:4px solid #2868a9;background:#eaf3ff}
.bgv-journey-step.unconfirmed{background:#fffaf0;border-top-color:#cb8d32}
.bgv-journey-step b{display:block;font-weight:650;font-size:.86rem;line-height:1.3;overflow-wrap:anywhere}
.bgv-journey-step small{display:block;font-size:.73rem;color:#52697b;margin-top:7px}
@media (max-width:1050px){.bgv-journey{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media (max-width:560px){.bgv-journey{grid-template-columns:repeat(2,minmax(0,1fr))}}
</style>
"""
LABELS={"reached":"Reached","current":"Current stage","pending":"Not reached","unconfirmed":"Check case state"}

def journey_html(steps):
    parts=[]
    for step in steps:
        state=step.get("state")
        if state not in LABELS:state="unconfirmed"
        label=escape(str(step.get("label","")),quote=True)
        parts.append(f'<div class="bgv-journey-step {state}"><b>{label}</b><small>{LABELS[state]}</small></div>')
    return STYLES+'<div class="bgv-journey">' + "".join(parts) + '</div>'

def render_journey(st,payload):
    recorded=payload.get("journey")
    if not recorded:
        st.info("Refresh the updated backend to see the case journey.")
        return
    st.html(journey_html(recorded["steps"]))
    if recorded["active_index"] is None:
        st.warning("The saved records do not establish a current stage. Review the case status before taking action.")
    st.caption("Stages show recorded workflow progress — not verification or employment decisions.")
