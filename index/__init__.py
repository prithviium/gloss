"""On-disk index. Entry points: build(documents, out_dir) and open_index(path)."""


class BadIndex(Exception):
    """The index cannot be used: wrong format, wrong analyser or damaged files."""


def build(documents, out_dir, **options):
    from index.builder import build as run

    return run(documents, out_dir, **options)


def open_index(path, **options):
    from index.reader import open_index as run

    return run(path, **options)
