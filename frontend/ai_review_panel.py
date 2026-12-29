"""Professional, read-only traffic-light document checklist."""
from html import escape

COLOURS = {
    "GREEN": ("#166534", "#DCFCE7", "#A7E4B5"),
    "ORANGE": ("#92400E", "#FFEDD5", "#FED7AA"),
    "RED": ("#991B1B", "#FEE2E2", "#FECACA"),
    "—": ("#475569", "#F1F5F9", "#E2E8F0"),
}


def text(value):
    return escape(str(value if value is not None else "—"), quote=True)


def badge(colour):
    fg, bg, border = COLOURS.get(colour, COLOURS["—"])
    return f'<span class="bgv-ai-pill" style="color:{fg};background:{bg};border-color:{border}">{text(colour)}</span>'


def checklist_html(rows):
    """Render only escaped stored data. No fake links, scripts or hidden actions."""
    body = []
    for row in rows:
        body.append(
            '<tr><td><strong>'+text(row.get("checklist_item"))+'</strong><small>'+text(row.get("requirement"))
            +'</small></td><td>'+text(row.get("status"))+'</td><td class="bgv-ai-file">'+text(row.get("file"))
            +'</td><td>'+badge(row.get("ai_review"))+'</td><td>'+text(row.get("reason"))
            +'</td><td>'+text(row.get("vendor_result"))+'</td></tr>'
        )
    return '''<style>
    .bgv-ai-wrap{border:1px solid #CBD5E1;border-radius:13px;overflow-x:auto;background:#FFFFFF}
    .bgv-ai-table{border-collapse:collapse;width:100%;min-width:830px;table-layout:fixed;color:#213547;font-size:0.87rem}
    .bgv-ai-table th{text-align:left;font-weight:650;padding:13px 12px;background:#F0F5FA;color:#334155;border-bottom:1px solid #CBD5E1}
    .bgv-ai-table td{padding:14px 12px;vertical-align:middle;border-bottom:1px solid #E2E8F0;overflow-wrap:anywhere}
    .bgv-ai-table tbody tr:last-child td{border-bottom:0}
    .bgv-ai-table tbody tr:nth-child(even){background:#F8FAFC}
    .bgv-ai-table small{display:block;font-size:.74rem;color:#64748B;margin-top:5px}
    .bgv-ai-table strong{font-weight:600;color:#183B56}
    .bgv-ai-file{font-size:.82rem;color:#395B76}
    .bgv-ai-pill{display:inline-block;padding:4px 9px;border:1px solid;border-radius:7px;font-size:.76rem;font-weight:750;white-space:nowrap;letter-spacing:.025em}
    </style><div class="bgv-ai-wrap"><table class="bgv-ai-table"><colgroup>
    <col style="width:21%"><col style="width:14%"><col style="width:16%"><col style="width:10%"><col style="width:25%"><col style="width:14%">
    </colgroup><thead><tr><th>Checklist item</th><th>Status</th><th>Files</th><th>AI review</th><th>Observation</th><th>Vendor result</th></tr></thead><tbody>''' + "".join(body) + "</tbody></table></div>"


def render_ai_checklist(st, payload, cid):
    """Frontend renders only server-derived observations, never recomputes decisions."""
    st.subheader("Document checklist & AI review")
    st.caption("AI review colours are a first look at the documents, not a verification result.")
    rows = payload.get("ai_checklist")
    if not isinstance(rows, list):
        st.info("Restart the updated backend to load the color-coded checklist. Existing document observations remain below.")
        return
    counts = payload.get("ai_review_counts", {})
    cols = st.columns(3)
    descriptions = (
        ("GREEN", "Compared text consistent", "All applicable compared fields match."),
        ("ORANGE", "Missing or unclear", "Pending, missing, unclear or stale evidence."),
        ("RED", "Material difference", "A mismatch or text difference needs human review."),
    )
    for col, (colour, title, description) in zip(cols, descriptions):
        fg, bg, border = COLOURS[colour]
        with col:
            st.markdown(f'<div style="border:1px solid {border};border-radius:12px;padding:14px;background:{bg};color:{fg}">'
                        f'<span style="font-size:.8rem;font-weight:750">{colour}</span>'
                        f'<div style="font-size:1.8rem;font-weight:750;line-height:1.3">{int(counts.get(colour,0))}</div>'
                        f'<div style="font-size:.88rem;font-weight:650">{text(title)}</div>'
                        f'<div style="font-size:.75rem;margin-top:4px">{text(description)}</div></div>',
                        unsafe_allow_html=True)
    st.caption("Counts are checklist/file rows, not candidate ratings. Optional files not supplied are neutral; conditional requirements must be confirmed by the recruiter.")
    chosen = st.radio("Filter review", ["All", "GREEN", "ORANGE", "RED", "Not supplied"],
                      horizontal=True, key="ai_colour_filter_"+cid)
    visible = rows if chosen == "All" else [
        row for row in rows if row.get("ai_review") == ("—" if chosen == "Not supplied" else chosen)]
    if visible:
        st.html(checklist_html(visible))
    else:
        st.info("No checklist rows match this filter.")
    st.caption("Vendor results are separately recorded human results. AI colors never approve a document, clear a candidate, or authorize vendor sharing.")
