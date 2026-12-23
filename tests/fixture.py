"""Use a disposable store and a deterministic stand-in for Ollama only in UI tests."""
import tempfile
from pathlib import Path
import north

def fake(endpoint,payload=None):
    if endpoint=="tags":
        return {"models":[{"name":north.MODELS[0]}]}
    return {"message":{"content":"测试反馈：第一次循环时计数是多少？"}}

if __name__=="__main__":
    north.ollama=fake
    with tempfile.TemporaryDirectory() as folder, north.server(Path(folder)/"data") as server:
        print("http://"+server.host,flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
