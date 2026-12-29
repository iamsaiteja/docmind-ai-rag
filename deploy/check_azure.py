import os
import review

if not all(os.getenv(k) for k in ('AZURE_CHAT_KEY','AZURE_CHAT_COMPLETIONS_URL','AZURE_CHAT_DEPLOYMENT')):
    print('::warning::Azure verification skipped. Azure chat configuration missing.')
    raise SystemExit(0)
os.environ['DOCMIND_REVIEW_PROVIDER']='azure'
try:
    result=review.infer({'task':'Select the line giving cement price','lines':{'0':'Office hours','1':'Cement ₹400'}},review.Selection,'azure',None,[])
    if result.lines != [1]:
        raise ValueError()
except Exception:
    raise SystemExit('Azure structured output check failed') from None
print('Live Azure selection verified')
