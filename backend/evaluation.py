"""Tiny repeatable evidence check. Add --live ONLY to make billable Gemini calls."""
import argparse
import json
import re
import uuid
from unittest.mock import patch

import main

PAGES = [
    'The 3 BHK carpet area is 1150 sq ft. Covered parking includes one space per apartment.',
    'The main door has a teak frame. Bedroom windows have aluminium frames.',
    'The cement rate is INR 400 per bag. The steel TMT500 rate is INR 65 per kg.',
    'The reading room is on the first floor. The project handover date is 18 June 2028.',
]
CASES = [
    ('3 BHK carpet area?', 1, '1150'),
    ('Which wood is used in the main door?', 2, 'teak'),
    ('TMT500 rate?', 3, '65'),
    ('Cement rate per bag?', 3, '400'),
    ('What material is used for bedroom windows?', 2, 'aluminium'),
    ('When is project handover?', 4, '2028'),
    ('Swimming pool depth?', None, None),
    ('Metro station distance?', None, None),
]


def evaluate(live=False):
    import chromadb
    store = chromadb.EphemeralClient().create_collection('eval_' + uuid.uuid4().hex)
    # Orthogonal fake vectors put every chunk below threshold. Offline mode tests
    # lexical recovery and rejection without leaking the correct page into ranking.
    class Offline:
        def embed_query(self, q):
            return [0., 1.]
    embed = main.get_embeddings() if live else Offline()
    vectors = embed.embed_documents(PAGES) if live else [[1., 0.]] * len(PAGES)
    store.add(ids=[str(i) for i in range(len(PAGES))], embeddings=vectors, documents=PAGES,
              metadatas=[{'owner': 'eval', 'source': 'example.pdf', 'page': i + 1}
                         for i in range(len(PAGES))])
    results = []
    with patch.object(main, 'get_collection', return_value=store), patch.object(main, 'get_embeddings', return_value=embed):
        for question, expected, fact in CASES:
            context, refs = main.retrieve_context(question, 'eval')
            actual = refs[0]['page'] if refs else None
            row = {'question': question, 'expected_page': expected, 'first_page': actual,
                   'retrieval_ok': actual == expected}
            if live:
                answer = (main.generate(main.build_prompt(question, context, [], refs), 'gemini-2.5-flash-lite',
                                        system_instruction=main.answer_instructions(question)).text
                          if context else main.empty_answer(context, question))
                row['answer'] = answer
                row['expected_text_present'] = (fact or 'not found') in re.sub(r'(?<=\d),(?=\d)', '', answer.lower())
            results.append(row)
    return results


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--live', action='store_true')
    args = cli.parse_args()
    rows = evaluate(args.live)
    print(json.dumps(rows, indent=2))
    print('First-page hits including correct rejections:', sum(r['retrieval_ok'] for r in rows), '/', len(rows))
    if not all(r['retrieval_ok'] and r.get('expected_text_present', True) for r in rows):
        raise SystemExit(1)
