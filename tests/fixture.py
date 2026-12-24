"""Use a disposable store and a deterministic stand-in for Ollama only in UI tests."""
import tempfile
from pathlib import Path
import north
import json

def fake(endpoint,payload=None):
    if endpoint=="tags":
        return {"models":[{"name":north.MODELS[0]}]}
    if payload.get('format'):
        fields = payload['format']['properties']
        values = {'scene':'Discuss a delayed release with your manager.',
                  'question':'What should we do?' if 'scene' in fields else 'How would you test that?',
                  'feedback':'One more try.'}
        response = {k:values.get(k,rule.get('enum',['word usage'])[0]) for k,rule in fields.items()}
        return {'message':{'content':json.dumps(response)}}
    return {"message":{"content":"测试反馈：第一次循环时计数是多少？"}}

if __name__=="__main__":
    north.ollama=fake
    with tempfile.TemporaryDirectory() as folder, north.server(Path(folder)/"data") as server:
        print("http://"+server.host,flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
