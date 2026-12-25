"""UI labels for current and older saved observations; never convert Unknown into Match."""
def label_for(suggested,differs=False):
    if not suggested or str(suggested).strip().casefold() in ("unknown","not analyzed","none"):
        return "Unknown — manual inspection required"
    return "Mismatch — manual inspection required" if differs else "Match — category only"

def display_observation(st,obs):
    label=label_for(obs.get("suggested_type"),obs.get("label_differs",False))
    if label.startswith("Match"):st.info(label)
    else:st.warning(label)
    # Keep supporting observations but avoid a misleading binary 'false' for Unknown.
    st.json({k:v for k,v in obs.items() if k!="label_differs"})
