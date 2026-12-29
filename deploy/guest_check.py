"""One live question to the existing public demo. Never print a token or response body."""
import json
import re
import urllib.request

def post(path, data, token=None):
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    req = urllib.request.Request('https://docmind-12ms.onrender.com/'+path,
        data=json.dumps(data).encode(),headers=headers)
    with urllib.request.urlopen(req, timeout=120) as res:
        return json.load(res)

if __name__=='__main__':
    token=post('sessions',{})['token']
    try:
        answer=post('ask',{'question':'How many books can a demo library member borrow and for how many days? Use digits.'},token)['answer']
        if not re.search(r'\b(3|three)\b',answer,re.I) or not re.search(r'\b(14|fourteen)\b',answer,re.I):
            raise RuntimeError('Guest answer did not contain expected facts')
        print('Live guest generation returned both expected facts')
    finally:
        post('auth/logout',{},token)
