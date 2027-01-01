"""Access to LMDB databases with the library of the system.

The ``lmdb`` module of Python is not used because it has to be installed
separately, while the library is usually there: Plasma indexes files with it.
"""

import ctypes
import functools
import glob
import os

LIBRARY_NAME = "liblmdb.so.0"
# openSUSE adds the version to the name, e.g. liblmdb-0.9.35.so
LIBRARY_PATTERNS = (
    "/usr/lib64/liblmdb*.so*",
    "/usr/lib/*/liblmdb*.so*",
    "/usr/lib/liblmdb*.so*",
)

# Constants of lmdb.h
READ_ONLY = 0x20000
NO_LOCK = 0x400000
APPEND = 0x20000
NOT_FOUND = -30798

# Size that the database can reach. The file only takes up what it needs.
MAP_SIZE = 1 << 30
FILE_MODE = 0o600


class DatabaseError(Exception):
    """The database cannot be used."""


class _Value(ctypes.Structure):
    """Block of data given to the library or returned by it."""

    _fields_ = [("size", ctypes.c_size_t), ("data", ctypes.c_void_p)]

    @classmethod
    def from_bytes(cls, content):
        """Point to the content, which has to outlive the value."""
        return cls(
            len(content),
            ctypes.cast(ctypes.c_char_p(content), ctypes.c_void_p),
        )


@functools.cache
def load_library(name=LIBRARY_NAME, patterns=LIBRARY_PATTERNS):
    """Load the LMDB library, whatever its name in this distribution.

    It is only looked for once, since there are thousands of files in its
    folder.
    """
    candidates = [name]
    for pattern in patterns:
        candidates += sorted(glob.glob(pattern))
    for candidate in candidates:
        try:
            library = ctypes.CDLL(candidate)
        except OSError:
            continue
        pointer = ctypes.c_void_p
        number = ctypes.c_uint
        value = ctypes.POINTER(_Value)
        library.mdb_env_set_mapsize.argtypes = [pointer, ctypes.c_size_t]
        library.mdb_env_open.argtypes = [
            pointer, ctypes.c_char_p, number, ctypes.c_int,
        ]
        library.mdb_env_close.argtypes = [pointer]
        library.mdb_env_close.restype = None
        library.mdb_txn_begin.argtypes = [pointer, pointer, number, pointer]
        library.mdb_txn_commit.argtypes = [pointer]
        library.mdb_txn_abort.argtypes = [pointer]
        library.mdb_txn_abort.restype = None
        library.mdb_dbi_open.argtypes = [
            pointer, ctypes.c_char_p, number, pointer,
        ]
        library.mdb_get.argtypes = [pointer, number, value, value]
        library.mdb_put.argtypes = [pointer, number, value, value, number]
        library.mdb_del.argtypes = [pointer, number, value, value]
        library.mdb_strerror.restype = ctypes.c_char_p
        return library
    raise DatabaseError("the LMDB library is not installed")


class Database:
    """Transaction on the database kept in a directory, for a ``with`` block.

    The changes are saved at the end of the block, unless there is an error.
    """

    def __init__(self, directory, flags=0):
        self._directory = directory
        self._flags = flags
        self._library = load_library()
        self._environment = ctypes.c_void_p()
        self._transaction = ctypes.c_void_p()
        self._handle = ctypes.c_uint()

    def __enter__(self):
        """Open the database."""
        library = self._library
        self._check(library.mdb_env_create(ctypes.byref(self._environment)))
        try:
            self._check(
                library.mdb_env_set_mapsize(self._environment, MAP_SIZE)
            )
            self._check(library.mdb_env_open(
                self._environment, os.fsencode(self._directory), self._flags,
                FILE_MODE,
            ))
            self._check(library.mdb_txn_begin(
                self._environment, None, self._flags & READ_ONLY,
                ctypes.byref(self._transaction),
            ))
            self._check(library.mdb_dbi_open(
                self._transaction, None, 0, ctypes.byref(self._handle)
            ))
        except DatabaseError:
            self._close()
            raise
        return self

    def __exit__(self, error_type, error, traceback):
        """Close the database."""
        try:
            if error_type is None:
                # The transaction no longer exists after this, even if it fails
                transaction = self._transaction
                self._transaction = ctypes.c_void_p()
                self._check(self._library.mdb_txn_commit(transaction))
        finally:
            self._close()

    def _close(self):
        if self._transaction:
            self._library.mdb_txn_abort(self._transaction)
            self._transaction = ctypes.c_void_p()
        self._library.mdb_env_close(self._environment)
        self._environment = ctypes.c_void_p()

    def _check(self, code):
        if code:
            raise DatabaseError(self._library.mdb_strerror(code).decode())

    def get(self, key):
        """Value of a key as bytes, or None if it does not exist."""
        value = _Value()
        code = self._library.mdb_get(
            self._transaction, self._handle, _Value.from_bytes(key), value
        )
        if code == NOT_FOUND:
            return None
        self._check(code)
        return ctypes.string_at(value.data, value.size)

    def put(self, key, content, flags=0):
        """Save the content of a key, instead of the one that it had."""
        self._check(self._library.mdb_put(
            self._transaction, self._handle, _Value.from_bytes(key),
            _Value.from_bytes(content), flags,
        ))

    def delete(self, key):
        """Remove a key. It is not an error if it does not exist."""
        code = self._library.mdb_del(
            self._transaction, self._handle, _Value.from_bytes(key), None
        )
        if code != NOT_FOUND:
            self._check(code)
