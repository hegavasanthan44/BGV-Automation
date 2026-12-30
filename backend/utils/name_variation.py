"""Tentative name variation hints, not identity matching."""
import re
from difflib import SequenceMatcher

def name_variation(a,b):
    x=re.findall(r'[^\W\d_]+',str(a).casefold()); y=re.findall(r'[^\W\d_]+',str(b).casefold())
    if not x or not y or x==y:return None
    if sorted(x)==sorted(y):return 'Possible reordered name'
    if len(x)!=len(y):return None
    shared=set(x)&set(y)
    if not any(len(t)>2 for t in shared):return None
    left=list(y)
    for t in sorted(x,key=len,reverse=True):
        hit=next((u for u in left if u==t),None)
        if hit is None:hit=next((u for u in left if (len(t)==1 or len(u)==1) and t[0]==u[0]),None)
        if hit is None:hit=next((u for u in left if min(len(t),len(u))>=4 and SequenceMatcher(None,t,u).ratio()>=.85),None)
        if hit is None:return None
        left.remove(hit)
    return 'Possible initial expansion or spelling variation'
