# Synthetic Recovery Corpus

The test suite generates a disposable source-drive and destination-drive tree
inside a temporary directory. It contains only invented data and is deleted
after each test.

Scenarios currently represented:

- Readable documents, photos, and video-shaped files.
- Hidden metadata.
- An existing destination-path conflict.
- A deliberately malformed media file that must still copy byte-for-byte.
- A simulated unreadable-file error that must not stop other readable files.
- Recovery manifests and SHA-256 verification.

Physical bad sectors, genuine filesystem corruption, and mechanical drive
failure cannot be faithfully created with ordinary folders. Those scenarios
remain part of controlled real-device testing and the future image-first test
suite.
