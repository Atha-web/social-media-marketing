import os, tempfile, pathlib
_d = tempfile.mkdtemp()
os.environ.update(DATABASE_URL=f"sqlite+aiosqlite:///{_d}/t.db", RUN_WORKER="false", DRY_RUN="true", OWNER_PASSWORD="pw", SECRET_KEY="test-secret")
import pytest
from app import db, llm
from app.config import get_settings


class FakeLLM:
    def __init__(self):
        self.voice_score = 90
        self.body = "A gentle reset for a long week. Come say hello."

    async def json(self, system, user):
        if "voice gate" in system:
            return {"score": self.voice_score, "issues": ["too salesy"] if self.voice_score < 70 else []}
        if "Write a short brief" in system:
            return {"brief": "Be warm."}
        return {"items": [{"kind": "post", "channel": "facebook", "title": "T", "body": self.body}]}


@pytest.fixture
async def fake():
    get_settings.cache_clear()
    db.init_engine(os.environ["DATABASE_URL"])
    from app.models import Base
    async with db.engine().begin() as c:
        await c.run_sync(Base.metadata.drop_all)
        await c.run_sync(Base.metadata.create_all)
    f = FakeLLM()
    llm.set_llm(f)
    yield f
    llm.set_llm(None)
