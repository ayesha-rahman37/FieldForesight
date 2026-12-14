"""Read-only CPU smoke test for a local fallback candidate; not production."""
import json, sys
from pathlib import Path
from llama_cpp import Llama
model=Llama(model_path=sys.argv[1],n_ctx=1024,n_threads=4,verbose=False)
for file in sorted(Path("docs/knowledge").glob("*rice*.md"))[:1]:
    src=file.read_text(encoding='utf-8')
    snippet=next(p for p in src.split('\n\n') if 'AWD' in p and 'rice' in (p.lower()+file.name.lower()) and 25<len(p)<2400)
else:
    if 'snippet' not in globals():
        raise SystemExit('Missing rice AWD paragraph')
r=model.create_chat_completion(messages=[{'role':'system','content':'You are testing retrieval for an agriculture app. Extract only the requested acronym verbatim; do not give pesticide or fertilizer advice.'},{'role':'user','content':f'This is from the rice guide:\n{snippet[:1100]}\nWhat is the three-letter acronym for the irrigation method? Reply with only that acronym.'}],temperature=0,max_tokens=16)
answer=r['choices'][0]['message']['content'].strip()
assert 'AWD' in answer.upper(), answer
print(json.dumps({'runtime':'llama.cpp via llama-cpp-python','model':sys.argv[2] if len(sys.argv)>2 else Path(sys.argv[1]).name,'hardware':'CPU','result':answer,'scope':'offline agronomy acronym extraction; not production fallback and not an accuracy benchmark'}))
