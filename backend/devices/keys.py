"""
Creating and hashing secret keys (enrollment tokens and device keys).

We never store a secret itself, only its SHA-256 hash, just like passwords.
If someone steals a copy of the database, they still can't pretend to be a device.

Why SHA-256 and not a slow password hash (like PBKDF2)? Slow hashes protect
*human* passwords, which are short and guessable. These keys are 256 bits of
random data from `secrets`, so they're impossible to guess, and a fast hash is
enough. It also lets us find a device by its key hash with one indexed lookup.
"""
import hashlib
import secrets

# Recognisable prefixes make leaked keys easy to spot (e.g. by GitHub secret scanning)
# and make it obvious what kind of key you're looking at.
ENROLLMENT_PREFIX = "fde_"  # FleetDesk Enrollment
DEVICE_PREFIX = "fdd_"  # FleetDesk Device

# How many characters of a key we keep in plain text, to help humans tell keys apart.
DISPLAY_PREFIX_LENGTH = 12


def generate_key(prefix: str) -> str:
    return prefix + secrets.token_urlsafe(32)  # 32 random bytes = 256 bits


def hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode()).hexdigest()


def display_prefix(raw_key: str) -> str:
    return raw_key[:DISPLAY_PREFIX_LENGTH]
