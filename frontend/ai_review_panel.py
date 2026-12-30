"""Read-only document register with independent AI and HR observations."""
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
    fg,bg,border=COLOURS.get(colour,COLOURS["—"])
    return f'<span class="bgv-ai-pill" style="color:{fg};background:{bg};border-color:{border}">{text(colour)}</span>'

def hr_cell(row):
    summary=row.get("hr_review") or {}
    status=summary.get("status","Not reviewed")
    recorded=summary.get("recorded",0);eligible=summary.get("eligible",0)
    info=("<small>"+text(recorded)+"/"+text(eligible)+" eligible fields</small>") if eligible else ""
    return text(status)+info

def checklist_html(rows):
    """Read-only table. File actions remain authenticated native Streamlit controls."""
    body=[]
    for row in rows:
        body.append(
            '<tr><td><strong>'+text(row.get("checklist_item"))+'</strong><small>'+text(row.get("requirement"))+
            '</small></td><td><strong>'+text(row.get("status"))+'</strong><small>'+text(row.get("reason"))+
            '</small></td><td class="bgv-ai-file">'+text(row.get("file"))+'</td><td>'+badge(row.get("ai_review"))+
            '</td><td>'+hr_cell(row)+'</td></tr>')
    return '''<style>
    .bgv-ai-wrap{border:1px solid #d6e1eb;border-radius:12px;overflow-x:auto;background:#fff}
    .bgv-ai-table{border-collapse:collapse;width:100%;min-width:760px;table-layout:fixed;color:#213547;font-size:.87rem}
    .bgv-ai-table th{text-align:left;font-weight:650;padding:13px 12px;background:#eaf2f7;color:#334155;border-bottom:1px solid #d6e1eb}
    .bgv-ai-table td{padding:15px 12px;vertical-align:middle;border-bottom:1px solid #e2e8f0;overflow-wrap:anywhere}
    .bgv-ai-table tbody tr:last-child td{border-bottom:0}
    .bgv-ai-table tbody tr:nth-child(even){background:#f8fafc}
    .bgv-ai-table small{display:block;font-size:.75rem;color:#52697b;margin-top:5px;line-height:1.4}
    .bgv-ai-table strong{font-weight:650;color:#183b56}
    .bgv-ai-file{font-size:.82rem;color:#395b76}
    .bgv-ai-pill{display:inline-block;padding:4px 9px;border:1px solid;border-radius:6px;font-size:.76rem;font-weight:750;white-space:nowrap}
    </style><div class="bgv-ai-wrap"><table class="bgv-ai-table"><colgroup><col style="width:24%"><col style="width:34%"><col style="width:20%"><col style="width:10%"><col style="width:12%"></colgroup><thead><tr><th>Checklist item</th><th>Status / observation</th><th>File</th><th>AI review</th><th>HR notes</th></tr></thead><tbody>''' + "".join(body) + "</tbody></table></div>"

def render_ai_checklist(st,payload,cid):
    st.subheader("Document register")
    rows=payload.get("ai_checklist")
    if not isinstance(rows,list):
        st.info("Restart the updated backend to load the document register.")
        return
    counts=payload.get("ai_review_counts",{})
    # Compact count cards keep the register on screen at normal browser sizes.
    for col,(colour,title) in zip(st.columns(3),(("GREEN","Text consistent"),("ORANGE","Missing or unclear"),("RED","Material difference"))):
        fg,bg,border=COLOURS[colour]
        with col:
            st.markdown(f'<div style="border:1px solid {border};border-radius:9px;padding:10px 13px;background:{bg};color:{fg};display:flex;gap:12px;align-items:center">'
                        f'<span style="font-size:1.65rem;font-weight:750">{int(counts.get(colour,0))}</span>'
                        f'<span style="font-size:.82rem;font-weight:650">{colour}<br>{text(title)}</span></div>',
                        unsafe_allow_html=True)
    chosen=st.radio("Filter review",["All","GREEN","ORANGE","RED","Not supplied"],horizontal=True,key="ai_colour_filter_"+cid)
    visible=rows if chosen=="All" else [row for row in rows if row.get("ai_review")==("—" if chosen=="Not supplied" else chosen)]
    if visible:st.html(checklist_html(visible))
    else:st.info("No checklist rows match this filter.")
    st.caption("AI colours are first-look document observations. HR notes cover only the reviewed fields, not the entire document. Conditional items require an applicability review; vendor results are in the Vendor tab.")
