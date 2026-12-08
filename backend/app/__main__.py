"""실행: cd backend && uv run python -m app"""
import uvicorn

from . import config

if __name__ == "__main__":
    s = config.get()["server"]
    uvicorn.run("app.main:app", host=s["host"], port=s["port"], reload=False)
