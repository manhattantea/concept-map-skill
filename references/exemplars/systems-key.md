## What a Search Key Identifies

A **key** is the compact, canonical [[byte]] sequence or attribute value that a storage engine hashes, sorts, or compares to locate matching records without scanning an entire data file.

Put one concrete file entry on paper first. Suppose a bookstore stores product records sequentially inside a binary file named `books_01.dat`, where *Distributed Systems* begins at byte offset 4096:

```text
books_01.dat @ offset 4096 -> [record_len: 118 bytes | code: "BK-207" | title: "Distributed Systems" | price_cents: 4500]
```

At the hardware and storage layer, an index never compares abstract human labels. It compares raw [[byte]] sequences (ordered arrays of integers from 0 to 255) using exact byte-for-byte [[equality]] or lexicographic byte ordering.

In an [[index-entry]] such as `([66, 75, 45, 50, 48, 55] -> books_01.dat @ 4096)`, the left-hand byte sequence `[66, 75, 45, 50, 48, 55]` (the UTF-8 bytes of `"BK-207"`) is the key.

Separating a 6-byte lookup key from the 118-byte record explains why indexes stay fast: comparing 6 bytes takes nanoseconds in CPU cache, whereas parsing millions of full records saturates disk bandwidth. That speed relies on one strict promise: the stored key and the query key must produce the **exact same byte sequence**.

## Deriving Canonical Keys from Raw Input

Suppose a cashier types `" bk-207 "` into a search box (with leading space, lowercase letters, and trailing space) to locate `"BK-207"` in `books_01.dat`. Converting raw text into a lookup key hits three concrete roadblocks if done naively:

- **Outer whitespace mismatch:** Encoding `" bk-207 "` directly to UTF-8 produces `[32, 98, 107, 45, 50, 48, 55, 32]`. Byte 0 is 32 (ASCII space) instead of 66 (`'B'`), so exact byte [[equality]] returns `false` immediately. Trimming outer whitespace reduces `" bk-207 "` to `"bk-207"`.
- **Case sensitivity mismatch:** Encoding `"bk-207"` yields `[98, 107, 45, 50, 48, 55]`, which fails against uppercase `"BK-207"` (`[66, 75, 45, 50, 48, 55]`) because `98 != 66`. Both ingestion ([[key-extraction]]) and query processing must apply the same case fold, uppercasing `"bk-207"` to `"BK-207"`.
- **Character encoding mismatch:** Encoding `"BK-207"` as UTF-16LE emits 12 bytes interleaved with zeros (`[66, 0, 75, 0, ...]`), failing against UTF-8 storage. Locking canonical UTF-8 finally emits `[66, 75, 45, 50, 48, 55]`.

Running the stored code `"BK-207"` through the identical trim, uppercase, and UTF-8 pipeline emits `[66, 75, 45, 50, 48, 55]`. Exact byte [[equality]] now returns `true` across all six bytes and resolves offset 4096.

By contrast, passing `"BK-104"` emits `[66, 75, 45, 49, 48, 52]`. Bytes 0, 1, and 2 (`66, 75, 45`) match, and at byte 3, `49 != 50` (`'1' != '2'`), so comparison stops immediately and returns `false`.

## Byte Determinism and Ordering Rules

Every reliable indexing system requires its key representation to obey two core invariants, plus a third whenever the index supports range queries:

1. **Canonical determinism:** Logically equivalent values ($v_1 \equiv v_2$) must emit identical byte arrays ($\text{key}(v_1) = \text{key}(v_2)$), while distinct values map to distinct byte arrays. Mismatched normalization between write and read makes valid records invisible.
2. **Cardinality awareness ([[key-uniqueness]] vs. grouping):** Primary keys such as `"BK-207"` obey [[key-uniqueness]], mapping each byte key to at most one live record locator. Secondary keys and [[tag]] attributes (such as genre `"distributed-systems"`) map one key to many locators.
3. **Order-preserving byte layout (for sorted indexes):** Hash indexes need only exact equality, whereas B-trees compare keys lexicographically from left to right (first differing unsigned byte wins) under a strict [[total-order]].

Watch how naive layouts break that third invariant on numeric values. Storing invoice numbers 20 and 100 as unpadded ASCII strings gives `"20"` (`[50, 48]`) and `"100"` (`[49, 48, 48]`). At byte 0, `49 < 50` (`'1' < '2'`), so `"100"` sorts before `"20"`.

Storing 16-bit integers in x86 little-endian order fails even harder: 256 (`0x0100`) serializes as `[0x00, 0x01]` while 1 (`0x0001`) serializes as `[0x01, 0x00]`, sorting 256 before 1 at byte 0. Encoding unsigned integers in **fixed-width big-endian** byte order (`1 -> [0x00, 0x01]`, `256 -> [0x01, 0x00]`) aligns unsigned byte order with numeric order.

## Designing Keys Across Storage Workloads

Treating a key as a canonical byte array tailored to equality or range comparison solves distinct storage workloads cleanly.

**Multi-tenant time-range log:** Suppose a service frequently queries all events for `tenant_id = 42` between timestamps 1700000000 and 1700003600. Concatenating a 4-byte big-endian `tenant_id` (`[0x00, 0x00, 0x00, 0x2A]`) ahead of an 8-byte big-endian Unix timestamp forms a fixed 12-byte composite key.

Because `tenant_id` leads, all events for tenant 42 cluster together in a B-tree. Because the timestamp uses big-endian order, one lexicographic range scan retrieves the exact time window sequentially.

**Exact-match email cache:** Consider a user cache running pure exact-match lookups on arbitrary-length emails (up to 254 bytes) with no alphabetical scans. Canonicalizing `" Alice@Example.COM "` via trim, lowercase, and UTF-8 yields `"alice@example.com"`, which can be hashed into compact fixed-size slots while verifying the stored email on read to prevent hash collisions.

**Look-alike non-case (mutable counters or prose):** Never make a book's rapidly changing `stock_count` or a 500-word description its primary key. Mutating a primary key forces expensive delete-and-reinsert writes on every update; keep volatile counters in the record payload and index prose via tokenized terms or [[tag]] filters instead.

## References

- Graefe, G. (2011). *Modern B-Tree Techniques.* Foundations and Trends in Databases, 3(4), 203-402 (Section 3: Key Normalization and Prefix Compression). https://doi.org/10.1561/1900000028
- Kleppmann, M. (2017). *Designing Data-Intensive Applications.* O'Reilly Media, Chapter 3 (Storage and Retrieval). (Keywords to look up: `Kleppmann Designing Data-Intensive Applications Chapter 3 hash indexes SSTables B-trees`)
- Ramakrishnan, R., & Gehrke, J. (2003). *Database Management Systems* (3rd ed.), Chapter 8 (Overview of Storage and Indexing). McGraw-Hill. (Keywords to look up: `Ramakrishnan Gehrke Database Management Systems search key index entry`)
- Unicode Consortium. *Unicode Standard Annex #15: Unicode Normalization Forms.* https://www.unicode.org/reports/tr15/
