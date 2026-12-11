from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse

app = FastAPI()

BASE_DIR = Path(__file__).resolve().parent.parent


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.get("/")
async def root_page():
    index_file = BASE_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return JSONResponse({"detail": "Not Found"}, status_code=404)
  
