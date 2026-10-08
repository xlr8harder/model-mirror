import base64
import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import libtorrent as lt

from model_mirror.checksums import write_checksums
from model_mirror.config import Config, archive_path
from model_mirror.hub import HuggingFaceHub, write_snapshot_plan
from model_mirror.state import VerificationState, write_verification_state
from model_mirror.torrent import build_publication_descriptor, create_hybrid_metainfo_from_coverage
from model_mirror.torrent_coverage import load_coverage, upgrade_coverage


VECTOR_ROOT = Path(__file__).parents[1] / "docs" / "test-vectors"
MAPPING_VECTOR = (
    VECTOR_ROOT / "huggingface-repo-to-hybrid-v1-v2-1" / "repo-to-torrent.json"
)


def payload_from_recipe(recipe: dict) -> bytes:
    if recipe["kind"] == "utf8":
        return recipe["value"].encode("utf-8")
    if recipe["kind"] == "repeat-hex":
        pattern = bytes.fromhex(recipe["pattern"])
        length = int(recipe["length"])
        return (pattern * ((length + len(pattern) - 1) // len(pattern)))[:length]
    raise AssertionError(f"unsupported test-vector payload recipe: {recipe!r}")


def descriptor_value(descriptor) -> dict:
    files = []
    for item in descriptor.files:
        row = {
            "path": item.path,
            "size": item.size,
            "sha256": item.sha256,
            "git_blob_sha1": item.git_blob_sha1,
        }
        if item.lfs_sha256 is not None:
            row["lfs_sha256"] = item.lfs_sha256
        if item.blob_id is not None:
            row["blob_id"] = item.blob_id
        files.append(row)
    return {
        "schema": "model-mirror-publication",
        "version": 1,
        "profile": descriptor.profile,
        "provider": "huggingface",
        "repo_id": descriptor.repo_id,
        "repo_type": descriptor.repo_type,
        "resolved_commit": descriptor.resolved_commit,
        "piece_length": descriptor.piece_length,
        "files": files,
    }


def test_huggingface_repo_mapping_vector_matches_real_publication_pipeline(tmp_path, monkeypatch):
    vector = json.loads(MAPPING_VECTOR.read_text(encoding="utf-8"))
    assert vector["schema"] == "model-mirror-huggingface-torrent-test-vector"
    assert vector["version"] == 1
    assert vector["profile"] == "hybrid-v1-v2-1"
    source = vector["source"]
    assert source["provider"] == "huggingface"
    repo_info = source["repo_info"]
    calls = []

    class FakeApi:
        def repo_info(self, repo_id, repo_type, revision, files_metadata):
            calls.append((repo_id, repo_type, revision, files_metadata))
            siblings = []
            for row in repo_info["siblings"]:
                lfs = row.get("lfs")
                siblings.append(
                    SimpleNamespace(
                        rfilename=row["rfilename"],
                        size=row["size"],
                        blob_id=row["blob_id"],
                        lfs=SimpleNamespace(**lfs) if lfs is not None else None,
                    )
                )
            return SimpleNamespace(sha=repo_info["sha"], siblings=siblings)

    monkeypatch.setitem(sys.modules, "huggingface_hub", SimpleNamespace(HfApi=FakeApi))
    config = Config(directory=tmp_path / "archive")
    snapshot = HuggingFaceHub(config).snapshot(
        source["repo_id"],
        source["repo_type"],
        source["requested_revision"],
    )
    assert calls == [
        (
            source["repo_id"],
            source["repo_type"],
            source["requested_revision"],
            True,
        )
    ]

    root = archive_path(config, source["repo_id"], source["repo_type"])
    assert root.name == vector["expected"]["torrent_root_name"]
    root.mkdir(parents=True)
    payloads = {row["path"]: row["content"] for row in vector["payloads"]}
    assert set(payloads) == {item.path for item in snapshot.files}
    for item in snapshot.files:
        payload = payload_from_recipe(payloads[item.path])
        path = root / item.path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)

    write_checksums(root)
    snapshot_path = write_snapshot_plan(root, snapshot)
    assert snapshot_path.read_text(encoding="utf-8") == vector["expected"]["snapshot_json"]
    write_verification_state(
        root,
        VerificationState(
            status="clean",
            repo_id=snapshot.repo_id,
            repo_type=snapshot.repo_type,
            resolved_commit=snapshot.resolved_commit,
            upstream_commit=snapshot.resolved_commit,
            upstream_status="current",
        ),
    )

    descriptor = build_publication_descriptor(
        root,
        repo_id=snapshot.repo_id,
        repo_type=snapshot.repo_type,
    )
    expected = vector["expected"]
    assert descriptor_value(descriptor) == expected["publication_descriptor"]
    source_order = [row["rfilename"] for row in repo_info["siblings"]]
    descriptor_order = [item.path for item in descriptor.files]
    assert source_order != sorted(source_order, key=lambda value: value.encode("utf-8"))
    assert descriptor_order == sorted(source_order, key=lambda value: value.encode("utf-8"))
    lfs_item = next(item for item in descriptor.files if item.lfs_sha256 is not None)
    assert lfs_item.blob_id != lfs_item.git_blob_sha1
    assert bytes(lt.bencode(descriptor.bencode_value())).hex() == expected["descriptor_bencode_hex"]
    assert hashlib.sha256(lt.bencode(descriptor.bencode_value())).hexdigest() == expected[
        "descriptor_sha256"
    ]

    result = upgrade_coverage(root, snapshot)
    coverage = load_coverage(result.path)
    assert result.complete and coverage is not None
    artifact = create_hybrid_metainfo_from_coverage(root, descriptor, coverage)
    assert base64.b64encode(artifact.metainfo).decode("ascii") == expected["metainfo_base64"]
    assert artifact.metainfo_sha256 == expected["metainfo_sha256"]
    assert artifact.infohash_v1 == expected["infohash_v1"]
    assert artifact.infohash_v2 == expected["infohash_v2"]
    assert lt.torrent_info(artifact.metainfo).name() == expected["torrent_root_name"]


def test_test_vector_index_is_complete():
    index = json.loads((VECTOR_ROOT / "index.json").read_text(encoding="utf-8"))
    assert index["schema"] == "model-mirror-test-vector-index"
    assert index["version"] == 1
    indexed = {
        VECTOR_ROOT / suite["path"] / vector
        for suite in index["suites"]
        for vector in suite["vectors"]
    }
    actual = {
        path
        for path in VECTOR_ROOT.glob("*/*.json")
        if path.name != "index.json"
    }
    assert indexed == actual
    for suite in index["suites"]:
        for name in suite["vectors"]:
            vector = json.loads((VECTOR_ROOT / suite["path"] / name).read_text(encoding="utf-8"))
            assert vector["schema"] == suite["schema"]
            assert vector["profile"] == suite["profile"]
