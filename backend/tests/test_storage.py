import pytest

from app.adapters.storage import LocalDiskStorage, StorageError


@pytest.fixture
def storage(tmp_path):
    return LocalDiskStorage(tmp_path)


def test_put_get_exists_delete(storage, tmp_path):
    key = "2026/12/07/abc.jpg"
    storage.put(key, b"data", "image/jpeg")
    assert storage.exists(key)
    assert storage.get(key) == b"data"
    assert (tmp_path / key).read_bytes() == b"data"
    # 原子写入不留临时文件
    assert [p.name for p in (tmp_path / "2026/12/07").iterdir()] == ["abc.jpg"]
    storage.delete(key)
    assert not storage.exists(key)
    storage.delete(key)  # 重复删除不报错


def test_overwrite(storage):
    storage.put("a/b.jpg", b"1", "image/jpeg")
    storage.put("a/b.jpg", b"2", "image/jpeg")
    assert storage.get("a/b.jpg") == b"2"


def test_missing(storage):
    with pytest.raises(StorageError):
        storage.get("no/such.jpg")


@pytest.mark.parametrize(
    "key", ["../etc/passwd", "/abs/path.jpg", "a/../../x.jpg", "A/B.jpg", "a//b.jpg", "", "a/.x"]
)
def test_rejects_unsafe_keys(storage, key):
    with pytest.raises(StorageError):
        storage.put(key, b"x", "image/jpeg")
