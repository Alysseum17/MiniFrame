# MF1 binary format, version 1

All integers use little-endian byte order and the stated width. Fields and buffers follow each other without alignment padding. Offsets count bytes from the beginning of the file.

| Sequence | Encoding |
| --- | --- |
| Preamble | Four bytes `4d 46 31 00` (ASCII MF1 followed by NUL), then u16 version 1 |
| Dimensions | u32 row count, u32 column count, independently meaningful even when either is zero |
| Column metadata, in schema order | u16 byte length, that many bytes of strict UTF-8 name, u8 type tag, u8 null flag (0 or 1), then one descriptor per buffer in the table below |
| Header checksum | u32 CRC32 of **all bytes from position 0 up to this field**, including the magic, version, dimensions, names, flags and descriptors |
| Payload | Every described buffer in column and descriptor order |
| Trailer | The same four magic bytes, ending at EOF |

Names must be nonempty and unique as decoded. Text is stored without Unicode normalization. Each descriptor contains a u64 absolute offset, u64 byte length and u32 CRC32 over exactly those buffer bytes. The first offset is immediately after the header checksum. Each subsequent offset is the previous offset plus its length, including for empty buffers. The final buffer ends at the trailer. Both checksum types use standard unsigned CRC-32 as computed by `zlib.crc32(data)`, including CRC 0 for empty input.

| Tag | DType | Buffers after optional validity |
| --- | --- | --- |
| 1 | Int64 | One signed 64-bit integer per row |
| 2 | Float64 | One IEEE 754 binary64 bit pattern per row, including signed zeros and NaN payloads |
| 3 | Boolean | Packed Boolean values |
| 4 | String | Signed 32-bit byte offsets (row count + 1), then concatenated UTF-8 data |
| 5 | Categorical | One signed 32-bit dictionary index per row, then the dictionary |

A null flag of 1 requires a **first** descriptor for validity and at least one null row. Flag 0 implies all rows are valid and contributes zero descriptors. Both validity and Boolean values use row 0 in the least significant bit of byte 0. Each bitmap occupies exactly ceil(rows / 8) bytes with zero tail padding. A validity bit of 1 marks a present value. Null numeric values, Boolean bits and category codes have all-zero storage, including positive zero for Float64.

String offsets start at zero, never decrease, stay within the data and end at its byte length. Each adjacent pair delimits an independently valid UTF-8 string. Null rows occupy zero bytes. The validity bit distinguishes an empty string from null.

A dictionary starts with a u32 entry count. Each entry is a u32 byte length followed by exactly that many UTF-8 bytes. The buffer ends with the last entry, or after the count for an empty dictionary. Entries must be distinct. Valid codes index this ordered dictionary starting at zero. Each column retains its own code assignments and unused entries, even for a zero-row slice.

## Implementation limits and errors

Both APIs support at most 8,388,608 rows, 4,096 columns, 33,554,432 cells, 65,535 UTF-8 bytes per name, and 1,000,000 dictionary entries summed across columns. A buffer can occupy at most 64 MiB and the entire file at most 128 MiB. These limits also apply to zero-width or zero-height shapes as applicable.

Both `read_mf` and `write_mf` accept `str` paths and `os.PathLike` objects returning `str`. Integer descriptors, `bytes` paths and path-like objects returning `bytes` raise `TypeError`. Both APIs propagate filesystem `OSError` subclasses, including `FileNotFoundError` and `PermissionError`, with their original error details. Invalid MF1 data, including truncated data and exceeded limits, raise `CorruptedFileError`. Unrepresentable frames raise `SchemaError` on write.

## Reading files

`read_mf` opens the file in binary mode, obtains its size with `fstat` on the open descriptor, and closes the file after decoding. The internal decoder takes a seekable binary stream at offset zero and its declared size. It works with files and `io.BytesIO` and leaves closure to the caller.

The decoder checks the size, then reads the bounded header and checks its CRC. It validates all buffer lengths and offsets against the declared size and format limits before reading payload buffers. It checks the trailer and EOF, verifies each payload CRC, and validates the decoded column storage even with debug checks disabled. A successful read that returns too few bytes signals truncation. If a storage invariant fails, the decoder chains the original `InvariantViolation` into `CorruptedFileError`. Unexpected programming exceptions propagate.

Version 1 stores complete, uncompressed frames on the engine's supported little-endian platforms. CRC32 detects accidental corruption. An author able to change data and recompute its checksums can produce a different valid frame.

Corruption and fuzz tests exercise the same decoder with `io.BytesIO`. The exhaustive truncation and byte-replacement sweep is included in the mutation-test configuration. For a longer deterministic run of the MF1 tests, run `HYPOTHESIS_PROFILE=ci uv run pytest tests/test_mf_format.py`.

## Writing files

The writer exclusively creates a randomly named temporary file in the destination directory, writes and closes it, and then atomically replaces the destination with `os.replace`. An occupied temporary name is skipped and never opened. If writing, closing, changing permissions or replacing raises, the destination stays unchanged and the temporary file is removed. A killed process can leave the temporary file behind.

On POSIX, a new file gets mode 0666 restricted by the process umask, as with an ordinary `open`. Replacing an existing regular file keeps its nine permission bits whatever the umask is, and the temporary file is accessible only to its owner until all data is written. Special mode bits, ownership, ACLs, extended attributes, timestamps and links are not preserved. On other platforms no permissions are preserved.

Atomic replacement is not power-loss durability. The writer never calls `fsync`, so an intact destination survives a failure of the process, but the contents after a power loss are not guaranteed.
