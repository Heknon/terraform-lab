"""Accounts and progress, against the in-memory store and, when TF_LAB_TEST_DATABASE_URL is set, Postgres."""
import asyncio
import os
import uuid

import pytest

from tf_lab.db import MemoryDB, create_db, verify_password, hash_password

BACKENDS = ["memory"] + (["postgres"] if os.environ.get("TF_LAB_TEST_DATABASE_URL") else [])


def make(kind):
    return MemoryDB() if kind == "memory" else create_db(os.environ["TF_LAB_TEST_DATABASE_URL"])


def test_password_hashing():
    h = hash_password("correct horse")
    assert verify_password("correct horse", h) and not verify_password("wrong", h)


@pytest.mark.parametrize("kind", BACKENDS)
def test_accounts_sessions_progress(kind):
    async def go():
        db = make(kind)
        await db.start()
        try:
            name = "t" + uuid.uuid4().hex[:8]
            u = await db.create_user(name, "Tess", "pw-123456", "learner")
            with pytest.raises(ValueError):
                await db.create_user(name, "Dup", "pw-123456", "learner")
            assert (await db.get_user_by_username(name)).id == u.id
            tok = await db.create_session(u.id)
            assert (await db.session_user(tok)).id == u.id
            await db.set_progress(u.id, ["core/first-apply"], "done")
            await db.set_last(u.id, "core/first-apply")
            p = await db.progress(u.id)
            assert "core/first-apply" in str(p)
            await db.put_draft(u.id, "core/variables", '{"main.tf": "x"}')
            assert await db.get_draft(u.id, "core/variables") == '{"main.tf": "x"}'
            await db.delete_session(tok)
            assert await db.session_user(tok) is None
            await db.delete_user(u.id)
            assert await db.get_user(u.id) is None
        finally:
            await db.close()
    asyncio.run(go())
