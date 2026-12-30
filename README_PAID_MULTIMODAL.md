Merge after BGV_Gemini_Only_Merge.zip. This patch changes only the visual engine. Existing case consent and review controls remain required. No synthetic hash is needed for approved original cases. Set in .env:
AGENT_ALLOW_GEMINI=true
BGV_LOCAL_AI_ENABLED=false
BGV_GEMINI_ORIGINAL_APPROVED_PAID=true
BGV_GEMINI_ORIGINAL_API_KEY=<authorized paid key>
BGV_GEMINI_ORIGINAL_CASE_IDS=<comma-separated approved case IDs>
GEMINI_MODEL=<existing supported model>
Use the existing candidate consent flow and original pilot review mode. Restart backend and worker. Do not send real documents until organizational authorization and data handling terms are confirmed. The paid key is separate from the synthetic key; billing is not verified by code. Existing workflow selection remains unchanged. Test: python -m unittest discover -s tests -p test_paid_multimodal.py -v
