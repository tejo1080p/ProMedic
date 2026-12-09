import os

os.environ.setdefault("DATABASE_URL", "sqlite:///./test.db")
os.environ["LLM_CACHE_ENABLED"] = "false"
