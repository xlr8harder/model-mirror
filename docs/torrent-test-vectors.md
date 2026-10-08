# Torrent Publication Test Vectors

The committed vectors under `docs/test-vectors/hybrid-v1-v2-1/` are portable
known-answer tests for model-mirror's `hybrid-v1-v2-1` publication profile.
They let an independent implementation prove that it produces the same hashed
descriptor, v1 pieces, v2 Merkle roots, canonical metainfo bytes, BTIH, and
BTMH as model-mirror.

The vectors are normative examples of the current experimental profile. They
do not make the torrent interface stable; an identity-affecting change requires
a new profile name and its own vector directory rather than rewriting these
answers.

## Vector Format

Every JSON document contains:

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

## Included Cases

- `single-file.json` covers a single LFS-style file crossing a piece boundary.
- `multi-file.json` covers an empty file, nested and non-ASCII paths, Git-style
  and LFS-style identities, per-file v1 padding, and v2 piece layers.

## Verify Model-Mirror

From a development checkout with the torrent extra installed:

```bash
uv run pytest tests/test_torrent_test_vectors.py -q
```

An independent implementation should materialize each recipe, construct the
profile without consulting the expected output, and compare every published
answer. A matching BTIH alone is not a complete conformance result: compare the
descriptor, per-file hashes, full metainfo bytes, BTIH, and BTMH.
