import base64
import hashlib
import json
from pathlib import Path

import libtorrent as lt
import pytest

from model_mirror.checksums import write_checksums
from model_mirror.hub import HubFile, HubSnapshot, write_snapshot_plan
from model_mirror.state import VerificationState, write_verification_state
from model_mirror.torrent import build_publication_descriptor, create_hybrid_metainfo_from_coverage
from model_mirror.torrent_coverage import load_coverage, upgrade_coverage
from model_mirror.torrent_hashes import TorrentFileHasher


VECTOR_DIR = Path(__file__).parents[1] / "docs" / "test-vectors" / "hybrid-v1-v2-1"
VECTOR_PATHS = sorted(VECTOR_DIR.glob("*.json"))


def payload_from_recipe(recipe: dict) -> bytes:
    if recipe["kind"] == "utf8":
        return recipe["value"].encode("utf-8")
    if recipe["kind"] == "repeat-hex":
        pattern = bytes.fromhex(recipe["pattern"])
        length = int(recipe["length"])
        return (pattern * ((length + len(pattern) - 1) // len(pattern)))[:length]
    raise AssertionError(f"unsupported test-vector payload recipe: {recipe!r}")


def git_blob_sha1(payload: bytes) -> str:
    header = f"blob {len(payload)}\0".encode("ascii")
    return hashlib.sha1(header + payload).hexdigest()


@pytest.mark.parametrize("vector_path", VECTOR_PATHS, ids=lambda path: path.stem)
def test_published_torrent_profile_vector(vector_path, tmp_path):
    vector = json.loads(vector_path.read_text(encoding="utf-8"))
    assert vector["schema"] == "model-mirror-torrent-test-vector"
    assert vector["version"] == 1
    assert vector["profile"] == "hybrid-v1-v2-1"

    snapshot = vector["snapshot"]
    root = tmp_path / snapshot["root_name"]
    root.mkdir()
    file_values = vector["files"]
    assert [row["path"] for row in file_values] == sorted(
        (row["path"] for row in file_values), key=lambda value: value.encode("utf-8")
    )

    snapshot_files = []
    multifile = len(file_values) > 1
    for row in file_values:
        payload = payload_from_recipe(row["content"])
        path = root / row["path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        stat = path.stat()
        sha256 = hashlib.sha256(payload).hexdigest()
        blob_sha1 = git_blob_sha1(payload)
        assert stat.st_size == row["size"]
        assert sha256 == row["sha256"]
        assert blob_sha1 == row["git_blob_sha1"]
        assert row["lfs_sha256"] in {None, sha256}
        assert row["blob_id"] in {None, blob_sha1}

        snapshot_files.append(
            HubFile(
                path=row["path"],
                size=row["size"],
                lfs_sha256=row["lfs_sha256"],
                blob_id=row["blob_id"],
            )
        )
        hasher = TorrentFileHasher(
            expected_size=len(payload),
            piece_length=vector["expected"]["piece_length"],
            pad_v1_tail=multifile,
        )
        hasher.update(payload)
        hashes = hasher.finalize()
        actual_hashes = {
            "v1_piece_hashes": [value.hex() for value in hashes.v1_piece_hashes],
            "v2_piece_hashes": [value.hex() for value in hashes.v2_piece_hashes],
            "v2_file_root": hashes.v2_file_root.hex() if hashes.v2_file_root is not None else None,
        }
        assert actual_hashes == row["torrent_hashes"]

    write_checksums(root)
    hub_snapshot = HubSnapshot(
        snapshot["repo_id"],
        snapshot["repo_type"],
        "main",
        snapshot["resolved_commit"],
        snapshot_files,
    )
    write_snapshot_plan(root, hub_snapshot)
    write_verification_state(
        root,
        VerificationState(
            status="clean",
            repo_id=snapshot["repo_id"],
            repo_type=snapshot["repo_type"],
            resolved_commit=snapshot["resolved_commit"],
            upstream_commit=snapshot["resolved_commit"],
            upstream_status="current",
        ),
    )
    descriptor = build_publication_descriptor(
        root,
        repo_id=snapshot["repo_id"],
        repo_type=snapshot["repo_type"],
    )
    assert descriptor.piece_length == vector["expected"]["piece_length"]
    coverage_result = upgrade_coverage(root, hub_snapshot)
    coverage = load_coverage(coverage_result.path)
    assert coverage_result.complete and coverage is not None
    artifact = create_hybrid_metainfo_from_coverage(root, descriptor, coverage)
    expected = vector["expected"]
    assert bytes(lt.bencode(descriptor.bencode_value())).hex() == expected["descriptor_bencode_hex"]
    assert base64.b64encode(artifact.metainfo).decode("ascii") == expected["metainfo_base64"]
    assert artifact.descriptor_sha256 == expected["descriptor_sha256"]
    assert artifact.metainfo_sha256 == expected["metainfo_sha256"]
    assert artifact.infohash_v1 == expected["infohash_v1"]
    assert artifact.infohash_v2 == expected["infohash_v2"]


def test_torrent_profile_vectors_exist():
    assert [path.name for path in VECTOR_PATHS] == ["multi-file.json", "single-file.json"]
