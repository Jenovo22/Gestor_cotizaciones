#!/usr/bin/env python3
"""Generate local hybrid-encryption keys without overwriting existing secrets."""

import fcntl
import os
import secrets
import tempfile
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa


def _publish_atomically(directory, filename, payload, mode, temporary_paths, published_paths):
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{filename}.", suffix=".tmp", dir=directory)
    temporary_path = Path(temporary_name)
    temporary_paths.add(temporary_path)
    try:
        os.fchmod(descriptor, mode)
        with os.fdopen(descriptor, "wb") as temporary_file:
            temporary_file.write(payload)
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        target = directory / filename
        os.link(temporary_path, target)
        published_paths.add(target)
        temporary_path.unlink()
        temporary_paths.remove(temporary_path)
    except BaseException:
        try:
            os.close(descriptor)
        except OSError:
            pass
        raise


def generate(directory=Path(".local/secrets")):
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(directory, 0o700)
    lock_path = directory / ".personal-data-keys.lock"
    # Keep this inode persistent: unlinking while another process waits could split the lock.
    lock_fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        os.fchmod(lock_fd, 0o600)
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        _generate_locked(directory)
    finally:
        fcntl.flock(lock_fd, fcntl.LOCK_UN)
        os.close(lock_fd)


def _generate_locked(directory):
    private_path = directory / "personal-data-private.pem"
    public_path = directory / "personal-data-public.pem"
    checkout_env = directory / "checkout.env"
    if any(path.exists() for path in (private_path, public_path, checkout_env)):
        raise FileExistsError("Refusing to overwrite existing personal-data key files")

    key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    files = (
        (private_path.name, key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                              serialization.NoEncryption()), 0o600),
        (public_path.name, key.public_key().public_bytes(serialization.Encoding.PEM,
                                                        serialization.PublicFormat.SubjectPublicKeyInfo), 0o644),
        (checkout_env.name, f"BOLETOAI_CEDULA_HMAC_KEY={secrets.token_hex(32)}\n".encode("ascii"), 0o600),
    )
    temporary_paths, published_paths = set(), set()
    try:
        for filename, payload, mode in files:
            _publish_atomically(directory, filename, payload, mode, temporary_paths, published_paths)
    except BaseException:
        for path in published_paths | temporary_paths:
            try:
                path.unlink()
            except FileNotFoundError:
                pass
        raise


def main():
    try:
        generate()
    except FileExistsError:
        raise SystemExit("Refusing to overwrite existing personal-data keys in .local/secrets") from None
    print("Generated personal-data keys in .local/secrets; private key mode is 0600.")


if __name__ == "__main__":
    main()
