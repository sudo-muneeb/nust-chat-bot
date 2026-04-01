

## Tech stack

- Backend: FastAPI
- Retrieval: Sentence Transformers + FAISS
- Generation: llama.cpp (`llama-cpp-python`) with local Phi-3 GGUF
- Frontend: HTML + TypeScript (compiled JS included)

## Setup

### 1) Create and activate virtual environment

```bash
python3 -m venv venv
source venv/bin/activate
```

### 2) Install dependencies

```bash
pip install -r requirements.txt
```

### 3) Add your local model

Place your GGUF file at:

```text
model/phi3.gguf
```

You can also override path with environment variable:

```bash
export PHI3_MODEL_PATH=/absolute/path/to/your-model.gguf
```

### 4) Start backend

```bash
chmod +x run.sh
./run.sh
```

Server runs at:

```text
http://127.0.0.1:8000
```

### 5) Open UI

Open this file in a browser:

```text
ui/index.html
```
