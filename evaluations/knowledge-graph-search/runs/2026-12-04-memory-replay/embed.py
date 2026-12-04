import json, sys
from sentence_transformers import SentenceTransformer
texts = json.load(sys.stdin)
model = SentenceTransformer("/app/registry/models/all-MiniLM-L6-v2")
json.dump(model.encode(texts).tolist(), sys.stdout)
