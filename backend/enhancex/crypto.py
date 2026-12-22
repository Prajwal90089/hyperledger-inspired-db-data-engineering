"""Dataset encryption, key wrapping and employee signatures.

File format: MAGIC(4) | nonce prefix(7) | chunks. Each chunk is AES-256-GCM over up to 1 MiB with
nonce = prefix | counter(4) | last-flag(1), so chunks cannot be reordered, dropped or cut off unnoticed.
"""
import base64
import hashlib
import os
from collections.abc import Iterator
from pathlib import Path

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa, utils
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"EXG1"
CHUNK = 1024 * 1024


class DecryptionError(Exception):
    pass


def new_key() -> bytes:
    return AESGCM.generate_key(256)


def fingerprint(key: bytes) -> str:
    return hashlib.sha256(b"enhancex-key:" + key).hexdigest()


def _nonce(prefix: bytes, counter: int, last: bool) -> bytes:
    return prefix + counter.to_bytes(4, "big") + bytes([last])


class Encryptor:
    """Streaming encryption, so plaintext never has to touch the disk."""

    def __init__(self, path: Path, key: bytes, aad: str):
        self.path, self.aad, self.aead = path, aad.encode(), AESGCM(key)
        self.prefix, self.counter, self.buffer, self.size = os.urandom(7), 0, bytearray(), 0
        self.plain, self.cipher = hashlib.sha256(), hashlib.sha256()
        path.parent.mkdir(parents=True, exist_ok=True)
        self.file = open(path, "xb")
        self._out(MAGIC + self.prefix)

    def _out(self, data: bytes):
        self.file.write(data)
        self.cipher.update(data)

    def _chunk(self, data: bytes, last: bool):
        self._out(self.aead.encrypt(_nonce(self.prefix, self.counter, last), data, self.aad))
        self.counter += 1

    def update(self, data: bytes):
        self.plain.update(data)
        self.size += len(data)
        self.buffer += data
        while len(self.buffer) > CHUNK:  # always keep something back for the final chunk
            self._chunk(bytes(self.buffer[:CHUNK]), False)
            del self.buffer[:CHUNK]

    def finish(self):
        self._chunk(bytes(self.buffer), True)
        self.file.flush()
        os.fsync(self.file.fileno())
        self.file.close()

    def abort(self):
        self.file.close()
        self.path.unlink(missing_ok=True)


def decrypt_stream(path: Path, key: bytes, aad: str) -> Iterator[bytes]:
    aead, a = AESGCM(key), aad.encode()
    with open(path, "rb") as f:
        head = f.read(11)
        if head[:4] != MAGIC:
            raise DecryptionError("Not an EnhanceX encrypted file")
        prefix, counter, block = head[4:], 0, f.read(CHUNK + 16)
        while True:
            following = f.read(CHUNK + 16)
            try:
                yield aead.decrypt(_nonce(prefix, counter, not following), block, a)
            except InvalidTag:
                raise DecryptionError("Wrong key, or the file was altered") from None
            if not following:
                return
            block, counter = following, counter + 1


def seal(key: bytes, data: bytes, aad: str) -> bytes:
    nonce = os.urandom(12)
    return nonce + AESGCM(key).encrypt(nonce, data, aad.encode())


def unseal(key: bytes, blob: bytes, aad: str) -> bytes:
    try:
        return AESGCM(key).decrypt(blob[:12], blob[12:], aad.encode())
    except InvalidTag:
        raise DecryptionError("Could not open sealed value") from None


def load_encryption_key(spki_b64: str) -> rsa.RSAPublicKey:
    key = serialization.load_der_public_key(base64.b64decode(spki_b64, validate=True))
    if not isinstance(key, rsa.RSAPublicKey) or key.key_size < 3072:
        raise ValueError("Expected an RSA key of at least 3072 bits")
    return key


def load_signing_key(spki_b64: str) -> ec.EllipticCurvePublicKey:
    key = serialization.load_der_public_key(base64.b64decode(spki_b64, validate=True))
    if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
        raise ValueError("Expected a P-256 key")
    return key


def wrap_for(spki_b64: str, key: bytes) -> str:
    oaep = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)
    return base64.b64encode(load_encryption_key(spki_b64).encrypt(key, oaep)).decode()


def verify_signature(spki_b64: str, statement: str, signature_b64: str) -> bool:
    """WebCrypto signatures are raw r|s, 32 bytes each."""
    try:
        raw = base64.b64decode(signature_b64, validate=True)
        if len(raw) != 64:
            return False
        der = utils.encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))
        load_signing_key(spki_b64).verify(der, statement.encode(), ec.ECDSA(hashes.SHA256()))
        return True
    except (InvalidSignature, ValueError):
        return False
