# Torrent Publication Test Vectors

The committed vectors under `docs/test-vectors/` are portable known-answer
tests for model-mirror's repository mapping and `hybrid-v1-v2-1` publication
profile. The directory's [README](test-vectors/README.md) is the human entry
point and [index](test-vectors/index.json) is the machine-readable inventory.
They let an independent implementation prove that it produces the same pinned
snapshot, hashed descriptor, v1 pieces, v2 Merkle roots, canonical metainfo
bytes, BTIH, and BTMH as model-mirror.

The vectors are normative examples of the current experimental profile. They
do not make the torrent interface stable; an identity-affecting change requires
a new profile name and its own vector directory rather than rewriting these
answers.

## Publication-Profile Vector Format

Each document under `hybrid-v1-v2-1/` contains:

- `schema`, `version`, and `profile`, identifying the vector format and torrent
  construction profile;
- `snapshot`, containing the repository identity, full resolved commit, and
  torrent root name;
- `files`, in canonical UTF-8 byte order, with deterministic content recipes,
  full-file identities, and expected v1/v2 per-file torrent hashes;
- `expected`, containing the chosen piece length, canonical bencoded descriptor,
  complete bencoded metainfo, and all publication digests and infohashes.

Binary data is described rather than committed as large fixture files:

- `{"kind": "utf8", "value": "..."}` encodes the exact UTF-8 bytes;
- `{"kind": "repeat-hex", "pattern": "...", "length": N}` repeats the
  decoded non-empty byte pattern and truncates it to exactly `N` bytes.

All hexadecimal digests use lowercase ASCII. `metainfo_base64` is the complete
canonical `.torrent` file and can be decoded directly for parser tests.

## Hugging Face Mapping Vector Format

The document under `huggingface-repo-to-hybrid-v1-v2-1/` has a separate schema
because it starts one layer earlier:

- `source` contains portable, JSON-shaped Hugging Face repository identity and
  `repo_info` metadata, including deliberately non-canonical sibling order;
- `payloads` contains the same deterministic content recipes used by the
  profile vectors;
- `expected.snapshot_json` fixes the exact normalized pinned-snapshot bytes;
- `expected.publication_descriptor` makes the semantic descriptor readable,
  while `descriptor_bencode_hex` fixes its wire encoding;
- the remaining `expected` values fix the root name, descriptor and metainfo
  digests, complete metainfo bytes, BTIH, and BTMH.

The `repo_info` object models the fields consumed from Hugging Face. It is not
intended to freeze unrelated SDK response fields or a Python object encoding.

## Hugging Face Mapping Rules

The provider-mapping suite makes these transformations explicit:

- the requested revision is retained in local snapshot state, while the full
  `repo_info.sha` becomes `resolved_commit`; requested revisions do not enter
  the publication descriptor or torrent identity;
- each sibling contributes its relative `rfilename`, byte size, Git `blob_id`,
  and optional LFS SHA-256; input sibling order is retained in snapshot state
  but does not control descriptor or torrent file order;
- every local payload records SHA-256 and Git blob SHA-1, where Git blob SHA-1
  hashes `blob <size>\0` followed by the payload bytes;
- an LFS SHA-256 must equal the payload SHA-256. Its upstream `blob_id` identifies
  the Git LFS pointer and may differ from the payload's Git blob SHA-1. Without
  LFS metadata, the upstream `blob_id` must equal the payload Git blob SHA-1;
- descriptor files are sorted by the raw UTF-8 bytes of their canonical POSIX
  paths; and
- the torrent payload root is the final segment of the canonical repository ID.

## `hybrid-v1-v2-1` Construction Rules

The profile selects the smallest power-of-two piece length covering
`ceil(total_payload_bytes / 131072)`, clamped to 1 MiB through 16 MiB. It rejects
an empty or entirely zero-byte publication.

The descriptor is canonical bencode with schema `model-mirror-publication`,
version `1`, provider `huggingface`, profile, repository type and ID, full
resolved commit, selected piece length, and the sorted file records. Each file
records path, size, payload SHA-256, payload Git blob SHA-1, and every available
upstream LFS SHA-256 or blob ID. The descriptor is stored under
`x-model-mirror` in the hashed torrent `info` dictionary.

The torrent is hybrid v1/v2. In a multi-file publication, every non-empty file
with a partial final v1 piece is followed by a padding entry named
`.pad/<padding-bytes>` with attribute `p`; per-file v1 SHA-1 hashing includes
that zero padding. V2 hashing uses 16 KiB SHA-256 blocks and BEP 52 Merkle roots.
Files larger than one piece publish their piece layer keyed by the file root.
The outer metainfo contains `info` and `piece layers`, omits `creation date`, and
is canonically bencoded. The BTIH is the SHA-1 identity of `info`; the full v2
infohash is retained as the canonical protocol distribution ID.

## Included Cases

- `single-file.json` covers a single LFS-style file crossing a piece boundary.
- `multi-file.json` covers an empty file, nested and non-ASCII paths, Git-style
  and LFS-style identities, per-file v1 padding, and v2 piece layers.
- `huggingface-repo-to-hybrid-v1-v2-1/repo-to-torrent.json` starts with a
  synthetic, deliberately unsorted Hugging Face `repo_info` response. It fixes
  normalization into `snapshot.json`, LFS pointer and payload identities,
  canonical root naming and file ordering, descriptor construction, and final
  torrent identity without contacting Hugging Face.

The mapping vector uses the same public metadata concepts returned by the Hugging
Face API but does not serialize Python SDK objects. Its JSON is the portable
input contract; `expected.snapshot_json` and `expected.publication_descriptor`
are explicit intermediate checkpoints for locating representation differences.

## Verify Model-Mirror

From a development checkout with the torrent extra installed:

```bash
uv run pytest tests/test_torrent_test_vectors.py tests/test_huggingface_torrent_test_vector.py -q
```

An independent implementation should materialize each recipe, construct the
profile without consulting the expected output, and compare every published
answer. A matching BTIH alone is not a complete conformance result: compare the
descriptor, per-file hashes, full metainfo bytes, BTIH, and BTMH.
