"""The avatar cache is pruned by age and by size; nothing outside media/avatars/ is ever touched."""
import os

from apps.users import recipients

NOW = 1_800_000_000.0
DAY = 86400


def _file(path, size, age_days):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    os.utime(path, (NOW - age_days * DAY, NOW - age_days * DAY))
    return path


def test_old_avatars_go_recent_ones_and_receipts_stay(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    old = _file(tmp_path / "avatars" / "old_user.jpg", 10, age_days=4)
    fresh = _file(tmp_path / "avatars" / "fresh_user.jpg", 10, age_days=2)
    receipt = _file(tmp_path / "receipts" / "2026" / "12" / "r.jpg", 10, age_days=400)
    proof = _file(tmp_path / "proofs" / "2026" / "12" / "p.jpg", 10, age_days=400)

    assert recipients.prune_avatars(now=NOW) == 1
    assert not old.exists()
    assert fresh.exists() and receipt.exists() and proof.exists()


def test_size_cap_removes_oldest_first_even_when_recent(settings, tmp_path, monkeypatch):
    settings.MEDIA_ROOT = tmp_path
    monkeypatch.setattr(recipients, "AVATAR_DIR_CAP", 25)
    a = _file(tmp_path / "avatars" / "a_user.jpg", 10, age_days=0.3)
    b = _file(tmp_path / "avatars" / "b_user.jpg", 10, age_days=0.2)
    c = _file(tmp_path / "avatars" / "c_user.jpg", 10, age_days=0.1)

    assert recipients.prune_avatars(now=NOW) == 1  # 30 bytes > 25: only the oldest has to go
    assert not a.exists()
    assert b.exists() and c.exists()


def test_empty_or_missing_cache_is_fine(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "nothing-yet"
    assert recipients.prune_avatars(now=NOW) == 0
