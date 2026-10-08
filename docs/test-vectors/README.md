# Model-Mirror Test Vectors

This directory is the stable entry point for independent implementations that
want to produce the same torrent identities as model-mirror. Start with
[`index.json`](index.json), which enumerates every committed suite and vector.
All fixtures are self-contained and require no Hugging Face or network access.

## Suites

- `hybrid-v1-v2-1/` tests the publication profile from normalized repository
  identity, payload recipes, and full-file identities through per-file torrent
  hashes, canonical descriptor bytes, metainfo, BTIH, and BTMH.
- `huggingface-repo-to-hybrid-v1-v2-1/` tests the provider mapping from a
  synthetic Hugging Face `repo_info` response through model-mirror's pinned
  snapshot representation, publication descriptor, and the same final torrent
  outputs.

The provider-mapping vector exposes intermediate representations deliberately.
They make disagreements localizable instead of reducing compatibility to one
final infohash:

1. `source` is the Hugging Face repository identity and `repo_info` metadata.
2. `payloads` provides deterministic byte recipes for every repository file.
3. `expected.snapshot_json` is the exact pinned snapshot file, including its
   trailing newline.
4. `expected.publication_descriptor` is a readable form of the hashed custom
   descriptor; `descriptor_bencode_hex` is its canonical wire encoding.
5. `metainfo_base64`, its digest, BTIH, and BTMH are the final publication.

For swarm compatibility, the descriptor and torrent outputs are normative.
The exact `snapshot_json` bytes are additionally normative for tools that want
to exchange model-mirror archive state; torrent-only implementations can treat
that checkpoint as diagnostic. The readable `publication_descriptor` and its
bencoded form describe the same value, but only the bencoded bytes participate
in torrent identity.

## Using The Vectors

Materialize each payload recipe, implement the named mapping or profile without
consulting the expected values, and compare at every available checkpoint. A
final infohash match is strong evidence, but comparing the intermediate values
gives a useful diagnosis when implementations differ.

JSON object key order outside embedded canonical representations is not
significant. Array order, UTF-8 paths and values, hexadecimal case, embedded
`snapshot_json`, bencoded bytes, and metainfo bytes are significant where the
suite describes them as expected output.

Suites and schemas are append-only compatibility artifacts. Identity-affecting
profile changes receive a new profile name and directory. A provider-mapping
change receives a new mapping-suite name or schema version rather than silently
rewriting existing expected answers.

When sharing the suite, point implementations to this README for semantics and
to `index.json` for discovery. They should pin a model-mirror Git commit or
release rather than assuming a moving branch is an immutable conformance target.
